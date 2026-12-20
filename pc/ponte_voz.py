# Ponte de voz do robo (roda no PC) - usa o eSpeak NG, sem internet.
# A ESP32 pede:  http://IP_DO_PC:5005/falar?texto=Ola
# e recebe de volta um audio .wav para tocar no alto-falante.
# Para ligar: de dois cliques em "iniciar_voz.bat" (deixe a janela aberta).

import os, subprocess, tempfile
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

# ---- Ajustes da voz (pode mudar e reiniciar) ----
VOZ        = "pt-br+m3"   # pt-br + variante: m1..m7 (masculinas), f1..f5, croak, klatt
VELOCIDADE = "150"        # palavras por minuto (80 a 300)
TOM        = "35"         # 0 (grave) a 99 (agudo)
PORTA      = 5005

CAMINHOS = [r"C:\Program Files\eSpeak NG\espeak-ng.exe",
            r"C:\Program Files (x86)\eSpeak NG\espeak-ng.exe", "espeak-ng"]
ESPEAK = next((c for c in CAMINHOS if c == "espeak-ng" or os.path.exists(c)), "espeak-ng")

class Voz(BaseHTTPRequestHandler):
    def do_GET(self):
        u = urlparse(self.path)
        if u.path != "/falar":
            self.send_response(404); self.end_headers(); return
        texto = parse_qs(u.query).get("texto", [""])[0].strip()[:3000] or "Ola"
        pasta = tempfile.mkdtemp()
        arq_txt, arq_wav = os.path.join(pasta, "t.txt"), os.path.join(pasta, "v.wav")
        try:
            with open(arq_txt, "w", encoding="utf-8") as f:
                f.write(texto)
            subprocess.run([ESPEAK, "-v", VOZ, "-s", VELOCIDADE, "-p", TOM, "-b", "1",
                            "-f", arq_txt, "-w", arq_wav], check=True, timeout=60)
            dados = open(arq_wav, "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(dados)))
            self.end_headers()
            self.wfile.write(dados)
            print("Falou:", texto)
        except Exception as e:
            print("ERRO:", e)
            self.send_response(500); self.end_headers()
        finally:
            for a in (arq_txt, arq_wav):
                if os.path.exists(a): os.remove(a)
            os.rmdir(pasta)

    def log_message(self, *args):
        pass

print("Ponte de voz ligada na porta", PORTA, "| eSpeak:", ESPEAK)
print("Teste no navegador: http://localhost:%d/falar?texto=Ola" % PORTA)
ThreadingHTTPServer(("0.0.0.0", PORTA), Voz).serve_forever()
