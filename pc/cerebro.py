# Cerebro do robo (roda no PC, dentro da ponte): conversa com a IA (LM Studio), busca na internet,
# modo programador ABAP (codigo em partes, salvo em arquivo) e leitura de codigos grandes em pedacos.
# A placa so manda a pergunta (/conversar) e vai buscando o que falar (/proxima).
# Tudo que e ajustavel fica nos .txt desta pasta (ajustes_conversa.txt, ia_config.txt, personalidade_*.txt...).

import os, re, json, time, uuid, random, threading, unicodedata, urllib.request, urllib.error
import shutil, subprocess, tempfile

PASTA = os.path.dirname(os.path.abspath(__file__))
PASTA_CODIGOS = os.path.join(PASTA, "codigos")
PASTA_LER = os.path.join(PASTA_CODIGOS, "para_ler")
PASTA_VALIDADOR = os.path.join(PASTA, "validador")      # abaplint: instalar_validador.bat
ARQ_ESTADO = os.path.join(PASTA, "estado_conversa.json")
LM = "http://localhost:1234"
ULTIMO_FIM = 0  # quando o robo terminou a ultima resposta (o ouvido aceita continuar sem "Hey Jarvis")
F = {}          # funcoes da ponte (ler_arquivo_config, buscar, resumo_curto, ler_linhas, registrar)
JOBS = {}
MODOS = ("bravo", "educado", "foco", "visita")   # personalidades que podem ser a base (comandos do robo)
TRAVA = threading.Lock()


def iniciar(ferramentas):
    F.update(ferramentas)
    os.makedirs(PASTA_LER, exist_ok=True)


# ------------------------------------------------------------------ estado (modo, memoria) ----
def ler_estado():
    try:
        e = json.load(open(ARQ_ESTADO, encoding="utf-8"))
    except Exception:
        e = {}
    e.setdefault("base", e.get("modo") if e.get("modo") in MODOS else "bravo")
    e.setdefault("memorias", {"conversa": "", "abap": ""})   # uma memoria para cada assunto
    e.setdefault("modelo", ""); e.setdefault("ativo", "conversa")
    e.setdefault("ultimo_abap", 0); e.setdefault("ultimo_codigo", "")
    e.pop("modo", None); e.pop("resposta", None)
    return e

def salvar_estado(e):
    json.dump(e, open(ARQ_ESTADO, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

def cfg(nome):
    return F["ler_arquivo_config"](nome) or {}

def num(c, k, padrao):
    try:
        return float(str(c.get(k, padrao)).replace(",", "."))
    except ValueError:
        return padrao


# ------------------------------------------------------------------ fila de falas (jobs) ----
def novo_job(texto):
    jid = uuid.uuid4().hex[:8]
    with TRAVA:
        agora = time.time()
        for k in [k for k, j in JOBS.items() if agora - j["criado"] > 3600]:
            del JOBS[k]                                     # limpa conversas abandonadas
        JOBS[jid] = {"fila": [], "fim": False, "criado": agora, "ultimo": agora, "reset": False,
                     "espera": [], "n_espera": 0, "seguidas": 0, "status": ""}
    threading.Thread(target=_rodar, args=(jid, texto), daemon=True).start()
    return jid

def status_job(jid, texto):
    """O que o cerebro esta fazendo agora (o robo conta isso nos avisos demorados)."""
    with TRAVA:
        if jid in JOBS: JOBS[jid]["status"] = texto

def job_so_fala(frase):
    """Um job que so fala uma frase (ex.: quando chamam so "Hey Jarvis")."""
    jid = uuid.uuid4().hex[:8]
    with TRAVA:
        agora = time.time()
        JOBS[jid] = {"fila": [], "fim": True, "criado": agora, "ultimo": agora, "reset": False,
                     "espera": [], "n_espera": 0, "seguidas": 0, "status": ""}
    falar_texto(jid, frase)
    return jid

def emitir(jid, texto, lados=None, cima=None, aviso=False):
    item = {"tipo": "aviso" if aviso else "fala", "texto": texto}
    if lados is not None: item["lados"] = int(lados)
    if cima is not None: item["cima"] = int(cima)
    with TRAVA:
        if jid in JOBS: JOBS[jid]["fila"].append(item)

def falar_texto(jid, texto, lados=None, cima=None):
    """Quebra em frases: o robo comeca a falar logo e nao manda textos gigantes."""
    texto = re.sub(r"^\s*\[Agora:[^\]]*\]\s*", "", texto or "")      # a IA as vezes repete a data do comeco
    frases, atual = [], ""
    for f in re.split(r"(?<=[.!?;:])\s+", (texto or "").strip()):
        atual = (atual + " " + f).strip()
        if len(atual) >= 40:
            frases.append(atual); atual = ""
    if atual: frases.append(atual)
    for i, f in enumerate(frases):
        emitir(jid, f, lados if i == 0 else None, cima if i == 0 else None)

def proxima(jid):
    c = cfg("ajustes_som_e_cabeca.txt")
    conv = cfg("ajustes_conversa.txt")
    with TRAVA:
        j = JOBS.get(jid)
        if not j:
            return {"tipo": "fim"}
        agora = time.time()
        # as primeiras frases de espera saem rapido; depois, so de tempos em tempos (com o progresso)
        if j["seguidas"] < int(num(conv, "ESPERA_FRASES_SEGUIDAS", 2)):
            espera = num(c, "ESPERA_FRASE_SEG", 5)
        else:
            espera = num(conv, "ESPERA_DEPOIS_SEG", 90)
        if j["fila"]:
            item = j["fila"].pop(0)
            j["reset"] = True
            if item["tipo"] == "fala": j["seguidas"] = 0     # falou de verdade: recomeca a contagem
            return item
        if j["fim"]:
            del JOBS[jid]
            global ULTIMO_FIM
            ULTIMO_FIM = time.time()
            return {"tipo": "fim"}
        if j["reset"]:                       # o robo acabou de falar: conta a espera a partir de agora
            j["ultimo"], j["reset"] = agora, False
        if agora - j["ultimo"] >= espera:
            j["seguidas"] += 1
            if j["seguidas"] > int(num(conv, "ESPERA_FRASES_SEGUIDAS", 2)) and j["status"]:
                j["ultimo"], j["reset"] = agora, True        # espera longa: conta o progresso
                return {"tipo": "fala", "texto": conv.get("FRASE_PROGRESSO", "{status}").replace("{status}", j["status"]),
                        "espera": True}
            if not j["espera"]:
                e = ler_estado()
                j["espera"] = F["ler_linhas"]("frases_espera_%s.txt" % ("abap" if e["ativo"] == "abap" else e["base"])) or ["Só um instante."]
                random.shuffle(j["espera"])
            frase = j["espera"][j["n_espera"] % len(j["espera"])]
            j["n_espera"] += 1
            j["ultimo"], j["reset"] = agora, True
            return {"tipo": "fala", "texto": frase, "espera": True}
        return {"tipo": "pensando"}


# ------------------------------------------------------------------ LM Studio ----
def modelo_ativo():
    try:
        with urllib.request.urlopen(LM + "/api/v1/models", timeout=5) as r:
            d = json.loads(r.read().decode("utf-8"))
        for m in d.get("models", []):
            if m.get("type") == "llm" and m.get("loaded_instances"):
                return m["loaded_instances"][0].get("id") or m.get("key")
    except Exception:
        pass
    return ""

def _post_ia(req, tempo):
    dados = json.dumps(req).encode("utf-8")
    pedido = urllib.request.Request(LM + "/api/v1/chat", data=dados, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(pedido, timeout=tempo) as r:
            return 200, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")

def chamar_ia(entrada, sistema, modelo, max_tokens, estado=None, chave="conversa", raciocinio="off", ferramentas=None):
    """estado != None: usa e atualiza a memoria da conversa. Devolve o texto da IA (ou levanta erro)."""
    ia = cfg("ia_config.txt")
    req = {"model": modelo, "input": entrada, "reasoning": raciocinio or "off",
           "temperature": num(ia, "TEMPERATURA", 0.9), "top_p": num(ia, "TOP_P", 0.95),
           "repeat_penalty": num(ia, "REPETICAO", 1.1), "max_output_tokens": int(max_tokens),
           "store": estado is not None}
    if estado is None:                               # escrever/ler codigo: precisao, nao criatividade
        req["temperature"], req["repeat_penalty"] = num(ia, "TEMPERATURA_CODIGO", 0.2), num(ia, "REPETICAO_CODIGO", 1.0)
    if ferramentas:                                  # MCP do SAP: SO estas ferramentas, SO neste pedido
        ferramentas = [f for f in ferramentas if f in SAP_SO_LEITURA]
        if not ferramentas: raise RuntimeError("nenhuma ferramenta de leitura permitida")   # vazio poderia liberar todas
        req["integrations"] = [{"type": "plugin", "id": cfg("ajustes_sap.txt").get("SAP_PLUGIN", ""),
                                "allowed_tools": ferramentas}]
    continuar = bool(estado and estado["memorias"].get(chave) and estado.get("modelo") == modelo)
    if continuar: req["previous_response_id"] = estado["memorias"][chave]
    else: req["system_prompt"] = sistema
    # codigo tem limite proprio: memoria "abap", ou chamada sem memoria (so gerar_codigo e ler_codigo fazem isso)
    codigo = estado is None or chave == "abap"
    tempo = num(ia, "TEMPO_LIMITE_CODIGO_SEG", 1800) if codigo else num(ia, "TEMPO_LIMITE_IA_SEG", 300)
    cod, d = _post_ia(req, tempo)
    if cod != 200 and continuar:                     # memoria cheia/perdida: comeca de novo
        F["registrar"]("IA erro %s com memoria: tentando sem memoria" % cod)
        req.pop("previous_response_id", None); req["system_prompt"] = sistema
        cod, d = _post_ia(req, tempo)
    if cod != 200 and "reasoning" in str(d):        # modelo nao aceita desligar o thinking
        req.pop("reasoning", None)
        cod, d = _post_ia(req, tempo)
    if cod != 200:
        raise RuntimeError("LM Studio respondeu %s: %s" % (cod, str(d)[:200]))
    chamar_ia.ferramentas_usadas = [i.get("tool") or "?" for i in d.get("output", []) if i.get("type") == "tool_call"]
    chamar_ia.stats = d.get("stats") or {}
    chamar_ia.ultimos_tokens = int((d.get("stats") or {}).get("total_output_tokens", 0) or 0)
    if estado is not None:
        estado["memorias"][chave], estado["modelo"] = d.get("response_id", ""), modelo
        salvar_estado(estado)
    return "".join(i.get("content", "") for i in d.get("output", []) if i.get("type") == "message").strip()

def extrair_json(texto):
    a, b = texto.find("{"), texto.rfind("}")
    if a >= 0 and b > a:
        try:
            return json.loads(texto[a:b + 1])
        except ValueError:
            pass
    # resposta cortada no limite (JSON sem fechar): aproveita o texto da fala
    m = re.search(r'"fala"\s*:\s*"((?:[^"\\]|\\.)*)', texto, re.S)
    if m:
        try:
            fala = json.loads('"' + m.group(1) + '"')
        except ValueError:
            fala = m.group(1).replace('\\"', '"').replace("\\n", " ")
        return {"fala": fala}
    return None


# ------------------------------------------------------------------ cabeca ----
def limites(total=False):
    """Faixa que a IA usa nas conversas (NORMAL). total=True: limite fisico (so o "calibrar")."""
    c = cfg("ajustes_som_e_cabeca.txt")
    g = lambda k, p: int(num(c, k, p))
    if not total:
        c = dict(c)
        for k in ("LADOS_MIN", "LADOS_MAX", "CIMA_MIN", "CIMA_MAX"):
            if c.get(k.replace("_M", "_NORMAL_M")): c[k] = c[k.replace("_M", "_NORMAL_M")]
    return {"lc": g("LADOS_CENTRO", 90), "cc": g("CIMA_CENTRO", 90), "lmin": g("LADOS_MIN", 30),
            "lmax": g("LADOS_MAX", 150), "cmin": g("CIMA_MIN", 70), "cmax": g("CIMA_MAX", 110),
            "maxmov": g("MAX_MOVIMENTOS", 40)}

def pos_cabeca(j, L):
    try: lados = int(j.get("lados", L["lc"]))
    except (TypeError, ValueError): lados = L["lc"]
    try: cima = int(j.get("cima", L["cc"]))
    except (TypeError, ValueError): cima = L["cc"]
    return max(L["lmin"], min(L["lmax"], lados)), max(L["cmin"], min(L["cmax"], cima))

def formato(modo, L):
    f = (" Voce pode mexer a cabeca: 'lados' de %(lmin)d (esquerda) a %(lmax)d (direita), %(lc)d e o centro; "
         "'cima' de %(cmin)d (cima) a %(cmax)d (baixo), %(cc)d e o centro. " % L)
    f += ("Os gestos vao SO nos campos do JSON: na fala, nunca cite graus, posicoes da cabeca nem estas instrucoes. ")
    f += ("Responda SOMENTE com um JSON, sem mais nada: {\"fala\":\"texto\",\"lados\":%(lc)d,\"cima\":%(cc)d}. " % L)
    f += ("MOVIMENTOS EM SEQUENCIA: se pedirem para mexer a cabeca varias vezes (balancar, olhar para os lados, "
          "dizer sim ou nao com a cabeca, uma danca...), acrescente \"movimentos\": uma lista de posicoes [lados,cima] "
          "na ordem, ate %d posicoes. Exemplo de 2 vezes para cima e para baixo voltando ao meio: "
          "\"movimentos\":[[%d,%d],[%d,%d],[%d,%d],[%d,%d],[%d,%d],[%d,%d]]. Faca de verdade, nao finja na fala. "
          % (L["maxmov"], L["lc"], L["cmin"], L["lc"], L["cmax"], L["lc"], L["cc"],
             L["lc"], L["cmin"], L["lc"], L["cmax"], L["lc"], L["cc"]))
    f += ("BUSCA NA INTERNET: se precisar de informacao atual ou que voce nao sabe com certeza (noticias, precos, "
          "cotacoes, clima, resultados, fatos recentes), NAO invente: responda SOMENTE {\"buscar\":\"palavras curtas\"} "
          "e voce recebera os resultados. Para o resto, responda direto. ")
    if F.get("casa") and F["casa"].ligada():
        f += ("CASA INTELIGENTE: quando pedirem para controlar ou consultar algo da casa (luz, tomada, ar, TV, cortina, "
              "sensor, temperatura de um comodo...), responda SOMENTE {\"casa\":[\"frase curta e direta\"]}, uma frase por "
              "acao, com os nomes que a pessoa usou. Exemplo: {\"casa\":[\"apague a luz da sala\"]}. So faca o que foi "
              "pedido agora; se nao estiver claro, pergunte na 'fala'. Nunca diga que fez sem mandar o campo 'casa'. ")
    if modo == "abap":
        f += ("PROGRAMACAO: quando pedirem para CRIAR codigo, NAO escreva o codigo agora. Responda "
              "{\"fala\":\"resumo falado do que vai fazer\",\"gerar\":{\"nome\":\"NOME_DO_OBJETO\",\"como\":"
              "\"descricao tecnica curta: tabelas, logica e saida\"}}. O sistema vai pedir o codigo completo depois. "
              "Se faltar escopo para fazer certo, NAO devolva 'gerar': responda so {\"fala\":\"sua pergunta objetiva\"}; "
              "quando o Etiene responder, ai sim devolva o 'gerar' ajustado. "
              "Quando pedirem para LER/ANALISAR um arquivo da lista de arquivos disponiveis, responda "
              "{\"ler\":\"nome_exato_do_arquivo\"}. Para explicar codigo, fale do contexto e do que cada trecho faz, "
              "nunca leia o codigo linha a linha em voz alta. ")
    return f


# ------------------------------------------------------------------ assunto: programacao? ----
def normalizar(t):
    t = unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode().lower()
    return " " + re.sub(r"[^a-z0-9/_\- ]", " ", t) + " "

def lista(conv, chave):
    return [normalizar(p).strip() for p in conv.get(chave, "").split(",") if p.strip()]

def eh_programacao(texto, est, conv):
    """Programacao se a pergunta tem palavra de codigo, OU se e continuacao de um assunto de codigo recente."""
    t = re.sub(r"\s+", " ", normalizar(texto))
    if any(" %s " % p in t for p in lista(conv, "PALAVRAS_PROGRAMACAO")):
        return True
    janela = num(conv, "MINUTOS_CONTINUACAO", 10) * 60
    if est.get("plano_pendente") and time.time() - est.get("ultimo_abap", 0) < janela:
        return True                                  # o robo perguntou o escopo: a resposta e do assunto codigo
    if est.get("ativo") == "abap" and time.time() - est.get("ultimo_abap", 0) < janela:
        return any(" %s " % p in t for p in lista(conv, "PALAVRAS_CONTINUACAO"))
    return False


def pede_codigo(texto):
    """O Etiene pediu para ESCREVER algo (faca, crie, gere...)? So vale dentro do assunto de programacao."""
    return bool(re.search(r"\b(faz|faca|fazer|crie|cria|criar|gere|gera|gerar|escreva|escreve|escrever|monte|monta|"
                          r"montar|desenvolva|desenvolve|desenvolver|implemente|implementa|implementar)\b",
                          normalizar(texto)))

def frase_busca(busca, chave, base):
    """Frase da busca; no modo VISITA usa a versao gentil (CHAVE_VISITA)."""
    return (busca.get(chave + "_VISITA") if base == "visita" else "") or busca.get(chave, "")

def pede_resposta_longa(texto, conv, base=""):
    # modo FOCO: so com pedido explicito de detalhe (lista propria)
    t = re.sub(r"\s+", " ", normalizar(texto))
    return any(" %s " % p in t for p in lista(conv, "PALAVRAS_RESPOSTA_LONGA" + ("_FOCO" if base == "foco" else "")))


def executar_movimentos(jid, movs, L):
    """Sequencia de posicoes da cabeca. Cada uma vai como uma 'fala vazia': a placa mexe a cabeca
    e a ponte devolve um silencio curto (a pausa entre os movimentos). Funciona sem upload."""
    if not isinstance(movs, list):
        return
    n = 0
    for m in movs[:L["maxmov"]]:
        if isinstance(m, dict):
            m = [m.get("lados", L["lc"]), m.get("cima", L["cc"])]
        if not isinstance(m, (list, tuple)) or len(m) < 2:
            continue
        lados, cima = pos_cabeca({"lados": m[0], "cima": m[1]}, L)
        emitir(jid, "", lados, cima)
        n += 1
    if n: emitir(jid, "(%d movimentos de cabeca)" % n, aviso=True)


# ------------------------------------------------------------------ SAP (MCP), so leitura ----
# TRAVA: so estas ferramentas podem ser usadas, mesmo que o ajustes_robo.txt [SAP] cite outras.
# Todas sao [read-only] na documentacao do servidor. Nada aqui cria, altera, ativa, libera ou executa.
SAP_SO_LEITURA = frozenset("""ListTransports GetTransport ReadTransportObjects GetProgram GetInclude GetClass GetInterface
    GetFunctionModule GetTable GetStructure GetDataElement GetDomain GetDdl GetWhereUsed GetEnhancements GetEnhancementSpot
    CheckProgram CheckClass CheckDdl RuntimeListFeeds RuntimeGetDumpById GetPackageContents GetInactiveObjects
    SearchObject""".split())

REGRAS_SAP = (" Nesta mensagem voce consulta o SAP do Etiene com as ferramentas que recebeu. REGRAS: chame a ferramenta "
              "antes de responder e responda SO com o que ela devolver; nunca invente. Se der erro, diga o erro. Quando a "
              "ferramenta tiver os parametros, use background=false e detail=terse. Ao ler codigo-fonte, peca no maximo 150 "
              "linhas por vez (start_line e end_line). Codigos do SAP: request tipo K = Workbench, W = Customizing; status "
              "D = modificavel, R = liberada. Responda em texto corrido, sem JSON e sem tabela, curto, para ser falado; em "
              "listas, diga o total e no maximo 10 itens.")

def grupos_sap():
    """Le os GRUPO_... do [SAP]: {nome: (palavras, ferramentas)}."""
    g = {}
    for k, v in cfg("ajustes_sap.txt").items():
        if k.startswith("GRUPO_") and ">" in v:
            palavras, ferr = v.split(">", 1)
            g[k[6:]] = ([normalizar(p).strip() for p in palavras.split(",") if p.strip()],
                        [f.strip() for f in ferr.split(",") if f.strip()])
    return g

def verificar_sap():
    c, probs = cfg("ajustes_sap.txt"), []
    if c.get("SAP_LIGADO", "").lower() not in ("sim", "nao"):
        probs.append("ajustes_sap.txt: SAP_LIGADO = '%s' (use: sim | nao)" % c.get("SAP_LIGADO", ""))
    for nome, (_, ferr) in grupos_sap().items():
        fora = [f for f in ferr if f not in SAP_SO_LEITURA]
        if fora: probs.append("ajustes_sap.txt: GRUPO_%s cita ferramenta bloqueada ou errada: %s" % (nome, ", ".join(fora)))
    return probs

def escolher_ferramentas(texto, est):
    """Decide SEM gastar tokens quais ferramentas a pergunta precisa. Devolve (grupos, ferramentas) ou ([], [])."""
    if cfg("ajustes_sap.txt").get("SAP_LIGADO", "nao").lower() != "sim" or est["base"] == "visita" or est.get("plano_pendente"):
        return [], []
    t = re.sub(r"\s+", " ", normalizar(texto))
    if pede_codigo(texto) and re.search(r" (programa|report|relatorio|classe|codigo|cds|funcao|alv|interface|metodo) ", t):
        return [], []                                # pediu para ESCREVER codigo: segue o caminho normal
    pontos = []
    for nome, (palavras, ferr) in grupos_sap().items():
        achou = [p for p in palavras if " %s " % p in t]
        if achou: pontos.append((max(len(p) for p in achou), len(achou), nome, ferr))
    pontos.sort(reverse=True)                        # a expressao mais especifica ganha
    ferramentas = []
    for _, _, _, ferr in pontos[:2]:
        ferramentas += [f for f in ferr if f in SAP_SO_LEITURA and f not in ferramentas]
    return [p[2] for p in pontos[:2]], ferramentas[:6]

def consultar_sap(jid, texto, grupos, ferramentas, modelo, est):
    c = cfg("ajustes_sap.txt")
    emitir(jid, "(SAP: liguei so %s)" % ", ".join(ferramentas), aviso=True)
    status_job(jid, "consultando o SAP")
    sistema = (" ".join(F["ler_linhas"]("personalidade_%s.txt" % est["base"])) or "Voce e o robo do Etiene.") + REGRAS_SAP
    antes = est.get("ultimo_sap") or {}
    entrada = F["agora"]() + " " + texto
    if antes and time.time() - antes.get("quando", 0) < 600:      # "e a primeira?" ainda faz sentido
        entrada = "[Consulta anterior: '%s'. Resposta: %s]\n%s" % (antes["pergunta"], antes["resposta"], entrada)
    t0 = time.time()
    try:
        resp = chamar_ia(entrada, sistema, modelo, num(c, "SAP_MAX_TOKENS", 1500), ferramentas=ferramentas)
    except Exception as e:
        F["registrar"]("SAP falhou: %s" % str(e)[:300])
        emitir(jid, "(SAP: %s)" % str(e)[:200], aviso=True)
        return falar_texto(jid, c.get("FRASE_SAP_FALHOU", "Nao consegui consultar o SAP."))
    usadas = chamar_ia.ferramentas_usadas
    F["registrar"]("SAP (%s) | ligadas: %s | usadas: %s | tokens: %s entrada, %s saida | %.0f s"
                   % (", ".join(grupos), ", ".join(ferramentas), ", ".join(usadas) or "NENHUMA",
                      chamar_ia.stats.get("input_tokens", "?"), chamar_ia.ultimos_tokens, time.time() - t0))
    if not usadas or not resp:                       # respondeu sem consultar = pode ser invencao: nao fala
        return falar_texto(jid, c.get("FRASE_SAP_SEM_CONSULTA", "Nao consultei o SAP, entao nao vou inventar."))
    j = extrair_json(resp) or {}
    resp = str(j.get("fala") or resp)
    est["ultimo_sap"] = {"pergunta": texto[:300], "resposta": resp[:1500], "quando": time.time()}; salvar_estado(est)
    falar_texto(jid, resp)

# ------------------------------------------------------------------ fluxo principal ----
def _rodar(jid, texto):
    try:
        processar(jid, texto)
    except Exception as e:
        F["registrar"]("ERRO no cerebro: %s" % e)
        emitir(jid, "Erro na ponte: %s" % str(e)[:150], aviso=True)
        frase = cfg("ajustes_conversa.txt").get("FRASE_ERRO", "")
        if frase: emitir(jid, frase)
    finally:
        with TRAVA:
            if jid in JOBS: JOBS[jid]["fim"] = True

def processar(jid, texto):
    est = ler_estado()
    conv = cfg("ajustes_conversa.txt")
    L = limites()
    cmd = texto.strip().lower()

    # ---- comandos ----
    if cmd == "novo":
        est["memorias"] = {"conversa": "", "abap": ""}; est["ativo"] = "conversa"
        est.pop("plano_pendente", None); est.pop("ultimo_sap", None); salvar_estado(est)
        return falar_texto(jid, conv.get("FRASE_NOVO", "Pronto."), L["lc"], L["cc"])
    if cmd == "calibrar":                            # teste fixo dos limites (sem IA): para filmar e ajustar
        L = limites(total=True)
        falar_texto(jid, "Calibrando. Lados: esquerda, direita. Depois cima e baixo. Duas vezes.", L["lc"], L["cc"])
        seq = []
        for _ in range(2):
            seq += [[L["lmin"], L["cc"]], [L["lc"], L["cc"]], [L["lmax"], L["cc"]], [L["lc"], L["cc"]],
                    [L["lc"], L["cmin"]], [L["lc"], L["cc"]], [L["lc"], L["cmax"]], [L["lc"], L["cc"]]]
        emitir(jid, "(calibrar: lados %d a %d, cima %d a %d, centro %d/%d)"
               % (L["lmin"], L["lmax"], L["cmin"], L["cmax"], L["lc"], L["cc"]), aviso=True)
        L2 = dict(L); L2["maxmov"] = max(L["maxmov"], len(seq))
        return executar_movimentos(jid, seq, L2)
    cmd = re.sub(r"^modo\s+", "", cmd.rstrip(" .!"))     # aceita "foco" ou "modo foco"
    if cmd in MODOS:
        est["base"], est["memorias"] = cmd, {"conversa": "", "abap": ""}; salvar_estado(est)
        return falar_texto(jid, conv.get("FRASE_MODO_" + cmd.upper(), "Modo " + cmd), L["lc"], L["cc"])

    busca = cfg("ajustes_busca.txt")
    modelo = modelo_ativo()
    if not modelo:                                   # cerebro desligado: so a internet
        emitir(jid, "(cerebro desligado: respondendo pela busca na internet)", aviso=True)
        falar_texto(jid, frase_busca(busca, "FRASE_SEM_CEREBRO", est["base"]))
        motor, res = F["buscar"](texto)
        return falar_texto(jid, F["resumo_curto"](res) if res else frase_busca(busca, "FRASE_BUSCA_FALHOU", est["base"]))

    if est.get("modelo") != modelo:
        est["memorias"] = {"conversa": "", "abap": ""}
        emitir(jid, "(modelo ativo: %s)" % modelo, aviso=True)

    # SAP: liga sozinho so as ferramentas de leitura que a pergunta precisa (e nenhuma nas outras perguntas)
    grupos, ferramentas = escolher_ferramentas(texto, est)
    if ferramentas:
        return consultar_sap(jid, texto, grupos, ferramentas, modelo, est)

    # personalidade: SEMPRE a base (bravo, ou educado se pedido); assunto de codigo soma as regras tecnicas
    # modo VISITA: nunca liga as regras de codigo (nem mostra arquivos/codigos do trabalho para a IA)
    abap = est["base"] != "visita" and eh_programacao(texto, est, conv)
    est["ativo"] = "abap" if abap else "conversa"
    if abap:
        est["ultimo_abap"] = time.time()
        emitir(jid, "(assunto de programacao: regras ABAP ligadas)", aviso=True)
    salvar_estado(est)
    modo = "abap" if abap else est["base"]
    chave = "abap" if abap else "conversa"
    sistema = " ".join(F["ler_linhas"]("personalidade_%s.txt" % est["base"])) or "Voce e o robo do Etiene."
    if abap:
        sistema += " " + " ".join(F["ler_linhas"]("personalidade_abap.txt"))
    sistema_codigo = sistema + (" Voce esta escrevendo ou analisando codigo agora: siga EXATAMENTE o formato "
                                "pedido na mensagem (nada de JSON, a nao ser que a mensagem peca).")
    sistema += formato(modo, L)
    ia = cfg("ia_config.txt")
    raciocinio = ia.get("RACIOCINIO_CODIGO", "off") if abap else "off"
    max_tok = num(ia, "MAX_TOKENS_CODIGO" if abap else "MAX_TOKENS", 300)

    entrada = F["agora"]() + " " + texto
    if not abap and pede_resposta_longa(texto, conv, est["base"]):     # "conta uma historia", "explica"...
        max_tok = num(ia, "MAX_TOKENS_LONGA", 1000)
        entrada += " " + conv.get("INSTRUCAO_RESPOSTA_LONGA", "")
        emitir(jid, "(pedido de resposta completa)", aviso=True)
    if modo == "abap":
        entrada = contexto_codigo(est, texto) + entrada
    t0 = time.time()
    if abap: status_job(jid, conv.get("STATUS_PENSANDO_CODIGO", "pensando no código"))
    resp = chamar_ia(entrada, sistema, modelo, max_tok, est, chave, raciocinio)
    j = extrair_json(resp) or {"fala": resp}
    emitir(jid, "(a IA respondeu em %.1f s)" % (time.time() - t0), aviso=True)

    # ---- a IA pediu algo da casa (Home Assistant) ----
    if j.get("casa") and F.get("casa") and F["casa"].ligada():
        frases = j["casa"] if isinstance(j["casa"], list) else [j["casa"]]
        for frase in [str(x).strip() for x in frases if str(x).strip()][:5]:
            emitir(jid, "(casa: %s)" % frase, aviso=True)
            try:
                certo, fala = F["casa"].mandar(frase)
                falar_texto(jid, fala or ("Feito." if certo else cfg("ajustes_casa.txt").get("FRASE_CASA_FALHOU", "")))
            except RuntimeError as e:
                F["registrar"]("Casa: %s" % e)
                falar_texto(jid, cfg("ajustes_casa.txt").get("FRASE_CASA_FALHOU", ""))
                break
        return

    # ---- a IA pediu busca ----
    if j.get("buscar"):
        termos = str(j["buscar"])
        emitir(jid, "(a IA pediu busca: %s)" % termos, aviso=True)
        falar_texto(jid, frase_busca(busca, "FRASE_VOU_BUSCAR", est["base"]))
        motor, res = F["buscar"](termos)
        if res:
            r = "[Resultados da internet para \"%s\"]\n" % termos + "\n".join(
                "%d) %s: %s" % (i + 1, t, x) for i, (t, x) in enumerate(res))
            entrada = ("Pergunta: %s\n%s\nUse esses resultados para responder, do seu jeito, no formato JSON "
                       "com fala, lados e cima. Nao peca outra busca." % (texto, r))
        else:
            entrada = ("Pergunta: %s\nA busca na internet falhou. Responda so o que souber, avisando que nao "
                       "conseguiu confirmar, no formato JSON com fala, lados e cima." % texto)
        resp = chamar_ia(entrada, sistema, modelo, max_tok, est, chave, raciocinio)
        j = extrair_json(resp) or {"fala": resp}
        if not j.get("fala"): j["fala"] = frase_busca(busca, "FRASE_BUSCA_FALHOU", est["base"])

    lados, cima = pos_cabeca(j, L)
    if j.get("fala"):
        falar_texto(jid, str(j["fala"]), lados, cima)
    executar_movimentos(jid, j.get("movimentos"), L)

    # ---- modo programador ----
    if modo == "abap" and isinstance(j.get("gerar"), dict):
        if str(j.get("fala", "")).strip().endswith("?"):
            # fez pergunta de escopo: NAO gera ainda; guarda o plano e espera a resposta do Etiene
            antes = (est.get("plano_pendente") or {}).get("pedido", "")
            est["plano_pendente"] = {"pedido": (antes + " / " + texto) if antes else texto, "gerar": j["gerar"]}
            salvar_estado(est)
            emitir(jid, "(plano guardado: esperando sua resposta para gerar)", aviso=True)
        else:
            pedido = (est.get("plano_pendente") or {}).get("pedido", "")
            est.pop("plano_pendente", None); salvar_estado(est)
            gerar_codigo(jid, j["gerar"], (pedido + " / " + texto) if pedido else texto,
                         sistema_codigo, modelo, est, conv, raciocinio)
    elif modo == "abap" and j.get("ler"):
        ler_codigo(jid, str(j["ler"]), sistema_codigo, modelo, est, conv, raciocinio)
    elif modo == "abap":
        # sem plano pronto: se a IA fez pergunta sobre um pedido de codigo, a proxima mensagem continua no assunto
        pend = est.get("plano_pendente") or {}
        voltas = int(pend.get("voltas", 0))
        if "?" in str(j.get("fala", "")) and (pend or pede_codigo(texto)) and voltas < 3:
            antes = pend.get("pedido", "")
            est["plano_pendente"] = {"pedido": (antes + " / " + texto) if antes else texto,
                                     "gerar": pend.get("gerar", {}), "voltas": voltas + 1}
            emitir(jid, "(pedido de codigo guardado: esperando sua resposta)", aviso=True)
        else:
            est.pop("plano_pendente", None)          # respondeu sem perguntar (ou perguntou demais): encerra
        salvar_estado(est)


# ------------------------------------------------------------------ modo programador ----
def nome_seguro(n):
    return re.sub(r"[^A-Za-z0-9_\-]", "_", str(n or "CODIGO").strip())[:60] or "CODIGO"

def meta_ler(nome):
    try:
        return json.load(open(os.path.join(PASTA_CODIGOS, nome + ".json"), encoding="utf-8"))
    except Exception:
        return None

def meta_salvar(m):
    json.dump(m, open(os.path.join(PASTA_CODIGOS, m["nome"] + ".json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

def contexto_codigo(est, pergunta):
    """Informa a IA dos arquivos disponiveis e do ultimo codigo (e do trecho pedido, se citar 'parte N')."""
    arqs = sorted(os.listdir(PASTA_LER)) if os.path.isdir(PASTA_LER) else []
    c = "[Arquivos disponiveis para ler: %s]\n" % (", ".join(arqs) if arqs else "nenhum")
    pend = est.get("plano_pendente")
    if pend:
        c += ("[Plano PENDENTE (voce fez uma pergunta de escopo e o Etiene esta respondendo agora): pedido '%s', "
              "plano %s. Com a resposta dele, devolva o 'gerar' ajustado.]\n"
              % (pend.get("pedido", ""), json.dumps(pend.get("gerar", {}), ensure_ascii=False)[:1500]))
    m = meta_ler(est.get("ultimo_codigo", ""))
    if m:
        c += "[Ultimo codigo trabalhado: %s (%s). Partes:\n" % (m["nome"], m.get("origem", "gerado"))
        for i, p in enumerate(m["partes"]):
            c += "  %d) %s - %s\n" % (i + 1, p["titulo"], p.get("explicacao", "")[:300])
        c += "]\n"
        for n in sorted(set(int(x) for x in re.findall(r"(?:parte|trecho|pedaco|bloco)\s*(\d+)", pergunta.lower()))):
            if 1 <= n <= len(m["partes"]):
                c += "[Codigo da parte %d]\n%s\n" % (n, m["partes"][n - 1]["codigo"][:12000])
    return c

def tirar_cercas(t):
    """Tira as marcas ``` que a IA coloca em volta do codigo (em qualquer lugar)."""
    return re.sub(r"(?m)^\s*```[a-zA-Z]*\s*$\n?", "", t).strip("\n")

def ler_parte(resp):
    """Separa FALA e codigo. Se a IA devolveu JSON mesmo assim, aproveita o que der."""
    j = extrair_json(resp) if resp.strip().startswith("{") else None
    if j:
        fala = str(j.get("fala", ""))
        g = j.get("gerar") if isinstance(j.get("gerar"), dict) else {}
        cod = j.get("codigo") or "\n".join(str(x) for x in (g.get("partes") or []))
        return fala, tirar_cercas(str(cod)), True
    fala = ""
    mf = re.search(r"^\s*FALA:\s*(.+)$", resp, re.M)
    if mf:
        fala = mf.group(1).strip()
        resp = resp.replace(mf.group(0), "", 1)
    return fala, tirar_cercas(resp.replace("*FIM_PARTE", "")).strip("\n"), "*FIM_PARTE" in resp

def separar_blocos(codigo):
    """Divide o codigo pelos marcadores '*>>> BLOCO: titulo'. Sem marcadores: pedacos de ~60 linhas."""
    blocos, atual, titulo = [], [], "inicio"
    for l in codigo.splitlines():
        m = re.match(r"^\s*\*>>>\s*BLOCO:\s*(.+)$", l)
        if m:
            if any(x.strip() for x in atual): blocos.append((titulo, "\n".join(atual).strip("\n")))
            titulo, atual = m.group(1).strip(), []
        else:
            atual.append(l)
    if any(x.strip() for x in atual): blocos.append((titulo, "\n".join(atual).strip("\n")))
    if len(blocos) <= 1:
        linhas = codigo.splitlines()
        blocos = [("linhas %d a %d" % (k + 1, min(k + 60, len(linhas))), "\n".join(linhas[k:k + 60]))
                  for k in range(0, len(linhas), 60)] or [("codigo", codigo)]
    return blocos

def parece_codigo(t):
    """Confere se a IA escreveu codigo mesmo (e nao uma conversa ou nada)."""
    if not t.strip(): return False
    if "*>>> BLOCO" in t: return True
    inicio = (r"(?im)^\s*(report|program|class|endclass|interface|types|data|tables|constants|select|select-options|"
              r"parameters|start-of-selection|form|endform|method|endmethod|function|endfunction|loop|endloop|try|"
              r"endtry|define|import|from|def|const|let|var|public|private|return|@\w+)\b[^?\n]*$")
    return len(re.findall(inicio, t)) >= 3

def validar_abap(codigo, nome, versao="v757"):
    """Confere a sintaxe com o abaplint (local). Devolve None se nao deu para validar, ou a lista de erros
    [(linha, mensagem)], vazia = sintaxe certa. Nao confere se objetos e campos do SAP existem no sistema."""
    programa = os.path.join(PASTA_VALIDADOR, "node_modules", "@abaplint", "cli", "abaplint")
    node = shutil.which("node")
    if not node or not os.path.exists(programa):
        return None
    if re.search(r"(?im)^\s*define\s+(root\s+|custom\s+|abstract\s+)*(view|entity)\b", codigo): ext = "ddls.asddls"
    elif re.search(r"(?im)^\s*class\s+z\w+\s+definition\b[^.]*\bpublic\b", codigo): ext = "clas.abap"
    elif re.search(r"(?im)^\s*interface\s+z\w+\s+public\b", codigo): ext = "intf.abap"
    else: ext = "prog.abap"
    pasta = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(pasta, "src"))
        with open(os.path.join(PASTA_VALIDADOR, "abaplint.json"), encoding="utf-8") as f: regra = json.load(f)
        regra["syntax"]["version"] = versao
        with open(os.path.join(pasta, "abaplint.json"), "w", encoding="utf-8") as f: json.dump(regra, f)
        with open(os.path.join(pasta, "src", nome.lower() + "." + ext), "w", encoding="utf-8") as f: f.write(codigo + "\n")
        saida = os.path.join(pasta, "erros.json")
        r = subprocess.run([node, programa, "abaplint.json", "--outformat", "json", "--outfile", saida], cwd=pasta,
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, timeout=120,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if not os.path.exists(saida):
            raise RuntimeError(r.stderr.decode("utf-8", "replace")[:200] or "sem resposta")
        with open(saida, encoding="utf-8") as f: erros = json.load(f)
        # primeiro os comandos invalidos (a causa); os "not found" costumam ser consequencia deles
        erros.sort(key=lambda e: ("parser_error" not in e["key"], e["start"]["row"]))
        return [(e["start"]["row"], e["description"]) for e in erros]
    except Exception as e:
        F["registrar"]("Validador falhou: %s" % str(e)[:200])
        return None
    finally:
        shutil.rmtree(pasta, ignore_errors=True)

def pedir_correcao(codigo, erros, sistema, modelo, max_tok, raciocinio):
    linhas = codigo.splitlines()
    lista = "\n".join("- linha %d: %s | trecho: %s" % (n, msg, linhas[n - 1].strip()[:120] if 0 < n <= len(linhas) else "")
                      for n, msg in erros[:20])
    resp = chamar_ia("O validador de sintaxe ABAP REPROVOU o programa abaixo.\n\nERROS:\n%s\n\nPROGRAMA:\n%s\n\n"
                     "Corrija a CAUSA de cada erro e reescreva o programa COMPLETO. Um comando reprovado tem sintaxe que nao "
                     "existe: troque por uma forma simples e classica que voce tem certeza que existe. Mantenha o que ja "
                     "estava certo e o que foi pedido. Responda SO o codigo ABAP. A ultima linha deve ser exatamente: "
                     "*FIM_CODIGO" % (lista, codigo), sistema, modelo, max_tok, raciocinio=raciocinio)
    novo = tirar_cercas(resp.replace("*FIM_CODIGO", "")).strip("\n")
    return novo if "*FIM_CODIGO" in resp and parece_codigo(novo) else ""      # cortado ou conversa: nao troca

def gerar_codigo(jid, g, pedido, sistema, modelo, est, conv, raciocinio="off"):
    """Gera o programa INTEIRO, valida a sintaxe, manda a IA corrigir ate passar e faz um resumo curto."""
    nome = nome_seguro(g.get("nome"))
    como = str(g.get("como") or g.get("partes") or "")
    ia = cfg("ia_config.txt")
    max_tok = num(ia, "MAX_TOKENS_CODIGO", 6000)
    raciocinio = ia.get("RACIOCINIO_ESCREVER", "off")      # o plano ja foi pensado antes; aqui e so escrever
    arq = os.path.join(PASTA_CODIGOS, nome + ".abap")
    emitir(jid, "(escrevendo %s completo)" % nome, aviso=True)
    status_job(jid, "escrevendo o programa %s inteiro" % nome)
    entrada = ("Pedido: %s\nObjeto: %s\nComo fazer: %s\n\n"
               "Escreva AGORA o codigo COMPLETO, do comeco ao fim, pronto para ativar. Organize em blocos: cada "
               "bloco comeca com uma linha de comentario exatamente assim: *>>> BLOCO: titulo curto do bloco\n"
               "Responda SO o codigo ABAP (sem JSON, sem explicacao fora do codigo). A ultima linha deve ser "
               "exatamente: *FIM_CODIGO" % (pedido, nome, como))
    resp = chamar_ia(entrada, sistema, modelo, max_tok, raciocinio=raciocinio)
    tentativas = 0
    # so continua se foi CORTADO no limite (programa gigante): completa o MESMO programa
    while (resp and "*FIM_CODIGO" not in resp and chamar_ia.ultimos_tokens >= 0.9 * max_tok
           and tentativas < int(num(ia, "CONTINUACOES_MAX", 3))):
        tentativas += 1
        emitir(jid, "(programa grande, cortado no limite: continuando)", aviso=True)
        status_job(jid, "terminando o programa %s, que ficou grande" % nome)
        resp += "\n" + chamar_ia("Continue EXATAMENTE de onde parou o codigo abaixo, sem repetir nada. "
                                 "Trecho final ja escrito:\n%s\nTermine com a linha *FIM_CODIGO" % resp[-2000:],
                                 sistema, modelo, max_tok, raciocinio=raciocinio)
    codigo = tirar_cercas(resp.replace("*FIM_CODIGO", "")).strip("\n")
    if codigo.lstrip().startswith("{"):                # veio JSON mesmo assim: aproveita o codigo de dentro
        j = extrair_json(codigo) or {}
        codigo = tirar_cercas(str(j.get("codigo") or codigo))
    if not parece_codigo(codigo):                      # so pensou ou so conversou: nao salva nada
        F["registrar"]("Codigo %s NAO salvo: a IA nao escreveu codigo (%d tokens). Veio: %s"
                       % (nome, chamar_ia.ultimos_tokens, codigo[:150].replace("\n", " ") or "(vazio)"))
        emitir(jid, "(a IA nao escreveu codigo: nada foi salvo)", aviso=True)
        return falar_texto(jid, conv.get("FRASE_CODIGO_FALHOU", "Não consegui escrever o código. Nada foi salvo."))

    # validacao: so libera com o nome normal o que passou no validador (ou avisa que nao foi validado)
    erros, voltas = None, 0
    if ia.get("VALIDAR_SINTAXE", "sim").lower() == "sim":
        versao = ia.get("ABAP_VERSAO", "v757").lower()
        status_job(jid, "validando a sintaxe do programa %s" % nome)
        erros = validar_abap(codigo, nome, versao)
        F["registrar"]("Validacao de %s: %s" % (nome, "NAO VALIDADO (rode validador\\instalar_validador.bat)" if erros is None
                                                else "%d erro(s)" % len(erros)))
        while erros and voltas < int(num(ia, "VALIDAR_TENTATIVAS", 3)):
            voltas += 1
            emitir(jid, "(validador: %d erro(s). Correcao %d)" % (len(erros), voltas), aviso=True)
            status_job(jid, "corrigindo a sintaxe do programa %s, tentativa %d" % (nome, voltas))
            novo = pedir_correcao(codigo, erros, sistema, modelo, max_tok, raciocinio)
            novos = validar_abap(novo, nome, versao) if novo else None
            F["registrar"]("Correcao %d de %s: %s" % (voltas, nome, "resposta invalida" if novos is None else "%d erro(s)" % len(novos)))
            if novos is not None and len(novos) <= len(erros):      # fica sempre com a melhor versao
                codigo, erros = novo, novos
    if erros:
        nome += "_COM_ERRO"
        arq = os.path.join(PASTA_CODIGOS, nome + ".abap")
    blocos = separar_blocos(codigo)
    with open(arq, "w", encoding="utf-8") as f:
        f.write(codigo + "\n")
    # guarda as partes para o "detalha a parte N" (memoria do robo)
    meta_salvar({"nome": nome, "origem": "gerado", "pedido": pedido, "partes": [
        {"titulo": t, "explicacao": "", "codigo": c} for t, c in blocos]})
    est["ultimo_codigo"] = nome; salvar_estado(est)
    emitir(jid, "(codigo salvo em %s - %d linhas)" % (arq, len(codigo.splitlines())), aviso=True)
    if erros:
        for n, msg in erros[:10]: emitir(jid, "  linha %d: %s" % (n, msg), aviso=True)
        F["registrar"]("%s salvo COM %d erro(s): %s" % (nome, len(erros), "; ".join("linha %d %s" % e for e in erros[:5])))
        return falar_texto(jid, conv.get("FRASE_CODIGO_COM_ERRO", "Ficaram {erros} erros. Arquivo {arquivo}.")
                           .replace("{erros}", str(len(erros))).replace("{arquivo}", nome))

    # resumo curto, so falado/escrito no chat (nao gera arquivo)
    status_job(jid, "resumindo o programa")
    resumo = chamar_ia("Resuma em no maximo 3 frases curtas, em texto corrido (sem JSON, sem lista, sem codigo), o que este "
                       "programa faz e o que conferir no sistema antes de usar:\n\n%s" % codigo[:24000],
                       sistema, modelo, num(ia, "MAX_TOKENS", 300))
    j = extrair_json(resumo) or {}
    falar_texto(jid, str(j.get("fala") or j.get("resumo") or resumo))
    falar_texto(jid, conv.get("FRASE_CODIGO_SEM_VALIDAR" if erros is None else "FRASE_CODIGO_PRONTO", "Pronto.")
                .replace("{arquivo}", nome))

def ler_codigo(jid, nome_arq, sistema, modelo, est, conv, raciocinio="off"):
    arqs = os.listdir(PASTA_LER) if os.path.isdir(PASTA_LER) else []
    achado = next((a for a in arqs if a.lower() == nome_arq.lower()), None) or \
             next((a for a in arqs if nome_arq.lower() in a.lower()), None)
    if not achado:
        return falar_texto(jid, conv.get("FRASE_ARQUIVO_NAO_ACHADO", "Nao achei o arquivo."))
    linhas = open(os.path.join(PASTA_LER, achado), encoding="utf-8", errors="replace").read().splitlines()
    ia = cfg("ia_config.txt")
    por = max(20, int(num(ia, "LINHAS_POR_PEDACO", 150)))
    pedacos = [linhas[i:i + por] for i in range(0, len(linhas), por)] or [[]]
    nome = nome_seguro(os.path.splitext(achado)[0])
    m = {"nome": nome, "origem": "lido de " + achado, "partes": []}
    emitir(jid, "(lendo %s: %d linhas em %d pedacos)" % (achado, len(linhas), len(pedacos)), aviso=True)
    for k, p in enumerate(pedacos):
        status_job(jid, "lendo o pedaço %d de %d do arquivo %s" % (k + 1, len(pedacos), achado))
        a = k * por + 1
        resumo = chamar_ia("Trecho %d de %d do arquivo %s (linhas %d a %d):\n%s\n\nExplique em 2 a 4 frases, "
                           "para ouvir em voz alta, o que este trecho faz (contexto e objetivo, nao linha a linha). "
                           "Responda so o texto, sem JSON." % (k + 1, len(pedacos), achado, a, a + len(p) - 1, "\n".join(p)),
                           sistema, modelo, num(ia, "MAX_TOKENS", 300))
        resumo = (extrair_json(resumo) or {}).get("fala", resumo) if resumo.strip().startswith("{") else resumo
        m["partes"].append({"titulo": "linhas %d a %d" % (a, a + len(p) - 1), "explicacao": resumo.strip(),
                            "codigo": "\n".join(p)})
    meta_salvar(m)
    juntos = "\n".join("Parte %d (%s): %s" % (i + 1, p["titulo"], p["explicacao"]) for i, p in enumerate(m["partes"]))
    geral = chamar_ia("Resumos das partes do arquivo %s:\n%s\n\nFaca um RESUMO GERAL falado (ate 6 frases) do que "
                      "o programa faz, no seu jeito. Diga em quantas partes ele foi dividido e que posso pedir "
                      "'detalha a parte N'. Responda so o texto, sem JSON." % (achado, juntos),
                      sistema, modelo, num(ia, "MAX_TOKENS", 300))
    geral = (extrair_json(geral) or {}).get("fala", geral) if geral.strip().startswith("{") else geral
    with open(os.path.join(PASTA_CODIGOS, nome + "_explicacao.txt"), "w", encoding="utf-8") as f:
        f.write("%s (%s)\n\nRESUMO GERAL\n%s\n\n%s\n" % (nome, achado, geral.strip(), juntos))
    est["ultimo_codigo"] = nome; salvar_estado(est)
    falar_texto(jid, geral)


# ------------------------------------------------------------------ status para a placa ----
def status():
    est = ler_estado()
    m = modelo_ativo()
    linhas = ["Cerebro (LM Studio): " + ("LIGADO" if m else "DESLIGADO ou sem modelo carregado")]
    if m: linhas.append("Modelo carregado:    " + m)
    linhas.append("Personalidade:       " + est["base"] + (" (programacao: desligada)" if est["base"] == "visita"
                                                          else " (programacao: automatica pelo assunto)"))
    linhas.append("Ultimo assunto:      " + ("programacao" if est["ativo"] == "abap" else "conversa"))
    linhas.append("Memoria:             " + ("lembrando da conversa" if any(est["memorias"].values()) else "conversa nova"))
    if F.get("casa"): linhas.append("Casa:                " + F["casa"].estado())
    if est.get("ultimo_codigo"): linhas.append("Ultimo codigo:       " + est["ultimo_codigo"])
    return "\n".join(linhas)

chamar_ia.ultimos_tokens = 0
