# Telegram do robo (roda no PC, dentro da ponte): conversa (texto e/ou audio) com o mesmo cerebro do robo.
# Nao precisa da placa nem do Arduino. Ajustes: ajustes_robo.txt [TELEGRAM] | chave: chaves_secretas.txt (TELEGRAM).
# So responde ao DONO (TELEGRAM_DONO). Outras pessoas sao ignoradas.

import io, json, re, time, uuid, wave, threading, urllib.request, urllib.error

F = {}          # funcoes da ponte (ler_arquivo_config, ler_chave, registrar, gerar_wav)
C = None        # o cerebro.py
COMANDOS = [("novo", "Esquece a conversa"), ("bravo", "Modo bravo"), ("educado", "Modo educado"),
            ("foco", "Modo foco"), ("visita", "Modo visita"), ("status", "Mostra o estado do cerebro")]


class ErroTelegram(Exception):
    def __init__(self, codigo, texto):
        super().__init__(texto)
        self.codigo = codigo


def iniciar(ferramentas, cerebro):
    global C
    F.update(ferramentas); C = cerebro
    threading.Thread(target=_rodar, daemon=True).start()

def _api(chave, metodo, dados=None, tempo=20, arquivo=None):
    """Chama o Telegram. As mensagens de erro nunca mostram a chave."""
    corpo, tipo = json.dumps(dados or {}).encode("utf-8"), "application/json"
    if arquivo:                                       # arquivo = (campo, nome, tipo, bytes)
        marca = uuid.uuid4().hex
        tipo = "multipart/form-data; boundary=" + marca
        corpo = "".join('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (marca, k, v)
                        for k, v in (dados or {}).items()).encode("utf-8")
        corpo += ('--%s\r\nContent-Disposition: form-data; name="%s"; filename="%s"\r\nContent-Type: %s\r\n\r\n'
                  % ((marca,) + arquivo[:3])).encode("utf-8") + arquivo[3] + ("\r\n--%s--\r\n" % marca).encode()
    pedido = urllib.request.Request("https://api.telegram.org/bot%s/%s" % (chave, metodo), data=corpo,
                                    headers={"Content-Type": tipo})
    try:
        with urllib.request.urlopen(pedido, timeout=tempo) as r:
            return json.loads(r.read().decode("utf-8")).get("result")
    except urllib.error.HTTPError as e:
        raise ErroTelegram(e.code, "Telegram respondeu %s" % e.code) from None
    except Exception as e:
        raise ErroTelegram(0, "sem conexao com o Telegram (%s)" % type(e).__name__) from None

def _config():
    c = F["ler_arquivo_config"]("ajustes_telegram.txt") or {}
    try: dono = int(c.get("TELEGRAM_DONO", "0"))
    except ValueError: dono = 0
    return c.get("TELEGRAM_LIGADO", "nao").lower() == "sim", dono

def _enviar(chave, chat, texto):
    texto = texto.strip() or "(sem resposta em texto)"
    for i in range(0, len(texto), 4000):              # o Telegram aceita ate 4096 letras por mensagem
        _api(chave, "sendMessage", {"chat_id": chat, "text": texto[i:i + 4000]})

def _mp3(texto, volume):
    """Voz do robo em MP3 (o Telegram nao aceita WAV como mensagem de voz)."""
    import lameenc                                    # instalado pelo reiniciar_tudo.bat
    with wave.open(io.BytesIO(F["gerar_wav"](texto, volume)), "rb") as w:
        enc = lameenc.Encoder()
        enc.set_bit_rate(64); enc.set_in_sample_rate(w.getframerate()); enc.set_channels(w.getnchannels())
        enc.set_quality(5); enc.silence()
        return bytes(enc.encode(w.readframes(w.getnframes())) + enc.flush())

def responder(chave, chat, texto):
    """Manda a resposta como no TELEGRAM_RESPOSTA: texto, audio ou ambos. Se o audio falhar, vai o texto."""
    c = F["ler_arquivo_config"]("ajustes_telegram.txt") or {}
    jeito = c.get("TELEGRAM_RESPOSTA", "texto").lower()
    if jeito != "audio" or not texto.strip(): _enviar(chave, chat, texto)
    if jeito == "texto" or not texto.strip(): return
    try:
        som = _mp3(texto, float(c.get("TELEGRAM_VOLUME_AUDIO", "80").replace(",", ".")))
        _api(chave, "sendVoice", {"chat_id": chat}, 60, ("voice", "robo.mp3", "audio/mpeg", som))
    except Exception as e:
        F["registrar"]("Telegram: audio falhou: %s" % e)
        if jeito == "audio": _enviar(chave, chat, texto)

def perguntar(texto, digitando=lambda: None):
    """Manda a pergunta para o cerebro e junta a resposta (sem frases de espera, avisos e movimentos)."""
    job, falas, t0, aviso = C.novo_job(texto), [], time.time(), 0
    while time.time() - t0 < 3600:
        p = C.proxima(job)
        if p["tipo"] == "fim": break
        if p["tipo"] == "fala" and not p.get("espera") and p.get("texto"): falas.append(p["texto"])
        if p["tipo"] == "pensando" or p.get("espera"):
            if time.time() - aviso > 4: aviso = time.time(); digitando()
            time.sleep(0.3)
    return " ".join(falas)

def tratar(chave, m, dono):
    """Cuida de uma mensagem recebida."""
    chat, quem = m.get("chat") or {}, (m.get("from") or {}).get("id")
    if chat.get("type") != "private" or not quem:
        return
    if time.time() - m.get("date", 0) > 300:          # mensagem velha (o PC estava desligado)
        return
    if dono == 0:                                     # ainda sem dono: so informa o numero, nao conversa
        F["registrar"]("Telegram: TELEGRAM_DONO vazio. Numero de quem escreveu: %s" % quem)
        return _enviar(chave, chat["id"], "Seu número é %s. No PC, coloque em ajustes_robo.txt [TELEGRAM]: "
                                          "TELEGRAM_DONO = %s. Salve e escreva de novo." % (quem, quem))
    if quem != dono:
        return F["registrar"]("Telegram: ignorei mensagem de outra pessoa (%s)" % quem)
    texto = (m.get("text") or "").strip()[:4000]
    if not texto:
        return _enviar(chave, chat["id"], "Por enquanto só entendo texto.")
    if texto.startswith("/"):                         # /foco -> foco
        texto = re.sub(r"^/(\w+)(@\w+)?", r"\1", texto)
    cmd = texto.lower()
    if cmd in ("start", "help"):
        return _enviar(chave, chat["id"], "Estou ligado. Escreva sua pergunta ou use:\n" +
                       "\n".join("/%s - %s" % c for c in COMANDOS))
    if cmd == "status":
        return _enviar(chave, chat["id"], C.status())
    if cmd == "calibrar":
        return _enviar(chave, chat["id"], "A cabeça só mexe pelo robô, não pelo Telegram.")
    F["registrar"]("Pergunta (Telegram): " + texto)
    def digitando():
        try: _api(chave, "sendChatAction", {"chat_id": chat["id"], "action": "typing"})
        except ErroTelegram: pass
    digitando()
    resposta = perguntar(texto, digitando)
    F["registrar"]("Respondeu (Telegram): " + resposta)
    responder(chave, chat["id"], resposta)

def _rodar():
    proximo, pronta, ultimo_erro = 0, None, ""
    while True:
        try:
            ligado, dono = _config()
            chave = F["ler_chave"]("TELEGRAM") if ligado else ""
            if not ligado or not chave:
                pronta = None; time.sleep(10); continue
            if not re.fullmatch(r"\d+:[A-Za-z0-9_-]+", chave):
                raise ErroTelegram(0, "a chave TELEGRAM do chaves_secretas.txt esta incompleta ou errada")
            if chave != pronta:
                eu = _api(chave, "getMe")
                _api(chave, "setMyCommands", {"commands": [{"command": a, "description": b} for a, b in COMANDOS]})
                pronta, proximo = chave, 0
                F["registrar"]("Telegram ligado: @%s%s" % (eu.get("username", "?"), "" if dono else " (falta TELEGRAM_DONO)"))
            for u in _api(chave, "getUpdates", {"offset": proximo, "timeout": 25, "allowed_updates": ["message"]}, 40) or []:
                proximo = u["update_id"] + 1
                try:
                    if u.get("message"): tratar(chave, u["message"], _config()[1])
                except Exception as e:
                    F["registrar"]("Telegram: erro na mensagem: %s" % e)
            ultimo_erro = ""
        except Exception as e:
            dica = {401: " (chave errada)", 404: " (chave errada)", 409: " (o bot esta aberto em outro programa)"}.get(getattr(e, "codigo", 0), "")
            if str(e) != ultimo_erro: F["registrar"]("Telegram: %s%s" % (e, dica))
            ultimo_erro = str(e); time.sleep(10)
