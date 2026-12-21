# Ponte do robo (roda no PC): voz eSpeak NG + personalidade e frases (arquivos .txt desta pasta).
# A ESP32 pede:  http://IP_DO_PC:5005/falar?texto=Ola
# e recebe de volta um audio .wav para tocar no alto-falante.
# Para ligar: de dois cliques em "iniciar_voz.bat" (deixe a janela aberta).

import os, sys, socket, subprocess, tempfile, datetime, wave, array, threading, random
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

# ---- Ajustes: ficam nos .txt desta pasta (muda na hora, sem reiniciar e sem upload) ----
#   voz_config.txt   -> voz do eSpeak            (lido pela ponte)
#   ajustes_som_e_cabeca.txt  -> volume e cabeca do robo  (lido pela placa)
#   ia_config.txt    -> jeito da IA responder    (lido pela placa)
# Cada parametro OBRIGATORIO e a faixa de valores aceita (None = texto livre):
OBRIGATORIOS = {
    "voz_config.txt": {"VOZ": None, "TOM": (0, 99), "VELOCIDADE": (80, 450),
                       "INTENSIDADE": (10, 200), "PICO": (10, 100)},
    "ajustes_som_e_cabeca.txt": {"VOLUME": (0, 21), "EFEITO_ROBO": (0, 1), "FREQ_EFEITO": (1, 200),
                        "CANAL_LADOS": (0, 15), "CANAL_CIMA": (0, 15),
                        "LADOS_CENTRO": (0, 180), "CIMA_CENTRO": (0, 180),
                        "LADOS_MIN": (0, 180), "LADOS_MAX": (0, 180),
                        "CIMA_MIN": (0, 180), "CIMA_MAX": (0, 180),
                        "PENSANDO_LADOS": (0, 180), "PENSANDO_CIMA": (0, 180),
                        "PASSO_MOTOR": (1, 20), "TEMPO_PASSO_MS": (1, 200),
                        "ESPERA_FRASE_SEG": (1, 60)},
    "ia_config.txt": {"TEMPERATURA": (0, 2), "TOP_P": (0, 1), "REPETICAO": (0.5, 2),
                      "MAX_TOKENS": (20, 4000)},
}

def ler_arquivo_config(nome):
    """Le CHAVE = valor de um .txt desta pasta (o que vem depois de # e comentario)."""
    cfg = {}
    arq = os.path.join(os.path.dirname(os.path.abspath(__file__)), nome)
    try:
        for linha in open(arq, encoding="utf-8-sig"):
            linha = linha.split("#")[0].strip()
            if "=" in linha:
                k, v = [x.strip() for x in linha.split("=", 1)]
                cfg[k.upper()] = v
    except FileNotFoundError:
        return None
    return cfg

def verificar_config():
    """Confere TODOS os arquivos de ajuste. Devolve a lista de problemas (vazia = tudo certo)."""
    problemas = []
    for nome, regras in OBRIGATORIOS.items():
        cfg = ler_arquivo_config(nome)
        if cfg is None:
            problemas.append("FALTA O ARQUIVO %s" % nome); continue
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
    r = ler_arquivo_config("ajustes_som_e_cabeca.txt") or {}
    try:
        if float(r["LADOS_MIN"]) > float(r["LADOS_MAX"]): problemas.append("ajustes_som_e_cabeca.txt: LADOS_MIN maior que LADOS_MAX")
        if float(r["CIMA_MIN"]) > float(r["CIMA_MAX"]): problemas.append("ajustes_som_e_cabeca.txt: CIMA_MIN maior que CIMA_MAX")
        if r["CANAL_LADOS"] == r["CANAL_CIMA"]: problemas.append("ajustes_som_e_cabeca.txt: CANAL_LADOS e CANAL_CIMA iguais")
    except (KeyError, ValueError):
        pass
    return problemas

def ler_config():
    return ler_arquivo_config("voz_config.txt") or {}

PORTA      = 5005
PORTA_DESCOBERTA = 5006   # o robo grita "ROBO_PROCURA" na rede e a ponte responde "ROBO_PC"

CAMINHOS = [r"C:\Program Files\eSpeak NG\espeak-ng.exe",
            r"C:\Program Files (x86)\eSpeak NG\espeak-ng.exe", "espeak-ng"]
ESPEAK = next((c for c in CAMINHOS if c == "espeak-ng" or os.path.exists(c)), "espeak-ng")

def ler_linhas(nome):
    """Le um .txt da pasta pc, ignorando linhas vazias e comentarios (#)."""
    try:
        arq = os.path.join(os.path.dirname(os.path.abspath(__file__)), nome)
        return [l.strip() for l in open(arq, encoding="utf-8-sig") if l.strip() and not l.strip().startswith("#")]
    except FileNotFoundError:
        return []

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
            modo = "educado" if parse_qs(u.query).get("modo", ["bravo"])[0] == "educado" else "bravo"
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
        if u.path in ("/agora", "/ia_config"):
            if u.path == "/agora":
                d = datetime.datetime.now()
                dias = ["segunda-feira", "terca-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sabado", "domingo"]
                meses = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto",
                         "setembro", "outubro", "novembro", "dezembro"]
                texto = "[Agora: %s, %d de %s de %d, %02d:%02d]" % (dias[d.weekday()], d.day, meses[d.month - 1], d.year, d.hour, d.minute)
            else:
                texto = "\n".join(l.split("#")[0].replace(" ", "") for l in ler_linhas("ia_config.txt"))
            dados = texto.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(dados))); self.end_headers()
            self.wfile.write(dados); return
        if u.path != "/falar":
            self.send_response(404); self.end_headers(); return
        texto = parse_qs(u.query).get("texto", [""])[0].strip()[:3000] or "Ola"
        pasta = tempfile.mkdtemp()
        arq_txt, arq_wav = os.path.join(pasta, "t.txt"), os.path.join(pasta, "v.wav")
        try:
            with open(arq_txt, "w", encoding="utf-8") as f:
                f.write(texto)
            c = ler_config()
            falta = [k for k in OBRIGATORIOS["voz_config.txt"] if not c.get(k)]
            if falta:
                raise ValueError("voz_config.txt: falta preencher " + ", ".join(falta))
            subprocess.run([ESPEAK, "-v", c["VOZ"], "-s", c["VELOCIDADE"], "-p", c["TOM"],
                            "-a", c["INTENSIDADE"], "-b", "1",
                            "-f", arq_txt, "-w", arq_wav], check=True, timeout=60)
            melhorar_audio(arq_wav, float(c["PICO"].replace(",", ".")))
            dados = open(arq_wav, "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(dados)))
            self.end_headers()
            self.wfile.write(dados)
            registrar("Falou: " + texto)
        except Exception as e:
            registrar("ERRO: %s" % e)
            self.send_response(500); self.end_headers()
        finally:
            for a in (arq_txt, arq_wav):
                if os.path.exists(a): os.remove(a)
            os.rmdir(pasta)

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
registrar("Ponte de voz ligada na porta %d | eSpeak: %s" % (PORTA, ESPEAK))
for _p in verificar_config(): registrar("AJUSTE COM PROBLEMA: " + _p)
print("Teste no navegador: http://localhost:%d/falar?texto=Ola" % PORTA)
ThreadingHTTPServer(("0.0.0.0", PORTA), Voz).serve_forever()
