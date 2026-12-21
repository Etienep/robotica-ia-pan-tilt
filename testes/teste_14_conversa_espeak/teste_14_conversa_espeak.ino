// Teste 14 - Conversa 100% local: Qwen (LM Studio) + voz eSpeak NG no PC
// - IA sem "thinking" (reasoning: off) -> responde mais rapido
// - Memoria da conversa (o robo lembra o que voces falaram)
// - Voz eSpeak NG pela "ponte de voz" do PC (sem Google, sem internet)
//
// No PC, antes de ligar o robo:
//   1) LM Studio aberto, servidor "Running", modelo carregado
//   2) Ponte de voz ligada: dois cliques em robotica_ia\pc\iniciar_voz.bat
//      (ou, uma vez so, "ativar_inicio_automatico.bat" para ligar sozinha com o Windows)
// Bibliotecas: as mesmas do teste 13. Placa: OPI PSRAM, 16MB, "Huge APP".
// Monitor Serial: 115200 + "New Line".
// Comandos no Monitor Serial:  novo = esquece a conversa | status = confere o PC | wifi = trocar de Wi-Fi

#include <WiFi.h>
#include <WiFiManager.h>
#include <Wire.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <Preferences.h>     // guarda a memoria da conversa mesmo desligando
#include <Adafruit_PWMServoDriver.h>
#include "Audio.h"

// ---- Endereco do PC ----
const char* IP_DO_PC = "192.168.1.34";
const char* MODELO   = "qwen3.6-35b";      // so e usado se nenhum modelo estiver carregado

// ---- Personalidade ----
const char* PERSONALIDADE =
  "Voce e o robo do Etiene: uma cabeca robotica simpatica e curiosa, que fala portugues do Brasil. "
  "Responda de forma curta e objetiva (1 a 3 frases), sem emojis e sem simbolos, "
  "a nao ser que peçam para explicar ou contar uma historia. "
  "Voce pode mexer a cabeca: 'lados' de 30 (esquerda) a 150 (direita), 90 e o centro; "
  "'cima' de 70 (cima) a 110 (baixo), 90 e o centro. Escolha um movimento que combine com a fala. "
  "Responda SOMENTE com um JSON neste formato, sem mais nada: "
  "{\"fala\":\"texto\",\"lados\":90,\"cima\":90}";

// ---- Motores ----
const int CANAL_LADOS = 15, CANAL_CIMA = 14;

// ---- Som ----
const int PINO_BCLK = 5, PINO_LRC = 6, PINO_DIN = 7;
const int VOLUME = 18;                  // 0 a 21
const bool  VOZ_ROBO  = false;          // o eSpeak ja e robotico; true = efeito extra
const float FREQ_ROBO = 30.0;

void audio_process_i2s(int32_t* buf, int16_t palavras, bool* continuar) {
  *continuar = true;
  if (!VOZ_ROBO) return;
  static float fase = 0;
  const float passo = 2.0f * PI * FREQ_ROBO / 48000.0f;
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

void escreverMotor(int canal, int graus) { pca.writeMicroseconds(canal, map(graus, 0, 180, 500, 2400)); }

void moverSuave(int canal, int &atual, int destino) {
  while (atual != destino) {
    atual += (destino > atual) ? min(2, destino - atual) : -min(2, atual - destino);
    escreverMotor(canal, atual);
    delay(15);
  }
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

String modeloEmUso = "";   // carregado da memoria no setup

// Uma chamada ao LM Studio. Devolve o codigo HTTP e a resposta.
int chamarIA(const String& pergunta, bool comMemoria, bool semThinking, String& resp) {
  JsonDocument req;
  req["model"] = modeloEmUso;
  bool continuar = comMemoria && ultimaResposta.length();
  // A personalidade vai so na 1a mensagem: ela ja fica guardada na memoria da conversa.
  // (Mandar de novo da o erro "System message must be at the beginning" no Qwen.)
  if (!continuar) req["system_prompt"] = PERSONALIDADE;
  req["input"] = pergunta;
  if (semThinking) req["reasoning"] = "off";        // SEM thinking: resposta direta
  req["temperature"] = 0.7;
  req["max_output_tokens"] = 300;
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
const char* FRASES_ESPERA[] = {
  "Hum, deixa eu pensar.",
  "Estou buscando as informacoes.",
  "So um instante, estou processando o contexto.",
  "Aguarde mais um pouco, ainda estou processando."
};
const int QTD_FRASES = sizeof(FRASES_ESPERA) / sizeof(FRASES_ESPERA[0]);
const unsigned long ESPERA_FRASE_MS = 5000;   // fala uma frase a cada 5 s de silencio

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

void falarSemEsperar(const char* frase) {
  Serial.print("Robo (esperando): "); Serial.println(frase);
  String url = String("http://") + IP_DO_PC + ":5005/falar?texto=" + paraURL(frase);
  audio.connecttohost(url.c_str());
}

bool perguntarIA(const String& pergunta, String& fala, int& lados, int& cima) {
  // 1) descobre o modelo carregado agora
  String m = modeloAtivo();
  if (m.length() == 0) { Serial.print("(nenhum modelo carregado no LM Studio: usando "); Serial.print(MODELO); Serial.println(")"); m = MODELO; }
  if (m != modeloEmUso) { modeloEmUso = m; ultimaResposta = ""; Serial.print("Modelo ativo: "); Serial.println(modeloEmUso); }

  Serial.println("(aguardando a IA...)");
  unsigned long t0 = millis();

  // 2) manda a pergunta em segundo plano
  perguntaAtual = pergunta; iaTerminou = false;
  xTaskCreatePinnedToCore(tarefaIA, "ia", 16384, NULL, 1, NULL, 0);

  // 3) enquanto espera: inclina a cabeca "pensando" e fala uma frase a cada 5 s
  moverSuave(CANAL_CIMA, posCima, 84);
  moverSuave(CANAL_LADOS, posLados, 100);
  unsigned long proxima = t0 + ESPERA_FRASE_MS;
  int n = 0;
  while (!iaTerminou) {
    audio.loop();
    if (audio.isRunning()) proxima = millis() + ESPERA_FRASE_MS;      // conta 5 s depois que parou de falar
    else if (millis() >= proxima) {
      falarSemEsperar(FRASES_ESPERA[n % QTD_FRASES]); n++;
      proxima = millis() + ESPERA_FRASE_MS;
    }
    delay(1);
  }
  if (audio.isRunning()) esperarSomAcabar(30000);   // deixa terminar a frase de espera

  String resp = respostaAtual;
  int codigo = codigoAtual;
  if (codigo != 200) { mostrarErro(codigo, resp); return false; }

  JsonDocument r;
  if (deserializeJson(r, resp)) { Serial.println("Resposta estranha:"); Serial.println(resp.substring(0, 300)); return false; }
  ultimaResposta = r["response_id"] | "";
  salvarMemoria(modeloEmUso, ultimaResposta);
  Serial.printf("(a IA respondeu em %.1f s | tokens de thinking: %d)\n",
                (millis() - t0) / 1000.0, (int)(r["stats"]["reasoning_output_tokens"] | 0));
  String conteudo = "";
  for (JsonObject item : r["output"].as<JsonArray>())
    if (String((const char*)(item["type"] | "")) == "message") conteudo += (const char*)(item["content"] | "");

  fala = conteudo; lados = 90; cima = 90;   // se nao vier JSON, fala o texto todo
  int a = conteudo.indexOf('{'), b = conteudo.lastIndexOf('}');
  if (a >= 0 && b > a) {
    JsonDocument j;
    if (!deserializeJson(j, conteudo.substring(a, b + 1))) {
      fala  = j["fala"] | conteudo.c_str();
      lados = constrain((int)(j["lados"] | 90), 30, 150);
      cima  = constrain((int)(j["cima"]  | 90), 70, 110);
    }
  }
  fala.trim();
  return fala.length() > 0;
}

// Confere se o cerebro (LM Studio) e a voz (ponte) estao ligados no PC
bool servicoLigado(const String& url) {
  HTTPClient http; http.setTimeout(3000);
  http.begin(url); int c = http.GET(); http.end();
  return c == 200;
}

void conferirPC() {
  String m = modeloAtivo();
  bool voz = servicoLigado(String("http://") + IP_DO_PC + ":5005/status");
  bool ia  = servicoLigado(String("http://") + IP_DO_PC + ":1234/v1/models");
  Serial.println("----- Conferindo o PC -----");
  Serial.println(ia  ? "Cerebro (LM Studio): LIGADO" : "Cerebro (LM Studio): DESLIGADO -> abra o LM Studio e ligue o servidor");
  if (m.length()) { Serial.print("Modelo carregado:    "); Serial.println(m); }
  else Serial.println("Modelo carregado:    NENHUM (carregue um no LM Studio)");
  Serial.println(voz ? "Voz (ponte eSpeak):  LIGADA" : "Voz (ponte eSpeak):  DESLIGADA -> de dois cliques em pc\\iniciar_voz.bat");
  Serial.println("---------------------------");
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("Teste 14 - conversa 100% local (LM Studio + eSpeak)");

  memoria.begin("robo", false);
  modeloEmUso    = memoria.getString("modelo", "");
  ultimaResposta = memoria.getString("resposta", "");
  Serial.println(ultimaResposta.length() ? "(lembrando da conversa anterior)" : "(conversa nova)");

  Wire.begin(8, 9);
  pca.begin(); pca.setOscillatorFrequency(27000000); pca.setPWMFreq(50);
  escreverMotor(CANAL_LADOS, 90); escreverMotor(CANAL_CIMA, 90);

  audio.setPinout(PINO_BCLK, PINO_LRC, PINO_DIN);
  audio.setVolume(VOLUME);

  WiFiManager wm;
  wm.setConfigPortalTimeout(300);
  Serial.println("Conectando no Wi-Fi... (se for a 1a vez, conecte o celular na rede 'Robo-Etiene')");
  if (!wm.autoConnect("Robo-Etiene")) { Serial.println("NAO conectou. Aperte RST."); return; }
  Serial.print("Conectado! IP do robo: "); Serial.println(WiFi.localIP());

  conferirPC();
  falar("Ola! Estou pronto para conversar.");
  Serial.println("\nDigite sua pergunta e aperte Enter  (novo = esquecer conversa | status = conferir o PC):");
}

void loop() {
  audio.loop();
  if (Serial.available()) {
    String pergunta = Serial.readStringUntil('\n');
    pergunta.trim();
    if (pergunta.length() == 0) return;
    if (pergunta == "wifi") { WiFiManager wm; wm.resetSettings(); delay(500); ESP.restart(); }
    if (pergunta == "status") { conferirPC(); return; }
    if (pergunta == "novo") { ultimaResposta = ""; salvarMemoria(modeloEmUso, ""); Serial.println("(conversa esquecida)"); falar("Pronto, comecando do zero."); return; }
    if (WiFi.status() != WL_CONNECTED) { Serial.println("Sem Wi-Fi! Aperte RST."); return; }
    Serial.print("\nVoce: "); Serial.println(pergunta);

    String fala; int lados, cima;
    if (perguntarIA(pergunta, fala, lados, cima)) {
      moverSuave(CANAL_LADOS, posLados, lados);
      moverSuave(CANAL_CIMA, posCima, cima);
      falar(fala);
      moverSuave(CANAL_LADOS, posLados, 90);
      moverSuave(CANAL_CIMA, posCima, 90);
    } else {
      falar("Ops, nao consegui falar com o meu cerebro.");
    }
    Serial.println("\nDigite outra pergunta:");
  }
  delay(1);
}
