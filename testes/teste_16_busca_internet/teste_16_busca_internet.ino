// Teste 16 - BUSCA NA INTERNET (igual ao teste 15 + busca):
//   - se o cerebro (LM Studio) estiver desligado: o robo avisa e le o que achou na internet
//   - se a IA nao souber (noticia, preco, clima...): o robo avisa, busca e a IA responde com os resultados
//   Quem busca e a ponte do PC: SearXNG (principal) e DuckDuckGo (reserva).
//   Ajustes e frases: D:\Ollama_Models\robo\ajustes_busca.txt | chaves de API: chaves_secretas.txt
//
// (Do teste 15) Os AJUSTES ficam no PC (sem upload para mudar):
//   D:\Ollama_Models\robo\ajustes_som_e_cabeca.txt -> volume, canais, posicoes e velocidade da cabeca
//   D:\Ollama_Models\robo\voz_config.txt  -> voz do eSpeak
//   D:\Ollama_Models\robo\ia_config.txt   -> jeito da IA responder
// Antes de cada pergunta o robo CONFERE se todos os parametros estao preenchidos.
// Se faltar algum, ele NAO executa e mostra no Monitor Serial qual falta e em qual arquivo.
//
// Conversa 100% local: Qwen (LM Studio) + voz eSpeak NG no PC
// - IA sem "thinking" (reasoning: off) -> responde mais rapido
// - Memoria da conversa (o robo lembra o que voces falaram)
// - Voz eSpeak NG pela "ponte de voz" do PC (sem Google, sem internet)
//
// No PC, antes de ligar o robo:
//   1) LM Studio aberto, servidor "Running", modelo carregado
//   2) Ponte de voz ligada: D:\Ollama_Models\robo\ativar_inicio_automatico.bat (liga sozinha com o Windows)
//      (ou, uma vez so, "ativar_inicio_automatico.bat" para ligar sozinha com o Windows)
// Bibliotecas: as mesmas do teste 13. Placa: OPI PSRAM, 16MB, "Huge APP".
// Monitor Serial: 115200 + "New Line".
// Comandos no Monitor Serial:  novo = esquece a conversa | status = confere o PC | wifi = trocar de Wi-Fi
//                              bravo / educado = troca a personalidade
//                              config = recarrega os ajustes do PC agora

#include <WiFi.h>
#include <WiFiManager.h>
#include <WiFiUdp.h>
#include <Wire.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <Preferences.h>     // guarda a memoria da conversa mesmo desligando
#include <Adafruit_PWMServoDriver.h>
#include "Audio.h"

// ---- PC (cerebro + voz) ----
// O robo ACHA o PC sozinho na rede: grita "ROBO_PROCURA" e a ponte do PC responde.
// Assim nao tem IP fixo: se o roteador trocar o numero do PC, nada para.
String IP_DO_PC = "";                  // descoberto sozinho e guardado na memoria
const char* MODELO   = "qwen3.6-35b";      // so e usado se nenhum modelo estiver carregado

// ---- Personalidades ----
// Comandos no Monitor Serial:  bravo = modo capricorniano | educado = modo familia
// ---- Ajustes que vem do PC (ajustes_som_e_cabeca.txt). Nada fixo aqui! ----
int  cfgVolume, cfgEfeitoRobo, cfgFreqEfeito;
int  CANAL_LADOS = -1, CANAL_CIMA = -1;
int  ladosCentro, cimaCentro, ladosMin, ladosMax, cimaMin, cimaMax;
int  pensandoLados, pensandoCima, passoMotor, tempoPassoMs;
unsigned long ESPERA_FRASE_MS;
bool ajustesOK = false;   // so vira true quando TODOS os parametros vieram certinhos

String formatoResposta() {
  return String(" Voce pode mexer a cabeca: 'lados' de ") + ladosMin + " (esquerda) a " + ladosMax +
         " (direita), " + ladosCentro + " e o centro; 'cima' de " + cimaMin + " (cima) a " + cimaMax +
         " (baixo), " + cimaCentro + " e o centro. "
         "Responda SOMENTE com um JSON neste formato, sem mais nada: "
         "{\"fala\":\"texto\",\"lados\":" + ladosCentro + ",\"cima\":" + cimaCentro + "}. "
         "BUSCA NA INTERNET: se a pergunta precisar de informacao atual ou que voce nao sabe com certeza "
         "(noticias, precos, cotacoes, clima, resultados de jogos, fatos recentes), NAO invente: responda SOMENTE "
         "{\"buscar\":\"palavras curtas para pesquisar\"} e voce recebera os resultados da internet. "
         "Para conversa normal, piadas e coisas que voce sabe, responda direto, sem buscar.";
}

// A personalidade e as frases ficam em ARQUIVOS no PC (pasta D:\Ollama_Models\robo):
//   personalidade_bravo.txt, personalidade_educado.txt, frases_espera_bravo.txt, frases_espera_educado.txt
// Para mudar: edite o .txt e salve (vale na proxima conversa nova: digite "novo"). Sem upload!
// Abaixo, so uma reserva minima, caso a ponte do PC esteja desligada.
const char* RESERVA_PERSONALIDADE = "Voce e o robo do Etiene e fala portugues do Brasil, com respostas curtas.";

bool modoBravo = true;   // guardado na memoria da placa

// Busca um texto na ponte do PC (personalidade ou frases)
String textoDoPC(const char* caminho) {
  HTTPClient http; http.setTimeout(4000);
  http.begin(String("http://") + IP_DO_PC + ":5005" + caminho + "?modo=" + (modoBravo ? "bravo" : "educado"));
  int c = http.GET();
  String t = (c == 200) ? http.getString() : "";
  http.end();
  return t;
}

String personalidadeAtual() {
  String p = textoDoPC("/personalidade");
  if (p.length() == 0) { Serial.println("(personalidade do PC indisponivel: usando a reserva)"); p = RESERVA_PERSONALIDADE; }
  return p + formatoResposta();
}

// ---- Som ----
const int PINO_BCLK = 5, PINO_LRC = 6, PINO_DIN = 7;

void audio_process_i2s(int32_t* buf, int16_t palavras, bool* continuar) {
  *continuar = true;
  if (cfgEfeitoRobo != 1) return;
  static float fase = 0;
  const float passo = 2.0f * PI * cfgFreqEfeito / 48000.0f;
  for (int i = 0; i + 1 < palavras; i += 2) {
    float m = sinf(fase);
    buf[i] = (int32_t)(buf[i] * m);
    buf[i + 1] = (int32_t)(buf[i + 1] * m);
    fase += passo; if (fase > 2.0f * PI) fase -= 2.0f * PI;
  }
}

Adafruit_PWMServoDriver pca(0x40);
Audio audio;
int posLados = 90, posCima = 90;
String ultimaResposta = "";             // memoria da conversa (id do LM Studio)
Preferences memoria;                    // memoria "permanente" da placa (nao apaga no RST)

void salvarMemoria(const String& modelo, const String& resposta) {
  memoria.putString("modelo", modelo);
  memoria.putString("resposta", resposta);
}

// Procura o PC na rede (a ponte responde na porta 5006). Devolve true se achou.
bool procurarPC() {
  WiFiUDP udp;
  udp.begin(5007);
  for (int tentativa = 0; tentativa < 4; tentativa++) {
    udp.beginPacket(WiFi.broadcastIP(), 5006);
    udp.print("ROBO_PROCURA");
    udp.endPacket();
    unsigned long t0 = millis();
    while (millis() - t0 < 700) {
      if (udp.parsePacket()) {
        char buf[16] = {0};
        udp.read(buf, sizeof(buf) - 1);
        if (String(buf).startsWith("ROBO_PC")) {
          String ip = udp.remoteIP().toString();
          udp.stop();
          if (ip != IP_DO_PC) { IP_DO_PC = ip; memoria.putString("ip_pc", ip); }
          Serial.print("PC encontrado na rede: "); Serial.println(IP_DO_PC);
          return true;
        }
      }
      delay(10);
    }
  }
  udp.stop();
  Serial.println("Nao achei o PC na rede (a ponte do robo esta ligada no PC?)");
  return false;
}

void escreverMotor(int canal, int graus) {
  if (canal < 0 || canal > 15) return;              // sem ajustes validos: nao mexe
  pca.writeMicroseconds(canal, map(graus, 0, 180, 500, 2400));
}

void moverSuave(int canal, int &atual, int destino) {
  if (!ajustesOK) return;
  while (atual != destino) {
    atual += (destino > atual) ? min(passoMotor, destino - atual) : -min(passoMotor, atual - destino);
    escreverMotor(canal, atual);
    delay(tempoPassoMs);
  }
}

// ---- Confere e carrega os ajustes do PC ----
// 1) a ponte confere os 3 arquivos (voz, robo, ia) e diz o que falta
// 2) a placa carrega o ajustes_som_e_cabeca.txt e confere de novo se recebeu tudo
bool lerNumero(const String& texto, const char* chave, int& destino, String& faltando) {
  String t = String("\n") + texto + "\n";
  int i = t.indexOf(String("\n") + chave + "=");
  if (i < 0) { faltando += String("   ajustes_som_e_cabeca.txt: falta preencher ") + chave + "\n"; return false; }
  int ini = i + strlen(chave) + 2, fim = t.indexOf('\n', ini);
  String v = t.substring(ini, fim); v.trim();
  if (v.length() == 0) { faltando += String("   ajustes_som_e_cabeca.txt: falta preencher ") + chave + "\n"; return false; }
  destino = v.toInt();
  return true;
}

bool carregarAjustes() {
  ajustesOK = false;
  HTTPClient http; http.setTimeout(4000);
  http.begin(String("http://") + IP_DO_PC + ":5005/verificar");
  int c = http.GET();
  String v = (c == 200) ? http.getString() : "";
  http.end();
  if (c != 200) {
    Serial.println("!! Nao consegui conferir os ajustes: a ponte do PC esta ligada e atualizada?");
    Serial.println("   No PC: D:\\Ollama_Models\\robo\\reiniciar_voz.bat");
    return false;
  }
  v.trim();
  if (v != "OK") {
    Serial.println("!! AJUSTES INCOMPLETOS - preencha no PC (pasta D:\\Ollama_Models\\robo) e salve:");
    int a = 0;
    while (a < (int)v.length()) {
      int n = v.indexOf('\n', a); if (n < 0) n = v.length();
      Serial.print("   - "); Serial.println(v.substring(a, n));
      a = n + 1;
    }
    Serial.println("   Depois e so perguntar de novo (ou digitar: config). Nao precisa de upload.");
    return false;
  }

  String t = textoDoPC("/ajustes_som_e_cabeca");
  String faltando = "";
  int espera = 0;
  lerNumero(t, "VOLUME", cfgVolume, faltando);
  lerNumero(t, "EFEITO_ROBO", cfgEfeitoRobo, faltando);
  lerNumero(t, "FREQ_EFEITO", cfgFreqEfeito, faltando);
  lerNumero(t, "CANAL_LADOS", CANAL_LADOS, faltando);
  lerNumero(t, "CANAL_CIMA", CANAL_CIMA, faltando);
  lerNumero(t, "LADOS_CENTRO", ladosCentro, faltando);
  lerNumero(t, "CIMA_CENTRO", cimaCentro, faltando);
  lerNumero(t, "LADOS_MIN", ladosMin, faltando);
  lerNumero(t, "LADOS_MAX", ladosMax, faltando);
  lerNumero(t, "CIMA_MIN", cimaMin, faltando);
  lerNumero(t, "CIMA_MAX", cimaMax, faltando);
  lerNumero(t, "PENSANDO_LADOS", pensandoLados, faltando);
  lerNumero(t, "PENSANDO_CIMA", pensandoCima, faltando);
  lerNumero(t, "PASSO_MOTOR", passoMotor, faltando);
  lerNumero(t, "TEMPO_PASSO_MS", tempoPassoMs, faltando);
  lerNumero(t, "ESPERA_FRASE_SEG", espera, faltando);
  if (faltando.length()) {
    Serial.println("!! AJUSTES INCOMPLETOS - preencha no PC e salve:");
    Serial.print(faltando);
    return false;
  }
  ESPERA_FRASE_MS = (unsigned long)espera * 1000UL;
  audio.setVolume(cfgVolume);
  ajustesOK = true;
  return true;
}

void mostrarAjustes() {
  Serial.printf("(ajustes do PC: volume %d | lados %d-%d centro %d | cima %d-%d centro %d | canais %d/%d)\n",
                cfgVolume, ladosMin, ladosMax, ladosCentro, cimaMin, cimaMax, cimaCentro, CANAL_LADOS, CANAL_CIMA);
}

// ---- Busca na internet (quem busca e a ponte do PC) ----
String fraseVouBuscar, fraseSemCerebro, fraseBuscaFalhou;   // vem do ajustes_busca.txt

String lerTexto(const String& texto, const char* chave) {
  String t = String("\n") + texto + "\n";
  int i = t.indexOf(String("\n") + chave + "=");
  if (i < 0) return "";
  int ini = i + strlen(chave) + 2, fim = t.indexOf('\n', ini);
  String v = t.substring(ini, fim); v.trim();
  return v;
}

void carregarFrasesBusca() {
  String t = textoDoPC("/ajustes_busca");
  fraseVouBuscar   = lerTexto(t, "FRASE_VOU_BUSCAR");
  fraseSemCerebro  = lerTexto(t, "FRASE_SEM_CEREBRO");
  fraseBuscaFalhou = lerTexto(t, "FRASE_BUSCA_FALHOU");
}

// modo "curto" = 1 resumo para o robo ler | "completo" = resultados para a IA
String buscarNaInternet(const String& termos, const char* modo) {
  Serial.print("(buscando na internet: "); Serial.print(termos); Serial.println(")");
  HTTPClient http; http.setTimeout(30000);
  http.begin(String("http://") + IP_DO_PC + ":5005/buscar?modo=" + modo + "&q=" + paraURL(termos));
  int c = http.GET();
  String t = (c == 200) ? http.getString() : "";
  http.end();
  if (t.length() == 0) Serial.println("(a busca nao trouxe nada)");
  return t;
}

void esperarSomAcabar(unsigned long limiteMs) {
  unsigned long t0 = millis();
  while (millis() - t0 < 300) { audio.loop(); delay(1); }
  while (audio.isRunning() && millis() - t0 < limiteMs) { audio.loop(); delay(1); }
}

// Transforma o texto em formato de endereco (espaco -> %20, acentos -> %C3%A1 ...)
String paraURL(const String& t) {
  String r; char h[4];
  for (unsigned int i = 0; i < t.length(); i++) {
    uint8_t c = t[i];
    if (isalnum(c) || c == '-' || c == '_' || c == '.' || c == '~') r += (char)c;
    else { snprintf(h, sizeof(h), "%%%02X", c); r += h; }
  }
  return r;
}

void falar(const String& frase) {
  Serial.print("Robo: "); Serial.println(frase);
  String url = String("http://") + IP_DO_PC + ":5005/falar?texto=" + paraURL(frase);
  if (!audio.connecttohost(url.c_str())) Serial.println("(nao consegui falar: a ponte de voz esta ligada no PC?)");
  esperarSomAcabar(120000);
}

// Pergunta ao LM Studio qual modelo esta CARREGADO agora (27B ou 35B, o que estiver ativo)
String modeloAtivo() {
  HTTPClient http; http.setTimeout(5000);
  http.begin(String("http://") + IP_DO_PC + ":1234/api/v1/models");
  int c = http.GET();
  String resp = (c == 200) ? http.getString() : ""; http.end();
  if (resp.length() == 0) return "";
  JsonDocument filtro; filtro["models"][0]["type"] = true; filtro["models"][0]["key"] = true;
  filtro["models"][0]["loaded_instances"][0]["id"] = true;
  JsonDocument r;
  if (deserializeJson(r, resp, DeserializationOption::Filter(filtro))) return "";
  for (JsonObject m : r["models"].as<JsonArray>()) {
    if (String((const char*)(m["type"] | "")) != "llm") continue;
    JsonArray inst = m["loaded_instances"].as<JsonArray>();
    if (inst.size() > 0) { const char* id = inst[0]["id"] | ""; return String(strlen(id) ? id : (const char*)(m["key"] | "")); }
  }
  return "";
}

// Ajustes da IA: vem do arquivo ia_config.txt no PC (a ponte ja conferiu que estao todos la)
float iaTemperatura, iaTopP, iaRepeticao;
int   iaMaxTokens;

void carregarConfigIA() {
  String t = textoDoPC("/ia_config");
  while (t.length()) {
    int n = t.indexOf('\n');
    String l = (n < 0) ? t : t.substring(0, n);
    t = (n < 0) ? "" : t.substring(n + 1);
    int i = l.indexOf('=');
    if (i < 0) continue;
    String k = l.substring(0, i); float v = l.substring(i + 1).toFloat();
    if (k == "TEMPERATURA") iaTemperatura = v;
    else if (k == "TOP_P") iaTopP = v;
    else if (k == "REPETICAO") iaRepeticao = v;
    else if (k == "MAX_TOKENS") iaMaxTokens = (int)v;
  }
}

String modeloEmUso = "";   // carregado da memoria no setup

// Uma chamada ao LM Studio. Devolve o codigo HTTP e a resposta.
int chamarIA(const String& pergunta, bool comMemoria, bool semThinking, String& resp) {
  JsonDocument req;
  req["model"] = modeloEmUso;
  bool continuar = comMemoria && ultimaResposta.length();
  // A personalidade vai so na 1a mensagem: ela ja fica guardada na memoria da conversa.
  // (Mandar de novo da o erro "System message must be at the beginning" no Qwen.)
  if (!continuar) req["system_prompt"] = personalidadeAtual();
  req["input"] = pergunta;
  if (semThinking) req["reasoning"] = "off";        // SEM thinking: resposta direta
  req["temperature"] = iaTemperatura;
  req["top_p"] = iaTopP;
  req["repeat_penalty"] = iaRepeticao;
  req["max_output_tokens"] = iaMaxTokens;
  req["store"] = true;
  if (continuar) req["previous_response_id"] = ultimaResposta;
  String corpo; serializeJson(req, corpo);
  HTTPClient http;
  http.setTimeout(65000);
  http.begin(String("http://") + IP_DO_PC + ":1234/api/v1/chat");
  http.addHeader("Content-Type", "application/json");
  int codigo = http.POST(corpo);
  resp = (codigo > 0) ? http.getString() : http.errorToString(codigo);
  http.end();
  return codigo;
}

void mostrarErro(int codigo, const String& resp) {
  Serial.printf("Erro do LM Studio: %d\n", codigo);
  for (unsigned int i = 0; i < resp.length() && i < 600; i += 100) Serial.println(resp.substring(i, i + 100));
}

// ---- Frases enquanto a IA pensa (mude como quiser) ----
String frases[10];          // carregadas do PC a cada pergunta (frases_espera_*.txt)
int qtdFrases = 0;

void carregarFrases() {
  String t = textoDoPC("/frases");
  qtdFrases = 0;
  while (t.length() && qtdFrases < 10) {
    int n = t.indexOf('\n');
    String linha = (n < 0) ? t : t.substring(0, n);
    linha.trim();
    if (linha.length()) frases[qtdFrases++] = linha;
    t = (n < 0) ? "" : t.substring(n + 1);
  }
  if (qtdFrases == 0) { frases[0] = "So um instante."; qtdFrases = 1; }   // reserva
}

// A IA roda numa "tarefa" separada (o outro nucleo da ESP32),
// para o robo poder falar e se mexer enquanto espera a resposta.
volatile bool iaTerminou = false;
String perguntaAtual, respostaAtual;
int codigoAtual = 0;

void tarefaIA(void*) {
  String resp;
  int codigo = chamarIA(perguntaAtual, true, true, resp);
  // se deu erro, tenta de novo sem a memoria (conversa longa demais ou memoria perdida)
  if (codigo != 200 && ultimaResposta.length()) {
    mostrarErro(codigo, resp);
    Serial.println("(tentando de novo sem a memoria da conversa...)");
    ultimaResposta = "";
    codigo = chamarIA(perguntaAtual, false, true, resp);
  }
  // se o modelo nao aceita desligar o thinking, tenta sem esse pedido
  if (codigo != 200 && resp.indexOf("reasoning") >= 0) {
    mostrarErro(codigo, resp);
    Serial.println("(este modelo nao aceita desligar o thinking: tentando sem isso...)");
    codigo = chamarIA(perguntaAtual, false, false, resp);
  }
  respostaAtual = resp; codigoAtual = codigo;
  iaTerminou = true;
  vTaskDelete(NULL);
}

void falarSemEsperar(const String& frase) {
  Serial.print("Robo (esperando): "); Serial.println(frase);
  String url = String("http://") + IP_DO_PC + ":5005/falar?texto=" + paraURL(frase);
  audio.connecttohost(url.c_str());
}

// Manda uma entrada para a IA em segundo plano e, enquanto espera, fica "pensando"
// e fala uma frase de espera a cada X segundos. Devolve o codigo HTTP.
int esperarIA(const String& entrada) {
  perguntaAtual = entrada;
  iaTerminou = false;
  xTaskCreatePinnedToCore(tarefaIA, "ia", 16384, NULL, 1, NULL, 0);
  moverSuave(CANAL_CIMA, posCima, pensandoCima);
  moverSuave(CANAL_LADOS, posLados, pensandoLados);
  unsigned long proxima = millis() + ESPERA_FRASE_MS;
  static int n = 0;
  while (!iaTerminou) {
    audio.loop();
    if (audio.isRunning()) proxima = millis() + ESPERA_FRASE_MS;      // conta depois que parou de falar
    else if (millis() >= proxima) {
      falarSemEsperar(frases[n % qtdFrases]); n++;
      proxima = millis() + ESPERA_FRASE_MS;
    }
    delay(1);
  }
  if (audio.isRunning()) esperarSomAcabar(30000);   // deixa terminar a frase de espera
  return codigoAtual;
}

// Le a resposta do LM Studio: a fala + cabeca, OU um pedido de busca ("buscar")
bool lerResposta(const String& resp, unsigned long t0, String& fala, int& lados, int& cima, String& buscar) {
  buscar = "";
  JsonDocument r;
  if (deserializeJson(r, resp)) { Serial.println("Resposta estranha:"); Serial.println(resp.substring(0, 300)); return false; }
  ultimaResposta = r["response_id"] | "";
  salvarMemoria(modeloEmUso, ultimaResposta);
  Serial.printf("(a IA respondeu em %.1f s | tokens de thinking: %d)\n",
                (millis() - t0) / 1000.0, (int)(r["stats"]["reasoning_output_tokens"] | 0));
  String conteudo = "";
  for (JsonObject item : r["output"].as<JsonArray>())
    if (String((const char*)(item["type"] | "")) == "message") conteudo += (const char*)(item["content"] | "");

  fala = conteudo; lados = ladosCentro; cima = cimaCentro;   // se nao vier JSON, fala o texto todo
  int a = conteudo.indexOf('{'), b = conteudo.lastIndexOf('}');
  if (a >= 0 && b > a) {
    JsonDocument j;
    if (!deserializeJson(j, conteudo.substring(a, b + 1))) {
      buscar = (const char*)(j["buscar"] | "");
      if (buscar.length()) fala = (const char*)(j["fala"] | "");
      else fala = j["fala"] | conteudo.c_str();
      lados = constrain((int)(j["lados"] | ladosCentro), ladosMin, ladosMax);
      cima  = constrain((int)(j["cima"]  | cimaCentro), cimaMin, cimaMax);
    }
  }
  fala.trim(); buscar.trim();
  return fala.length() > 0 || buscar.length() > 0;
}

// Cerebro desligado: avisa e le o 1o resultado da internet
bool responderSoComBusca(const String& pergunta, String& fala, int& lados, int& cima) {
  lados = ladosCentro; cima = cimaCentro;
  if (fraseSemCerebro.length() == 0) return false;
  falar(fraseSemCerebro);
  String res = buscarNaInternet(pergunta, "curto");
  fala = res.length() ? res : fraseBuscaFalhou;
  return true;
}

bool perguntarIA(const String& pergunta, String& fala, int& lados, int& cima) {
  // 0) confere se o PC continua no mesmo endereco; se nao, procura de novo
  if (IP_DO_PC.length() == 0 || !servicoLigado(String("http://") + IP_DO_PC + ":5005/status")) procurarPC();

  // 0b) ANTES de executar: confere se todos os parametros estao preenchidos
  if (!carregarAjustes()) return false;

  carregarFrases();
  carregarConfigIA();
  carregarFrasesBusca();

  // 1) descobre o modelo carregado agora
  String m = modeloAtivo();
  if (m.length() == 0) {
    // cerebro desligado (LM Studio fechado ou sem modelo): vai direto para a internet
    Serial.println("(cerebro desligado: respondendo pela busca na internet)");
    return responderSoComBusca(pergunta, fala, lados, cima);
  }
  if (m != modeloEmUso) { modeloEmUso = m; ultimaResposta = ""; Serial.print("Modelo ativo: "); Serial.println(modeloEmUso); }

  Serial.println("(aguardando a IA...)");
  unsigned long t0 = millis();

  // 2) pergunta para a IA (ela fica sabendo a data e a hora)
  int codigo = esperarIA(textoDoPC("/agora") + " " + pergunta);
  if (codigo != 200) {
    mostrarErro(codigo, respostaAtual);
    return responderSoComBusca(pergunta, fala, lados, cima);   // cerebro nao respondeu
  }
  String buscar;
  if (!lerResposta(respostaAtual, t0, fala, lados, cima, buscar)) return false;
  if (buscar.length() == 0) return true;                       // a IA sabia: resposta normal

  // 3) a IA pediu busca: avisa, busca e devolve os resultados para ela responder
  Serial.print("(a IA pediu busca na internet: "); Serial.print(buscar); Serial.println(")");
  falar(fraseVouBuscar);
  String res = buscarNaInternet(buscar, "completo");
  String entrada = String("Pergunta: ") + pergunta + "\n";
  if (res.length())
    entrada += res + "\nUse esses resultados para responder a pergunta, do seu jeito, curto, no formato JSON "
               "com fala, lados e cima. Nao peca outra busca.";
  else
    entrada += "A busca na internet falhou. Responda so o que voce souber, avisando que nao conseguiu "
               "confirmar na internet, no formato JSON com fala, lados e cima. Nao peca outra busca.";
  t0 = millis();
  codigo = esperarIA(entrada);
  if (codigo != 200) {
    mostrarErro(codigo, respostaAtual);
    lados = ladosCentro; cima = cimaCentro;
    fala = res.length() ? buscarNaInternet(buscar, "curto") : fraseBuscaFalhou;
    return fala.length() > 0;
  }
  String deNovo;
  if (!lerResposta(respostaAtual, t0, fala, lados, cima, deNovo)) return false;
  if (fala.length() == 0) fala = fraseBuscaFalhou;            // insistiu em buscar: desiste
  return true;
}

// Confere se o cerebro (LM Studio) e a voz (ponte) estao ligados no PC
bool servicoLigado(const String& url) {
  HTTPClient http; http.setTimeout(3000);
  http.begin(url); int c = http.GET(); http.end();
  return c == 200;
}

void conferirPC() {
  if (!servicoLigado(String("http://") + IP_DO_PC + ":5005/status")) procurarPC();
  String m = modeloAtivo();
  bool voz = servicoLigado(String("http://") + IP_DO_PC + ":5005/status");
  bool ia  = servicoLigado(String("http://") + IP_DO_PC + ":1234/v1/models");
  Serial.println("----- Conferindo o PC -----");
  Serial.println(ia  ? "Cerebro (LM Studio): LIGADO" : "Cerebro (LM Studio): DESLIGADO -> abra o LM Studio e ligue o servidor");
  if (m.length()) { Serial.print("Modelo carregado:    "); Serial.println(m); }
  else Serial.println("Modelo carregado:    NENHUM (carregue um no LM Studio)");
  Serial.println(voz ? "Voz (ponte eSpeak):  LIGADA" : "Voz (ponte eSpeak):  DESLIGADA -> no PC: D:\\Ollama_Models\\robo\\reiniciar_voz.bat");
  Serial.println("---------------------------");
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("Teste 16 - conversa local + busca na internet (ajustes no PC)");

  memoria.begin("robo", false);
  modeloEmUso    = memoria.getString("modelo", "");
  ultimaResposta = memoria.getString("resposta", "");
  modoBravo      = memoria.getBool("bravo", true);
  IP_DO_PC       = memoria.getString("ip_pc", "");
  Serial.println(modoBravo ? "(modo: BRAVO capricorniano)" : "(modo: EDUCADO)");
  Serial.println(ultimaResposta.length() ? "(lembrando da conversa anterior)" : "(conversa nova)");

  Wire.begin(8, 9);
  pca.begin(); pca.setOscillatorFrequency(27000000); pca.setPWMFreq(50);
  // os motores so se mexem depois de ler os canais e posicoes no PC

  audio.setPinout(PINO_BCLK, PINO_LRC, PINO_DIN);
  audio.setVolume(0);       // mudo ate ler o VOLUME no PC

  WiFiManager wm;
  wm.setConfigPortalTimeout(300);
  Serial.println("Conectando no Wi-Fi... (se for a 1a vez, conecte o celular na rede 'Robo-Etiene')");
  if (!wm.autoConnect("Robo-Etiene")) { Serial.println("NAO conectou. Aperte RST."); return; }
  Serial.print("Conectado! IP do robo: "); Serial.println(WiFi.localIP());
  procurarPC();

  conferirPC();
  if (carregarAjustes()) {
    mostrarAjustes();
    posLados = ladosCentro; posCima = cimaCentro;
    escreverMotor(CANAL_LADOS, ladosCentro); escreverMotor(CANAL_CIMA, cimaCentro);
    falar("Ola! Estou pronto para conversar.");
  } else {
    Serial.println("(robo parado ate os ajustes ficarem completos)");
  }
  Serial.println("\nDigite sua pergunta e aperte Enter  (novo | status | config | bravo | educado):");
}

void loop() {
  audio.loop();
  if (Serial.available()) {
    String pergunta = Serial.readStringUntil('\n');
    pergunta.trim();
    if (pergunta.length() == 0) return;
    if (pergunta == "wifi") { WiFiManager wm; wm.resetSettings(); delay(500); ESP.restart(); }
    if (pergunta == "status") { conferirPC(); return; }
    if (pergunta == "config") {
      if (carregarAjustes()) { mostrarAjustes(); Serial.println("(ajustes OK)"); }
      return;
    }
    if (!ajustesOK && !carregarAjustes()) return;    // nada executa com ajuste faltando
    if (pergunta == "bravo" || pergunta == "educado") {
      modoBravo = (pergunta == "bravo");
      memoria.putBool("bravo", modoBravo);
      ultimaResposta = ""; salvarMemoria(modeloEmUso, "");      // nova personalidade = conversa nova
      Serial.println(modoBravo ? "(modo BRAVO ligado)" : "(modo EDUCADO ligado)");
      falar(modoBravo ? "Pronto. Voltei ao normal, infelizmente pra voce." : "Modo educado ativado. Como posso ajudar?");
      return;
    }
    if (pergunta == "novo") { ultimaResposta = ""; salvarMemoria(modeloEmUso, ""); Serial.println("(conversa esquecida)"); falar("Pronto, comecando do zero."); return; }
    if (WiFi.status() != WL_CONNECTED) { Serial.println("Sem Wi-Fi! Aperte RST."); return; }
    Serial.print("\nVoce: "); Serial.println(pergunta);

    String fala; int lados, cima;
    if (perguntarIA(pergunta, fala, lados, cima)) {
      moverSuave(CANAL_LADOS, posLados, lados);
      moverSuave(CANAL_CIMA, posCima, cima);
      falar(fala);
      moverSuave(CANAL_LADOS, posLados, ladosCentro);
      moverSuave(CANAL_CIMA, posCima, cimaCentro);
    } else if (ajustesOK) {
      falar("Ops, nao consegui falar com o meu cerebro.");
    }
    Serial.println("\nDigite outra pergunta:");
  }
  delay(1);
}
