# Ponte do robo (roda no PC): voz eSpeak NG + personalidade e frases (arquivos .txt desta pasta).
# A ESP32 pede:  http://IP_DO_PC:5005/falar?texto=Ola
# e recebe de volta um audio .wav para tocar no alto-falante.
# Para ligar: de dois cliques em "iniciar_voz.bat" (deixe a janela aberta).

import os, sys, socket, subprocess, tempfile, datetime, wave, array, threading, random
import json, re, html, io, urllib.request, urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

# ---- Ajustes: ficam nos .txt desta pasta (muda na hora, sem reiniciar e sem upload) ----
#   voz_config.txt   -> voz do eSpeak            (lido pela ponte)
#   ajustes_som_e_cabeca.txt  -> volume e cabeca do robo  (lido pela placa)
#   ia_config.txt    -> jeito da IA responder    (lido pela placa)
# Cada parametro OBRIGATORIO e a faixa de valores aceita (None = texto livre):
OBRIGATORIOS = {
    "voz_config.txt": {"VOZ": None, "TOM": (0, 99), "VELOCIDADE": (80, 450),
                       "INTENSIDADE": (10, 200), "PICO": (10, 100),
                       "PAUSA_VIRGULA_MS": (0, 2000), "PAUSA_PONTO_MS": (0, 3000),
                       "TOCAR_NO_ROBO": None, "TOCAR_NO_PC": None},
    "ajustes_som_e_cabeca.txt": {"VOLUME": (0, 21), "EFEITO_ROBO": (0, 1), "FREQ_EFEITO": (1, 200),
                        "CANAL_LADOS": (0, 15), "CANAL_CIMA": (0, 15),
                        "LADOS_CENTRO": (0, 180), "CIMA_CENTRO": (0, 180),
                        "LADOS_MIN": (0, 180), "LADOS_MAX": (0, 180),
                        "CIMA_MIN": (0, 180), "CIMA_MAX": (0, 180),
                        "PENSANDO_LADOS": (0, 180), "PENSANDO_CIMA": (0, 180),
                        "PASSO_MOTOR": (1, 20), "TEMPO_PASSO_MS": (1, 200),
                        "ESPERA_FRASE_SEG": (1, 60), "MAX_MOVIMENTOS": (1, 100),
                        "LADOS_NORMAL_MIN": (0, 180), "LADOS_NORMAL_MAX": (0, 180),
                        "CIMA_NORMAL_MIN": (0, 180), "CIMA_NORMAL_MAX": (0, 180),
                        "PAUSA_MOVIMENTO_MS": (0, 3000)},
    "ia_config.txt": {"TEMPERATURA": (0, 1), "TOP_P": (0, 1), "REPETICAO": (0.5, 2),
                      "MAX_TOKENS": (20, 4000), "MAX_TOKENS_CODIGO": (100, 32000), "MAX_TOKENS_LONGA": (100, 4000),
                      "CONTINUACOES_MAX": (0, 10), "LINHAS_POR_PEDACO": (20, 1000),
                      "TEMPO_LIMITE_IA_SEG": (30, 1800), "TEMPO_LIMITE_CODIGO_SEG": (30, 3600),
                      "RACIOCINIO_CODIGO": None, "RACIOCINIO_ESCREVER": None,
                      "TEMPERATURA_CODIGO": (0, 1), "REPETICAO_CODIGO": (0.5, 2),
                      "VALIDAR_SINTAXE": None, "VALIDAR_TENTATIVAS": (0, 10), "ABAP_VERSAO": None},
    "ajustes_conversa.txt": {"FRASE_NOVO": None, "FRASE_MODO_BRAVO": None, "FRASE_MODO_EDUCADO": None,
                             "FRASE_MODO_FOCO": None, "FRASE_MODO_VISITA": None,
                             "FRASE_CODIGO_PRONTO": None, "FRASE_CODIGO_FALHOU": None,
                             "FRASE_CODIGO_COM_ERRO": None, "FRASE_CODIGO_SEM_VALIDAR": None,
                             "FRASE_ARQUIVO_NAO_ACHADO": None, "FRASE_ERRO": None,
                             "PALAVRAS_PROGRAMACAO": None, "PALAVRAS_CONTINUACAO": None,
                             "MINUTOS_CONTINUACAO": (1, 240), "PALAVRAS_RESPOSTA_LONGA": None,
                             "PALAVRAS_RESPOSTA_LONGA_FOCO": None,
                             "INSTRUCAO_RESPOSTA_LONGA": None, "ESPERA_FRASES_SEGUIDAS": (1, 20),
                             "ESPERA_DEPOIS_SEG": (10, 600), "FRASE_PROGRESSO": None,
                             "STATUS_PENSANDO_CODIGO": None},
    "ajustes_casa.txt": {"CASA_LIGADA": None, "CASA_URL": None, "CASA_TEMPO_SEG": (2, 60), "FRASE_CASA_FALHOU": None},
    "ajustes_telegram.txt": {"TELEGRAM_LIGADO": None, "TELEGRAM_DONO": (0, 10**15),
                             "TELEGRAM_RESPOSTA": None, "TELEGRAM_VOLUME_AUDIO": (10, 100)},
    "ajustes_sap.txt": {"SAP_LIGADO": None, "SAP_PLUGIN": None, "SAP_MAX_TOKENS": (100, 6000),
                        "FRASE_SAP_FALHOU": None, "FRASE_SAP_SEM_CONSULTA": None},
    "ajustes_microfone.txt": {"PINO_SCK": (0, 48), "PINO_WS": (0, 48), "PINO_SD": (0, 48), "GANHO": (1, 64),
                              "SENSIBILIDADE": (1.2, 20), "SILENCIO_FIM_MS": (200, 3000), "MAX_FALA_SEG": (2, 30),
                              "MIN_FALA_MS": (100, 3000), "PALAVRAS_ATIVACAO": None, "ESCUTA_SEM_NOME_SEG": (0, 120),
                              "MODELO_WHISPER": None, "DISPOSITIVO_WHISPER": None, "FRASE_CHAMADO": None},
    "ajustes_busca.txt": {"BUSCA_PRINCIPAL": None, "BUSCA_RESERVA": None, "MAX_RESULTADOS": (1, 10),
                          "TEMPO_LIMITE_SEG": (2, 30), "FRASE_VOU_BUSCAR": None,
                          "FRASE_SEM_CEREBRO": None, "FRASE_BUSCA_FALHOU": None,
                          "FRASE_VOU_BUSCAR_VISITA": None, "FRASE_SEM_CEREBRO_VISITA": None,
                          "FRASE_BUSCA_FALHOU_VISITA": None},
}

# Tudo fica em 2 arquivos, separados por [TOPICOS]. Os nomes antigos continuam valendo no codigo:
AJUSTES = "ajustes_robo.txt"
PERSONALIDADES = "personalidades.txt"
TOPICOS = {"voz_config.txt": (AJUSTES, "VOZ"), "ajustes_som_e_cabeca.txt": (AJUSTES, "SOM_E_CABECA"),
           "ajustes_casa.txt": (AJUSTES, "CASA"),
           "ajustes_telegram.txt": (AJUSTES, "TELEGRAM"),
           "ajustes_sap.txt": (AJUSTES, "SAP"),
           "pronuncia.txt": (AJUSTES, "PRONUNCIA"),
           "ia_config.txt": (AJUSTES, "IA"), "ajustes_busca.txt": (AJUSTES, "BUSCA"),
           "ajustes_conversa.txt": (AJUSTES, "CONVERSA"),
           "ajustes_microfone.txt": (AJUSTES, "MICROFONE"),
           "personalidade_bravo.txt": (PERSONALIDADES, "BRAVO"),
           "frases_espera_bravo.txt": (PERSONALIDADES, "BRAVO_FRASES_ESPERA"),
           "personalidade_educado.txt": (PERSONALIDADES, "EDUCADO"),
           "frases_espera_educado.txt": (PERSONALIDADES, "EDUCADO_FRASES_ESPERA"),
           "personalidade_foco.txt": (PERSONALIDADES, "FOCO"),
           "frases_espera_foco.txt": (PERSONALIDADES, "FOCO_FRASES_ESPERA"),
           "personalidade_visita.txt": (PERSONALIDADES, "VISITA"),
           "frases_espera_visita.txt": (PERSONALIDADES, "VISITA_FRASES_ESPERA"),
           "personalidade_abap.txt": (PERSONALIDADES, "PROGRAMACAO"),
           "frases_espera_abap.txt": (PERSONALIDADES, "PROGRAMACAO_FRASES_ESPERA")}

def linhas_do_topico(nome):
    """Devolve as linhas do [TOPICO] (ou do arquivo, se nao for um topico). None = nao existe."""
    pasta = os.path.dirname(os.path.abspath(__file__))
    if nome not in TOPICOS:
        try:
            return open(os.path.join(pasta, nome), encoding="utf-8-sig").read().splitlines()
        except FileNotFoundError:
            return None
    arq, topico = TOPICOS[nome]
    try:
        todas = open(os.path.join(pasta, arq), encoding="utf-8-sig").read().splitlines()
    except FileNotFoundError:
        return None
    dentro, achou, linhas = False, False, []
    for l in todas:
        m = re.match(r"^\s*\[([A-Z0-9_]+)\]\s*$", l)
        if m:
            dentro = (m.group(1) == topico)
            achou = achou or dentro
            continue
        if dentro:
            linhas.append(l)
    return linhas if achou else None

def nome_amigavel(texto):
    """Troca os nomes antigos pelo arquivo + [TOPICO] nas mensagens de aviso."""
    for antigo, (arq, topico) in TOPICOS.items():
        texto = texto.replace(antigo, "%s [%s]" % (arq, topico))
    return texto

def ler_arquivo_config(nome):
    """Le CHAVE = valor de um [TOPICO] (o que vem depois de # e comentario)."""
    cfg = {}
    linhas = linhas_do_topico(nome)
    if linhas is None:
        return None
    if True:
        for linha in linhas:
            linha = linha.split("#")[0].strip()
            if "=" in linha:
                k, v = [x.strip() for x in linha.split("=", 1)]
                cfg[k.upper()] = v
    return cfg

def pronunciar(texto):
    """Troca as palavras do [PRONUNCIA] pelo jeito de falar (so para a voz; o log guarda o texto original)."""
    trocas = {re.sub(r"[\s-]+", " ", k): v for k, v in (ler_arquivo_config("pronuncia.txt") or {}).items() if k and v}
    if not trocas:
        return texto
    partes = [r"[\s-]+".join(re.escape(p) for p in k.split(" ")) for k in sorted(trocas, key=len, reverse=True)]
    return re.sub(r"(?<!\w)(?:%s)(?!\w)" % "|".join(partes),
                  lambda m: trocas.get(re.sub(r"[\s-]+", " ", m.group(0)).upper(), m.group(0)), texto, flags=re.I)

def verificar_config():
    """Confere TODOS os arquivos de ajuste. Devolve a lista de problemas (vazia = tudo certo)."""
    problemas = []
    for nome, regras in OBRIGATORIOS.items():
        cfg = ler_arquivo_config(nome)
        if cfg is None:
            problemas.append("FALTA (arquivo ou topico) %s" % nome); continue
        for k, faixa in regras.items():
            v = cfg.get(k, "")
            if v == "":
                problemas.append("%s: falta preencher %s" % (nome, k)); continue
            if faixa:
                try:
                    n = float(v.replace(",", "."))
                except ValueError:
                    problemas.append("%s: %s = '%s' nao e numero" % (nome, k, v)); continue
                if not (faixa[0] <= n <= faixa[1]):
                    problemas.append("%s: %s = %s fora da faixa (%s a %s)" % (nome, k, v, faixa[0], faixa[1]))
    tg = (ler_arquivo_config("ajustes_telegram.txt") or {}).get("TELEGRAM_RESPOSTA", "").lower()
    if tg and tg not in ("texto", "audio", "ambos"):
        problemas.append("ajustes_telegram.txt: TELEGRAM_RESPOSTA = '%s' (use: texto | audio | ambos)" % tg)
    if ler_arquivo_config("pronuncia.txt") is None:
        problemas.append("FALTA (arquivo ou topico) pronuncia.txt")
    mic = ler_arquivo_config("ajustes_microfone.txt") or {}
    if mic.get("DISPOSITIVO_WHISPER") and mic["DISPOSITIVO_WHISPER"].lower() not in ("cpu", "cuda"):
        problemas.append("ajustes_microfone.txt: DISPOSITIVO_WHISPER = '%s' (use: cpu | cuda)" % mic["DISPOSITIVO_WHISPER"])
    problemas += verificar_busca()
    problemas += cerebro.verificar_sap()
    voz = ler_arquivo_config("voz_config.txt") or {}
    for k in ("TOCAR_NO_ROBO", "TOCAR_NO_PC"):
        if voz.get(k) and voz[k].lower() not in ("sim", "nao"):
            problemas.append("voz_config.txt: %s = '%s' (use: sim | nao)" % (k, voz[k]))
    if voz.get("TOCAR_NO_ROBO", "").lower() == "nao" and voz.get("TOCAR_NO_PC", "").lower() == "nao":
        problemas.append("voz_config.txt: TOCAR_NO_ROBO e TOCAR_NO_PC estao os dois 'nao' (o robo ficaria mudo)")
    for k in ("RACIOCINIO_CODIGO", "RACIOCINIO_ESCREVER"):
        rac = (ler_arquivo_config("ia_config.txt") or {}).get(k, "").lower()
        if rac and rac not in ("off", "low", "medium", "high", "on"):
            problemas.append("ia_config.txt: %s = '%s' nao existe (use: off | on | low | medium | high)" % (k, rac))
    for modo in ("bravo", "educado", "foco", "visita", "abap"):
        for base in ("personalidade_", "frases_espera_"):
            if not ler_linhas(base + modo + ".txt"):
                problemas.append("FALTA (ou esta vazio) %s%s.txt" % (base, modo))
    r = ler_arquivo_config("ajustes_som_e_cabeca.txt") or {}
    try:
        if float(r["LADOS_MIN"]) > float(r["LADOS_MAX"]): problemas.append("ajustes_som_e_cabeca.txt: LADOS_MIN maior que LADOS_MAX")
        if float(r["CIMA_MIN"]) > float(r["CIMA_MAX"]): problemas.append("ajustes_som_e_cabeca.txt: CIMA_MIN maior que CIMA_MAX")
        for k in ("LADOS", "CIMA"):
            if not (float(r[k + "_MIN"]) <= float(r[k + "_NORMAL_MIN"]) <= float(r[k + "_NORMAL_MAX"]) <= float(r[k + "_MAX"])):
                problemas.append("ajustes_som_e_cabeca.txt: %s_NORMAL tem que ficar dentro de %s_MIN e %s_MAX" % (k, k, k))
        if r["CANAL_LADOS"] == r["CANAL_CIMA"]: problemas.append("ajustes_som_e_cabeca.txt: CANAL_LADOS e CANAL_CIMA iguais")
    except (KeyError, ValueError):
        pass
    return [nome_amigavel(p) for p in problemas]


# =============================== BUSCA NA INTERNET ===============================
# Quem busca e a PONTE (este programa), nunca o LM Studio: assim a busca nao tem acesso
# a nada do computador (nem ao MCP do SAP). As chaves de API ficam em chaves_secretas.txt.
MOTORES = ("searxng", "duckduckgo", "tavily", "brave", "api_nova")
CHAVE_VAZIA = ("", "COLE_SUA_CHAVE_AQUI")
CAMPOS_API_NOVA = ("API_NOVA_URL", "API_NOVA_NOME_CHAVE", "API_NOVA_LISTA", "API_NOVA_TITULO", "API_NOVA_TEXTO")

def ler_chave(nome):
    c = ler_arquivo_config("chaves_secretas.txt") or {}
    v = c.get(nome.upper(), "")
    return "" if v in CHAVE_VAZIA else v

def verificar_busca():
    """Confere se a busca escolhida tem tudo o que precisa (endereco, chave...)."""
    cfg = ler_arquivo_config("ajustes_busca.txt")
    if cfg is None:
        return []                                   # o "FALTA O ARQUIVO" ja aparece na lista geral
    probs = []
    for campo in ("BUSCA_PRINCIPAL", "BUSCA_RESERVA"):
        motor = cfg.get(campo, "").lower()
        if not motor:
            continue
        if motor not in MOTORES:
            probs.append("ajustes_busca.txt: %s = '%s' nao existe (use: %s)" % (campo, motor, " | ".join(MOTORES)))
        elif motor == "searxng" and not cfg.get("SEARXNG_URL"):
            probs.append("ajustes_busca.txt: falta preencher SEARXNG_URL")
        elif motor in ("tavily", "brave") and not ler_chave(motor):
            probs.append("chaves_secretas.txt: falta a chave %s (tire o # e cole a chave)" % motor.upper())
        elif motor == "api_nova":
            for k in CAMPOS_API_NOVA:
                if not cfg.get(k):
                    probs.append("ajustes_busca.txt: falta preencher %s (tire o # da linha)" % k)
            if cfg.get("API_NOVA_NOME_CHAVE") and not ler_chave(cfg["API_NOVA_NOME_CHAVE"]):
                probs.append("chaves_secretas.txt: falta a chave %s" % cfg["API_NOVA_NOME_CHAVE"].upper())
    return probs

def _pedir(url, cabecalhos=None, dados=None, tempo=8):
    cab = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) robo-etiene"}
    cab.update(cabecalhos or {})
    with urllib.request.urlopen(urllib.request.Request(url, data=dados, headers=cab), timeout=tempo) as r:
        return r.read().decode("utf-8", "replace")

def _limpar(t):
    t = re.sub(r"<[^>]+>", "", str(t or ""))
    return re.sub(r"\s+", " ", html.unescape(t)).strip()

def _pegar(obj, caminho):
    for parte in caminho.split("."):
        obj = obj.get(parte) if isinstance(obj, dict) else None
    return obj

def buscar_em(motor, q, cfg, n, tempo):
    """Faz a busca em um servico. Devolve lista de (titulo, texto)."""
    if motor == "searxng":
        url = cfg["SEARXNG_URL"].rstrip("/") + "/search?" + urllib.parse.urlencode(
            {"q": q, "format": "json", "language": "pt-BR"})
        d = json.loads(_pedir(url, tempo=tempo))
        return [(r.get("title"), r.get("content")) for r in d.get("results", [])[:n]]
    if motor == "duckduckgo":
        pag = _pedir("https://html.duckduckgo.com/html/",
                     {"Content-Type": "application/x-www-form-urlencoded"},
                     urllib.parse.urlencode({"q": q, "kl": "br-pt"}).encode(), tempo)
        blocos = pag.split('class="result__a"')[1:]
        res = []
        for b in blocos:
            if "result--ad" in b[:300]:
                continue
            tit = re.search(r">(.*?)</a>", b, re.S)
            tre = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', b, re.S)
            res.append((tit.group(1) if tit else "", tre.group(1) if tre else ""))
        return res[:n]
    if motor == "tavily":
        corpo = json.dumps({"query": q, "max_results": n}).encode()
        d = json.loads(_pedir("https://api.tavily.com/search", {"Content-Type": "application/json",
                              "Authorization": "Bearer " + ler_chave("TAVILY")}, corpo, tempo))
        return [(r.get("title"), r.get("content")) for r in d.get("results", [])[:n]]
    if motor == "brave":
        url = "https://api.search.brave.com/res/v1/web/search?" + urllib.parse.urlencode(
            {"q": q, "count": n, "country": "BR"})
        d = json.loads(_pedir(url, {"Accept": "application/json", "X-Subscription-Token": ler_chave("BRAVE")}, tempo=tempo))
        return [(r.get("title"), r.get("description")) for r in (d.get("web") or {}).get("results", [])[:n]]
    if motor == "api_nova":
        url = cfg["API_NOVA_URL"].replace("{pergunta}", urllib.parse.quote(q)).replace("{quantidade}", str(n))
        cab = {}
        if cfg.get("API_NOVA_CABECALHO_CHAVE"):
            prefixo = cfg.get("API_NOVA_PREFIXO_CHAVE", "")
            cab[cfg["API_NOVA_CABECALHO_CHAVE"]] = (prefixo + " " if prefixo else "") + ler_chave(cfg["API_NOVA_NOME_CHAVE"])
        d = json.loads(_pedir(url, cab, tempo=tempo))
        lista = _pegar(d, cfg["API_NOVA_LISTA"]) or []
        return [(_pegar(r, cfg["API_NOVA_TITULO"]), _pegar(r, cfg["API_NOVA_TEXTO"])) for r in lista[:n]]
    return []

def buscar(q):
    """Tenta a busca principal e, se falhar ou vier vazia, a reserva. Devolve (motor, resultados)."""
    cfg = ler_arquivo_config("ajustes_busca.txt") or {}
    try:
        n = int(float(cfg.get("MAX_RESULTADOS", "3")))
        tempo = float(cfg.get("TEMPO_LIMITE_SEG", "8"))
    except ValueError:
        n, tempo = 3, 8
    for campo in ("BUSCA_PRINCIPAL", "BUSCA_RESERVA"):
        motor = cfg.get(campo, "").lower()
        if motor not in MOTORES:
            continue
        try:
            res = [(_limpar(t), _limpar(x)) for t, x in buscar_em(motor, q, cfg, n, tempo)]
            res = [r for r in res if r[0] or r[1]]
            if res:
                registrar("Busca (%s): '%s' -> %d resultado(s)" % (motor, q, len(res)))
                return motor, res
            registrar("Busca (%s): '%s' -> nada encontrado" % (motor, q))
        except Exception as e:
            registrar("Busca (%s) falhou: %s" % (motor, str(e)[:150]))
    return None, []

def resumo_curto(res):
    """So o primeiro resultado, curto, para o robo LER quando o cerebro esta desligado."""
    titulo, texto = res[0]
    t = texto or titulo
    if len(t) > 300:
        corte = t.rfind(". ", 0, 300)
        t = t[:corte + 1] if corte > 80 else t[:300] + "..."
    return t
# =================================================================================

def texto_agora():
    d = datetime.datetime.now()
    dias = ["segunda-feira", "terca-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sabado", "domingo"]
    meses = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto",
             "setembro", "outubro", "novembro", "dezembro"]
    return "[Agora: %s, %d de %s de %d, %02d:%02d]" % (dias[d.weekday()], d.day, meses[d.month - 1], d.year, d.hour, d.minute)

def ler_config():
    return ler_arquivo_config("voz_config.txt") or {}

PORTA      = 5005
PORTA_DESCOBERTA = 5006   # o robo grita "ROBO_PROCURA" na rede e a ponte responde "ROBO_PC"

CAMINHOS = [r"C:\Program Files\eSpeak NG\espeak-ng.exe",
            r"C:\Program Files (x86)\eSpeak NG\espeak-ng.exe", "espeak-ng"]
ESPEAK = next((c for c in CAMINHOS if c == "espeak-ng" or os.path.exists(c)), "espeak-ng")

def ler_linhas(nome):
    """Le um [TOPICO] de texto (personalidade, frases), ignorando linhas vazias e comentarios (#)."""
    return [l.strip() for l in (linhas_do_topico(nome) or []) if l.strip() and not l.strip().startswith("#")]

# ---- Tocar a voz no PC (fone Bluetooth / caixa do notebook) ----
TRAVA_SOM_PC = threading.Lock()

def tocar_no_pc(dados):
    """Toca o WAV no dispositivo de som padrao do Windows, em segundo plano e um de cada vez."""
    def tocar():
        try:
            import winsound
            with TRAVA_SOM_PC:
                winsound.PlaySound(dados, winsound.SND_MEMORY)
        except Exception as e:
            registrar("Som no PC falhou: %s" % e)
    threading.Thread(target=tocar, daemon=True).start()

def silencio_igual(dados):
    """Um WAV de silencio com a mesma duracao (para a cabeca e a conversa seguirem no ritmo)."""
    with wave.open(io.BytesIO(dados), "rb") as w:
        par = w.getparams()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(par.nchannels); w.setsampwidth(par.sampwidth); w.setframerate(par.framerate)
        w.writeframes(b"\x00" * (par.nframes * par.nchannels * par.sampwidth))
    return buf.getvalue()

def melhorar_audio(arq, pico_pct):
    """Deixa o som mais limpo para o alto-falante pequeno:
    - silencio no comeco/fim (o robo nao 'come' a primeira silaba)
    - volume no ponto certo (sem estourar = sem chiado/cortes)"""
    with wave.open(arq, "rb") as w:
        par = w.getparams()
        amostras = array.array("h", w.readframes(par.nframes))
    if par.sampwidth != 2 or not amostras:
        return
    maior = max(1, max(abs(x) for x in amostras))
    fator = (32767 * pico_pct / 100.0) / maior
    amostras = array.array("h", (max(-32767, min(32767, int(x * fator))) for x in amostras))
    taxa = par.framerate * par.nchannels
    antes = array.array("h", [0] * int(taxa * 0.25))
    depois = array.array("h", [0] * int(taxa * 0.30))
    with wave.open(arq, "wb") as w:
        w.setnchannels(par.nchannels); w.setsampwidth(2); w.setframerate(par.framerate)
        w.writeframes((antes + amostras + depois).tobytes())

ABREVIACOES = {"sr", "sra", "srs", "dr", "dra", "prof", "profa", "av", "ex", "obs", "pag", "tel", "art"}

def marcar_pausas(texto, virgula_ms, ponto_ms):
    """Marca as pausas da pontuacao para o eSpeak (SSML). So conta sinal seguido de espaco:
    1.500,50, S/4, 10:42 e Dr. Silva continuam sem pausa. ; e : ficam no meio-termo."""
    saida, fim = "", 0
    for m in re.finditer(r"(\w*)([.,;:!?\u2026]+)[\"')\]]*\s+(?=\S)", texto):
        palavra, sinal = m.group(1), m.group(2)
        if sinal == "." and palavra.lower() in ABREVIACOES:
            continue
        ms = virgula_ms if sinal[-1] == "," else (virgula_ms + ponto_ms) // 2 if sinal[-1] in ";:" else ponto_ms
        saida += html.escape(texto[fim:m.end()], quote=False)
        if ms > 0:
            saida += '<break time="%dms"/> ' % ms
        fim = m.end()
    return saida + html.escape(texto[fim:], quote=False)

def gerar_wav(texto, pico=None):
    """Transforma o texto na voz do robo (WAV). pico=None usa o PICO do [VOZ]."""
    pasta = tempfile.mkdtemp()
    arq_txt, arq_wav = os.path.join(pasta, "t.txt"), os.path.join(pasta, "v.wav")
    try:
        c = ler_config()
        falta = [k for k in OBRIGATORIOS["voz_config.txt"] if not c.get(k)]
        if falta:
            raise ValueError("voz_config.txt: falta preencher " + ", ".join(falta))
        with open(arq_txt, "w", encoding="utf-8") as f:
            f.write(marcar_pausas(pronunciar(texto), int(float(c["PAUSA_VIRGULA_MS"].replace(",", "."))),
                                  int(float(c["PAUSA_PONTO_MS"].replace(",", ".")))))
        subprocess.run([ESPEAK, "-m", "-v", c["VOZ"], "-s", c["VELOCIDADE"], "-p", c["TOM"],
                        "-a", c["INTENSIDADE"], "-b", "1",
                        "-f", arq_txt, "-w", arq_wav], check=True, timeout=60)
        melhorar_audio(arq_wav, float(c["PICO"].replace(",", ".")) if pico is None else pico)
        with open(arq_wav, "rb") as f:
            return f.read()
    finally:
        for a in (arq_txt, arq_wav):
            if os.path.exists(a): os.remove(a)
        os.rmdir(pasta)

class Voz(BaseHTTPRequestHandler):
    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/status":                       # para saber se a ponte esta ligada
            dados = b"ok - ponte de voz ligada"
            self.send_response(200); self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(dados))); self.end_headers()
            self.wfile.write(dados); return
        if u.path == "/desligar" and self.client_address[0] == "127.0.0.1":
            self.send_response(200); self.end_headers(); self.wfile.write(b"desligando")
            registrar("Ponte desligada (reinicio)."); os._exit(0)
        if u.path in ("/personalidade", "/frases"):          # textos editaveis da pasta pc
            modo = parse_qs(u.query).get("modo", ["bravo"])[0]
            if modo not in cerebro.MODOS: modo = "bravo"
            nome = ("personalidade_" if u.path == "/personalidade" else "frases_espera_") + modo + ".txt"
            linhas = ler_linhas(nome)
            if u.path == "/frases":
                random.shuffle(linhas)                        # ordem diferente a cada pergunta
            texto = (" " if u.path == "/personalidade" else "\n").join(linhas)
            dados = texto.encode("utf-8")
            self.send_response(200 if linhas else 404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(dados))); self.end_headers()
            self.wfile.write(dados); return
        if u.path == "/verificar":                    # a placa pergunta: os ajustes estao completos?
            probs = verificar_config()
            texto = "OK" if not probs else "\n".join(probs)
            if probs: registrar("AJUSTES INCOMPLETOS: " + " | ".join(probs))
            dados = texto.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(dados))); self.end_headers()
            self.wfile.write(dados); return
        if u.path == "/ajustes_som_e_cabeca":                  # volume e cabeca (ajustes_som_e_cabeca.txt)
            cfg = ler_arquivo_config("ajustes_som_e_cabeca.txt") or {}
            dados = "\n".join("%s=%s" % kv for kv in cfg.items()).encode("utf-8")
            self.send_response(200 if cfg else 404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(dados))); self.end_headers()
            self.wfile.write(dados); return
        if u.path in ("/conversar", "/proxima", "/estado"):     # o cerebro (cerebro.py)
            qs = parse_qs(u.query)
            if u.path == "/conversar":
                texto = qs.get("texto", [""])[0].strip()[:4000]
                registrar("Pergunta: " + texto)
                resposta = json.dumps({"job": cerebro.novo_job(texto)})
            elif u.path == "/proxima":
                resposta = json.dumps(cerebro.proxima(qs.get("job", [""])[0]), ensure_ascii=False)
            else:
                resposta = cerebro.status()
            dados = resposta.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8" if u.path != "/estado" else "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(dados))); self.end_headers()
            self.wfile.write(dados); return
        if u.path == "/ajustes_microfone":            # so os numeros que a placa usa
            cfg = ler_arquivo_config("ajustes_microfone.txt") or {}
            chaves = ("PINO_SCK", "PINO_WS", "PINO_SD", "GANHO", "SENSIBILIDADE", "SILENCIO_FIM_MS", "MAX_FALA_SEG", "MIN_FALA_MS")
            dados = "\n".join("%s=%s" % (k, cfg[k]) for k in chaves if k in cfg).encode("utf-8")
            self.send_response(200 if dados else 404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(dados))); self.end_headers()
            self.wfile.write(dados); return
        if u.path in ("/buscar", "/ajustes_busca"):
            if u.path == "/buscar":
                qs = parse_qs(u.query)
                q = qs.get("q", [""])[0].strip()[:300]
                motor, res = buscar(q) if q else (None, [])
                if not res:
                    texto = ""
                elif qs.get("modo", ["completo"])[0] == "curto":
                    texto = resumo_curto(res)
                else:
                    texto = "[Resultados da internet para \"%s\" (fonte: %s)]\n" % (q, motor) + "\n".join(
                        "%d) %s: %s" % (i + 1, t, x) for i, (t, x) in enumerate(res))
            else:                                       # so as frases (nunca chaves)
                cfg = ler_arquivo_config("ajustes_busca.txt") or {}
                texto = "\n".join("%s=%s" % (k, v) for k, v in cfg.items() if k.startswith("FRASE_"))
            dados = texto.encode("utf-8")
            self.send_response(200 if dados else 404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(dados))); self.end_headers()
            self.wfile.write(dados); return
        if u.path in ("/agora", "/ia_config"):
            if u.path == "/agora":
                texto = texto_agora()
            else:
                texto = "\n".join(l.split("#")[0].replace(" ", "") for l in ler_linhas("ia_config.txt"))
            dados = texto.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(dados))); self.end_headers()
            self.wfile.write(dados); return
        if u.path != "/falar":
            self.send_response(404); self.end_headers(); return
        texto = parse_qs(u.query).get("texto", [""])[0].strip()[:3000]
        if not texto:                                  # "fala vazia" = pausa entre movimentos da cabeca
            c = ler_arquivo_config("ajustes_som_e_cabeca.txt") or {}
            try: ms = int(float(c.get("PAUSA_MOVIMENTO_MS", "300")))
            except ValueError: ms = 300
            taxa = 22050
            buf = io.BytesIO()
            with wave.open(buf, "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(taxa)
                w.writeframes(b"\x00\x00" * int(taxa * ms / 1000))
            dados = buf.getvalue()
            self.send_response(200); self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(dados))); self.end_headers()
            self.wfile.write(dados); return
        try:
            dados, c = gerar_wav(texto), ler_config()
            no_pc = c.get("TOCAR_NO_PC", "nao").lower() == "sim"
            no_robo = c.get("TOCAR_NO_ROBO", "sim").lower() == "sim"
            if no_pc:
                tocar_no_pc(dados)                     # caixa/fone do PC (o fone Bluetooth pareado no Windows)
            if not no_robo:
                dados = silencio_igual(dados)          # o robo recebe silencio do mesmo tamanho (fica no ritmo)
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(dados)))
            self.end_headers()
            self.wfile.write(dados)
            registrar("Falou: " + texto + ("  [PC]" if no_pc else "") + ("" if no_robo else "  [robo mudo]"))
        except Exception as e:
            registrar("ERRO: %s" % e)
            self.send_response(500); self.end_headers()

    def do_POST(self):
        u = urlparse(self.path)
        if u.path != "/ouvir":                        # o robo manda o audio que gravou (WAV)
            self.send_response(404); self.end_headers(); return
        tam = int(self.headers.get("Content-Length", "0") or 0)
        wav = self.rfile.read(tam) if 0 < tam <= 2000000 else b""
        resposta = ouvido.ouvir(wav) if wav else {"ouviu": "", "ignorar": True}
        dados = json.dumps(resposta, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(dados))); self.end_headers()
        self.wfile.write(dados)

    def log_message(self, *args):
        pass

def registrar(msg):
    linha = datetime.datetime.now().strftime("%d/%m %H:%M:%S ") + msg
    print(linha)
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ponte_voz.log"), "a", encoding="utf-8") as f:
            f.write(linha + "\n")
    except Exception:
        pass

# Se ja tem uma ponte ligada, nao abre outra
with socket.socket() as s:
    if s.connect_ex(("127.0.0.1", PORTA)) == 0:
        registrar("A ponte de voz JA ESTAVA ligada. Nada a fazer.")
        sys.exit(0)

def responder_descoberta():
    """Deixa o robo achar este PC sozinho, sem IP fixo."""
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    u.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    u.bind(("", PORTA_DESCOBERTA))
    while True:
        try:
            dados, quem = u.recvfrom(64)
            if dados.strip() == b"ROBO_PROCURA":
                u.sendto(b"ROBO_PC", quem)
                registrar("Robo encontrou o PC (robo em %s)" % quem[0])
        except Exception as e:
            registrar("Descoberta: %s" % e)

threading.Thread(target=responder_descoberta, daemon=True).start()

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cerebro
cerebro.iniciar({"ler_arquivo_config": ler_arquivo_config, "buscar": buscar, "resumo_curto": resumo_curto,
                 "ler_linhas": ler_linhas, "registrar": registrar, "agora": texto_agora})
import telegram_robo, casa
casa.iniciar({"ler_arquivo_config": ler_arquivo_config, "ler_chave": ler_chave, "registrar": registrar})
cerebro.F["casa"] = casa
telegram_robo.iniciar({"ler_arquivo_config": ler_arquivo_config, "ler_chave": ler_chave, "registrar": registrar,
                       "gerar_wav": gerar_wav}, cerebro)
import ouvido
ouvido.iniciar({"ler_arquivo_config": ler_arquivo_config, "registrar": registrar,
                "novo_job": cerebro.novo_job, "job_so_fala": cerebro.job_so_fala,
                "ultimo_fim": lambda: cerebro.ULTIMO_FIM})
registrar("Ponte de voz ligada na porta %d | eSpeak: %s" % (PORTA, ESPEAK))
for _p in verificar_config(): registrar("AJUSTE COM PROBLEMA: " + _p)
print("Teste no navegador: http://localhost:%d/falar?texto=Ola" % PORTA)
ThreadingHTTPServer(("0.0.0.0", PORTA), Voz).serve_forever()
