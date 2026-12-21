# Cerebro do robo (roda no PC, dentro da ponte): conversa com a IA (LM Studio), busca na internet,
# modo programador ABAP (codigo em partes, salvo em arquivo) e leitura de codigos grandes em pedacos.
# A placa so manda a pergunta (/conversar) e vai buscando o que falar (/proxima).
# Tudo que e ajustavel fica nos .txt desta pasta (ajustes_conversa.txt, ia_config.txt, personalidade_*.txt...).

import os, re, json, time, uuid, random, threading, unicodedata, urllib.request, urllib.error

PASTA = os.path.dirname(os.path.abspath(__file__))
PASTA_CODIGOS = os.path.join(PASTA, "codigos")
PASTA_LER = os.path.join(PASTA_CODIGOS, "para_ler")
ARQ_ESTADO = os.path.join(PASTA, "estado_conversa.json")
LM = "http://localhost:1234"
F = {}          # funcoes da ponte (ler_arquivo_config, buscar, resumo_curto, ler_linhas, registrar)
JOBS = {}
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
    e.setdefault("base", e.get("modo") if e.get("modo") in ("bravo", "educado") else "bravo")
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

def emitir(jid, texto, lados=None, cima=None, aviso=False):
    item = {"tipo": "aviso" if aviso else "fala", "texto": texto}
    if lados is not None: item["lados"] = int(lados)
    if cima is not None: item["cima"] = int(cima)
    with TRAVA:
        if jid in JOBS: JOBS[jid]["fila"].append(item)

def falar_texto(jid, texto, lados=None, cima=None):
    """Quebra em frases: o robo comeca a falar logo e nao manda textos gigantes."""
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

def chamar_ia(entrada, sistema, modelo, max_tokens, estado=None, chave="conversa", raciocinio="off"):
    """estado != None: usa e atualiza a memoria da conversa. Devolve o texto da IA (ou levanta erro)."""
    ia = cfg("ia_config.txt")
    req = {"model": modelo, "input": entrada, "reasoning": raciocinio or "off",
           "temperature": num(ia, "TEMPERATURA", 0.9), "top_p": num(ia, "TOP_P", 0.95),
           "repeat_penalty": num(ia, "REPETICAO", 1.1), "max_output_tokens": int(max_tokens),
           "store": estado is not None}
    continuar = bool(estado and estado["memorias"].get(chave) and estado.get("modelo") == modelo)
    if continuar: req["previous_response_id"] = estado["memorias"][chave]
    else: req["system_prompt"] = sistema
    tempo = num(ia, "TEMPO_LIMITE_IA_SEG", 300)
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


def pede_resposta_longa(texto, conv):
    t = re.sub(r"\s+", " ", normalizar(texto))
    return any(" %s " % p in t for p in lista(conv, "PALAVRAS_RESPOSTA_LONGA"))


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
        est["memorias"] = {"conversa": "", "abap": ""}; est["ativo"] = "conversa"; salvar_estado(est)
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
    if cmd in ("bravo", "educado"):
        est["base"], est["memorias"] = cmd, {"conversa": "", "abap": ""}; salvar_estado(est)
        return falar_texto(jid, conv.get("FRASE_MODO_" + cmd.upper(), "Modo " + cmd), L["lc"], L["cc"])

    busca = cfg("ajustes_busca.txt")
    modelo = modelo_ativo()
    if not modelo:                                   # cerebro desligado: so a internet
        emitir(jid, "(cerebro desligado: respondendo pela busca na internet)", aviso=True)
        falar_texto(jid, busca.get("FRASE_SEM_CEREBRO", ""))
        motor, res = F["buscar"](texto)
        return falar_texto(jid, F["resumo_curto"](res) if res else busca.get("FRASE_BUSCA_FALHOU", ""))

    if est.get("modelo") != modelo:
        est["memorias"] = {"conversa": "", "abap": ""}
        emitir(jid, "(modelo ativo: %s)" % modelo, aviso=True)

    # personalidade: SEMPRE a base (bravo, ou educado se pedido); assunto de codigo soma as regras tecnicas
    abap = eh_programacao(texto, est, conv)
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
    if not abap and pede_resposta_longa(texto, conv):     # "conta uma historia", "explica"...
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

    # ---- a IA pediu busca ----
    if j.get("buscar"):
        termos = str(j["buscar"])
        emitir(jid, "(a IA pediu busca: %s)" % termos, aviso=True)
        falar_texto(jid, busca.get("FRASE_VOU_BUSCAR", ""))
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
        if not j.get("fala"): j["fala"] = busca.get("FRASE_BUSCA_FALHOU", "")

    lados, cima = pos_cabeca(j, L)
    if j.get("fala"):
        falar_texto(jid, str(j["fala"]), lados, cima)
    executar_movimentos(jid, j.get("movimentos"), L)

    # ---- modo programador ----
    if modo == "abap" and isinstance(j.get("gerar"), dict):
        if str(j.get("fala", "")).strip().endswith("?"):
            # fez pergunta de escopo: NAO gera ainda; guarda o plano e espera a resposta do Etiene
            est["plano_pendente"] = {"pedido": texto, "gerar": j["gerar"]}; salvar_estado(est)
            emitir(jid, "(plano guardado: esperando sua resposta para gerar)", aviso=True)
        else:
            pedido = (est.get("plano_pendente") or {}).get("pedido", "")
            est.pop("plano_pendente", None); salvar_estado(est)
            gerar_codigo(jid, j["gerar"], (pedido + " / " + texto) if pedido else texto,
                         sistema_codigo, modelo, est, conv, raciocinio)
    elif modo == "abap" and j.get("ler"):
        ler_codigo(jid, str(j["ler"]), sistema_codigo, modelo, est, conv, raciocinio)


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

def gerar_codigo(jid, g, pedido, sistema, modelo, est, conv, raciocinio="off"):
    """Gera o programa INTEIRO de uma vez (coerente) e depois prepara a explicacao por blocos."""
    nome = nome_seguro(g.get("nome"))
    como = str(g.get("como") or g.get("partes") or "")
    ia = cfg("ia_config.txt")
    max_tok = num(ia, "MAX_TOKENS_CODIGO", 6000)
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
    while ("*FIM_CODIGO" not in resp and chamar_ia.ultimos_tokens >= 0.9 * max_tok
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
    blocos = separar_blocos(codigo)
    with open(arq, "w", encoding="utf-8") as f:
        f.write(codigo + "\n")

    # explicacao: resumo geral + 1 a 3 frases por bloco (rapido, sem raciocinio)
    status_job(jid, "preparando a explicação do programa")
    lista = "\n\n".join("BLOCO %d - %s:\n%s" % (k + 1, t, c[:3000]) for k, (t, c) in enumerate(blocos))
    exp = chamar_ia("Programa %s, dividido em %d blocos:\n\n%s\n\nResponda SOMENTE com JSON: "
                    "{\"resumo\":\"resumo geral falado, ate 5 frases, do que o programa faz\",\"blocos\":"
                    "[\"1 a 3 frases explicando o bloco 1\", \"...bloco 2\"]} (um item por bloco, na ordem, "
                    "contexto e objetivo, nada de ler codigo)." % (nome, len(blocos), lista[:24000]),
                    sistema, modelo, num(ia, "MAX_TOKENS_LONGA", 1000))
    je = extrair_json(exp) or {}
    expl = [str(x) for x in (je.get("blocos") or [])]
    m = {"nome": nome, "origem": "gerado", "pedido": pedido, "partes": [
        {"titulo": t, "explicacao": expl[k] if k < len(expl) else "", "codigo": c} for k, (t, c) in enumerate(blocos)]}
    meta_salvar(m)
    with open(os.path.join(PASTA_CODIGOS, nome + "_explicacao.txt"), "w", encoding="utf-8") as f:
        f.write("%s\nPedido: %s\n\nRESUMO GERAL\n%s\n\n" % (nome, pedido, je.get("resumo", "")))
        for k, p in enumerate(m["partes"]):
            f.write("Parte %d - %s\n%s\n\n" % (k + 1, p["titulo"], p["explicacao"]))
    est["ultimo_codigo"] = nome; salvar_estado(est)
    emitir(jid, "(codigo salvo em %s - %d linhas, %d partes)" % (arq, len(codigo.splitlines()), len(blocos)), aviso=True)
    falar_texto(jid, str(je.get("resumo") or ""))
    falar_texto(jid, "Dividi em %d partes: %s." % (len(blocos), "; ".join(
        "%d, %s" % (k + 1, t) for k, (t, _) in enumerate(blocos))))
    falar_texto(jid, conv.get("FRASE_CODIGO_PRONTO", "Pronto.").replace("{arquivo}", nome))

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
    linhas.append("Personalidade:       " + est["base"] + " (programacao: automatica pelo assunto)")
    linhas.append("Ultimo assunto:      " + ("programacao" if est["ativo"] == "abap" else "conversa"))
    linhas.append("Memoria:             " + ("lembrando da conversa" if any(est["memorias"].values()) else "conversa nova"))
    if est.get("ultimo_codigo"): linhas.append("Ultimo codigo:       " + est["ultimo_codigo"])
    return "\n".join(linhas)

chamar_ia.ultimos_tokens = 0
