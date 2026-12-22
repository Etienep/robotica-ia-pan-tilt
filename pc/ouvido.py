# Ouvido do robo (roda no PC, dentro da ponte): recebe o audio que a placa gravou, transforma em texto
# com o Whisper (local, sem internet) e confere se a frase comeca com "Hey Jarvis".
# Ajustes no [MICROFONE] do ajustes_robo.txt.

import io, re, time, threading, unicodedata

F = {}                 # funcoes da ponte
MODELO = None
NOME_MODELO = ""
TRAVA = threading.Lock()


def iniciar(ferramentas):
    F.update(ferramentas)
    threading.Thread(target=pre_carregar, daemon=True).start()   # carrega o Whisper sem travar a ponte

def cfg():
    return F["ler_arquivo_config"]("ajustes_microfone.txt") or {}

def pre_carregar():
    try:
        carregar_modelo()
    except ImportError:
        F["registrar"]("Ouvido: o Whisper ainda nao esta instalado (o reiniciar_tudo.bat instala).")
    except Exception as e:
        F["registrar"]("Ouvido: erro ao carregar o Whisper: %s" % e)

def carregar_modelo():
    global MODELO, NOME_MODELO
    c = cfg()
    nome = c.get("MODELO_WHISPER", "small")
    disp = c.get("DISPOSITIVO_WHISPER", "cpu").lower()
    with TRAVA:
        if MODELO is None or NOME_MODELO != nome + "/" + disp:
            from faster_whisper import WhisperModel
            F["registrar"]("Ouvido: carregando o Whisper '%s' (%s). Na 1a vez ele baixa o modelo da internet..." % (nome, disp))
            MODELO = WhisperModel(nome, device=disp, compute_type="int8" if disp == "cpu" else "float16")
            NOME_MODELO = nome + "/" + disp
            F["registrar"]("Ouvido: Whisper pronto.")
        return MODELO

def transcrever(wav):
    m = carregar_modelo()
    segs, _ = m.transcribe(io.BytesIO(wav), language="pt", beam_size=1,
                           condition_on_previous_text=False, initial_prompt="Hey Jarvis.")
    return " ".join(s.text.strip() for s in segs).strip()

def normalizar(p):
    p = unicodedata.normalize("NFKD", p).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", p)

def separar_ativacao(texto, c):
    """Procura "hey jarvis" (e variacoes) no comeco da frase. Devolve (achou, resto_da_frase)."""
    palavras = texto.split()
    norm = [normalizar(p) for p in palavras]
    variacoes = [v.split() for v in (normalizar_frase(x) for x in c.get("PALAVRAS_ATIVACAO", "jarvis").split(",")) if v]
    variacoes.sort(key=len, reverse=True)
    for ini in range(0, min(3, len(norm))):          # o nome pode vir depois de um "e", "o", "ah"...
        for v in variacoes:
            if norm[ini:ini + len(v)] == v:
                resto = " ".join(palavras[ini + len(v):]).strip(" ,.!?;:-")
                return True, resto
    return False, texto

def normalizar_frase(t):
    return " ".join(normalizar(p) for p in t.split() if normalizar(p))

def ouvir(wav):
    """Chamado pela ponte (/ouvir). Devolve o dicionario de resposta para a placa."""
    c = cfg()
    try:
        texto = transcrever(wav)
    except ImportError:
        return {"ouviu": "", "ignorar": True, "aviso": "(o PC ainda nao tem o Whisper: rode o reiniciar_tudo.bat)"}
    except Exception as e:
        F["registrar"]("Ouvido: erro no Whisper: %s" % e)
        return {"ouviu": "", "ignorar": True, "aviso": "(erro no Whisper: %s)" % str(e)[:120]}
    if not texto:
        return {"ouviu": "", "ignorar": True}
    achou, resto = separar_ativacao(texto, c)
    try:
        janela = float(c.get("ESCUTA_SEM_NOME_SEG", "10"))
    except ValueError:
        janela = 10
    conversando = time.time() - F["ultimo_fim"]() < janela
    if not achou and not conversando:
        F["registrar"]("Ouviu (ignorado, sem 'Hey Jarvis'): " + texto)
        return {"ouviu": texto, "ignorar": True}
    F["registrar"]("Ouviu: " + texto)
    if achou and not resto:                           # so chamou o nome: responde e fica ouvindo
        return {"ouviu": texto, "job": F["job_so_fala"](c.get("FRASE_CHAMADO", "Fala."))}
    return {"ouviu": texto, "job": F["novo_job"](resto if achou else texto)}
