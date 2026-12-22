# Casa inteligente do robo (roda no PC, dentro da ponte): manda frases para o Assist do Home Assistant.
# So alcanca o que voce EXPOS ao Assist no Home Assistant (Configuracoes > Assistentes de voz > Expor).
# Ajustes: ajustes_robo.txt [CASA] | chave: chaves_secretas.txt (HOMEASSISTANT).

import json, urllib.request, urllib.error

F = {}          # funcoes da ponte (ler_arquivo_config, ler_chave, registrar)

def iniciar(ferramentas):
    F.update(ferramentas)

def _dados():
    c = F["ler_arquivo_config"]("ajustes_casa.txt") or {}
    return c, F["ler_chave"]("HOMEASSISTANT")

def ligada():
    c, chave = _dados()
    return c.get("CASA_LIGADA", "nao").lower() == "sim" and bool(chave) and bool(c.get("CASA_URL"))

def _pedir(caminho, dados=None, tempo=None):
    """Fala com o Home Assistant. As mensagens de erro nunca mostram a chave."""
    c, chave = _dados()
    try: limite = float(c.get("CASA_TEMPO_SEG", "15"))
    except ValueError: limite = 15
    try:
        pedido = urllib.request.Request(c["CASA_URL"].rstrip("/") + caminho,
                                        data=json.dumps(dados).encode("utf-8") if dados is not None else None,
                                        headers={"Authorization": "Bearer " + chave, "Content-Type": "application/json"})
        with urllib.request.urlopen(pedido, timeout=tempo or limite) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        dica = {401: "chave errada", 403: "acesso bloqueado", 404: "endereco errado"}.get(e.code, "")
        raise RuntimeError("Home Assistant respondeu %s %s" % (e.code, dica)) from None
    except Exception as e:
        raise RuntimeError("nao consegui falar com o Home Assistant (%s)" % type(e).__name__) from None

def mandar(frase):
    """Manda UMA frase ao Assist. Devolve (deu_certo, resposta falada do Home Assistant)."""
    d = _pedir("/api/conversation/process", {"text": frase, "language": "pt-BR"}).get("response") or {}
    fala = (((d.get("speech") or {}).get("plain") or {}).get("speech") or "").strip()
    certo = d.get("response_type") != "error"
    F["registrar"]("Casa: '%s' -> %s: %s" % (frase, "ok" if certo else "nao entendeu", fala))
    return certo, fala

def estado():
    c, chave = _dados()
    if c.get("CASA_LIGADA", "nao").lower() != "sim": return "desligada nos ajustes"
    if not chave: return "falta a chave HOMEASSISTANT no chaves_secretas.txt"
    try:
        _pedir("/api/", tempo=4)
        return "LIGADA"
    except RuntimeError as e:
        return "SEM CONEXAO - %s" % e
