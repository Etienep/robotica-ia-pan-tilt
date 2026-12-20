# Ponte de voz do robo (roda no PC) - usa o eSpeak NG, sem internet.
# A ESP32 pede:  http://IP_DO_PC:5005/falar?texto=Ola
# e recebe de volta um audio .wav para tocar no alto-falante.
# Para ligar: de dois cliques em "iniciar_voz.bat" (deixe a janela aberta).

import os, sys, socket, subprocess, tempfile, datetime
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

# ---- Ajustes da voz: ficam no arquivo voz_config.txt (muda na hora, sem reiniciar) ----
PADRAO = {"VOZ": "pt-br+m3", "VELOCIDADE": "140", "TOM": "15"}

def ler_config():
    cfg = dict(PADRAO)
    arq = os.path.join(os.path.dirname(os.path.abspath(__file__)), "voz_config.txt")
    try:
        for linha in open(arq, encoding="utf-8"):
            linha = linha.split("#")[0].strip()
            if "=" in linha:
                k, v = [x.strip() for x in linha.split("=", 1)]
                if k.upper() in cfg and v: cfg[k.upper()] = v
    except FileNotFoundError:
        pass
    return cfg

PORTA      = 5005

CAMINHOS = [r"C:\Program Files\eSpeak NG\espeak-ng.exe",
            r"C:\Program Files (x86)\eSpeak NG\espeak-ng.exe", "espeak-ng"]
ESPEAK = next((c for c in CAMINHOS if c == "espeak-ng" or os.path.exists(c)), "espeak-ng")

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
        if u.path != "/falar":
            self.send_response(404); self.end_headers(); return
        texto = parse_qs(u.query).get("texto", [""])[0].strip()[:3000] or "Ola"
        pasta = tempfile.mkdtemp()
        arq_txt, arq_wav = os.path.join(pasta, "t.txt"), os.path.join(pasta, "v.wav")
        try:
            with open(arq_txt, "w", encoding="utf-8") as f:
                f.write(texto)
            c = ler_config()
            subprocess.run([ESPEAK, "-v", c["VOZ"], "-s", c["VELOCIDADE"], "-p", c["TOM"], "-b", "1",
                            "-f", arq_txt, "-w", arq_wav], check=True, timeout=60)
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

registrar("Ponte de voz ligada na porta %d | eSpeak: %s" % (PORTA, ESPEAK))
print("Teste no navegador: http://localhost:%d/falar?texto=Ola" % PORTA)
ThreadingHTTPServer(("0.0.0.0", PORTA), Voz).serve_forever()
