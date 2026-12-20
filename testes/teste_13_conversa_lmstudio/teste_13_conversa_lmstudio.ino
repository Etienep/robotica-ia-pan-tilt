// Teste 13 - Conversar com a IA local (Qwen no LM Studio do PC)
// Voce digita uma pergunta no Monitor Serial -> a ESP32 manda para o LM Studio pela Wi-Fi
// -> a IA responde em JSON {"fala","lados","cima"} -> o robo fala (voz robotica) e mexe a cabeca.
//
// Bibliotecas: "Adafruit PWM Servo Driver", "ESP32-audioI2S", "ArduinoJson" (ja instaladas)
//              e "WiFiManager" (tzapu) -> instalar pelos livrinhos.
// Placa: PSRAM "OPI PSRAM"; Flash Size 16MB; Partition Scheme "Huge APP (3MB No OTA/1MB SPIFFS)".
// Monitor Serial: 115200 e, no canto de baixo, escolha "New Line".
// Ligacao: igual aos testes 10, 11 e 12.

#include <WiFi.h>
#include <WiFiManager.h>
#include <Wire.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <Adafruit_PWMServoDriver.h>
#include "Audio.h"

// ---- Wi-Fi: SEM senha no codigo! ----
// Na 1a vez, o robo cria a rede "Robo-Etiene". Conecte o celular nela,
// escolha a sua Wi-Fi e digite a senha. A placa guarda e nao pergunta mais.
// Para trocar de Wi-Fi: digite  wifi  no Monitor Serial e aperte Enter.

// ---- LM Studio (no PC) ----
// Endereco que aparece no LM Studio (aba Developer), terminando em /v1/chat/completions
const char* LMSTUDIO_URL = "http://192.168.1.34:1234/v1/chat/completions";
// Nome do modelo como aparece no LM Studio (API identifier)
const char* MODELO = "qwen3.6-35b";   // mais rapido (MoE). Ou "qwen3.8-27b"

// ---- Personalidade (vamos caprichar nela depois!) ----
const char* PERSONALIDADE =
  "Voce e o robo do Etiene: uma cabeca robotica simpatica e curiosa, que fala portugues do Brasil. "
  "Responda SEMPRE com no maximo 2 frases curtas (ate 150 letras), sem emojis. "
  "Voce pode mexer a cabeca: 'lados' de 40 (esquerda) a 140 (direita), 90 e o centro; "
  "'cima' de 70 (cima) a 110 (baixo), 90 e o centro. Escolha um movimento que combine com a fala. "
  "Responda somente no formato JSON pedido.";

// ---- Motores ----
const int CANAL_LADOS = 15, CANAL_CIMA = 14;

// ---- Som ----
const int PINO_BCLK = 5, PINO_LRC = 6, PINO_DIN = 7;
const int VOLUME = 18;
const bool  VOZ_ROBO  = true;
const float FREQ_ROBO = 50.0;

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

void falar(const String& frase) {
  Serial.print("Robo: "); Serial.println(frase);
  if (!audio.connecttospeech(frase.c_str(), "pt")) Serial.println("(nao consegui falar)");
  esperarSomAcabar(30000);
}

// Pergunta para a IA. Devolve true se deu certo.
bool perguntarIA(const String& pergunta, String& fala, int& lados, int& cima) {
  JsonDocument req;
  req["model"] = MODELO;
  req["temperature"] = 0.7;
  req["max_tokens"] = 400;
  JsonArray msgs = req["messages"].to<JsonArray>();
  JsonObject s = msgs.add<JsonObject>(); s["role"] = "system"; s["content"] = PERSONALIDADE;
  JsonObject u = msgs.add<JsonObject>(); u["role"] = "user";   u["content"] = pergunta + " /no_think";
  // Formato obrigatorio da resposta (JSON)
  JsonObject rf = req["response_format"].to<JsonObject>();
  rf["type"] = "json_schema";
  JsonObject js = rf["json_schema"].to<JsonObject>();
  js["name"] = "resposta_robo"; js["strict"] = true;
  JsonObject sc = js["schema"].to<JsonObject>();
  sc["type"] = "object";
  JsonObject pr = sc["properties"].to<JsonObject>();
  pr["fala"]["type"] = "string";
  pr["lados"]["type"] = "integer";
  pr["cima"]["type"] = "integer";
  JsonArray rq = sc["required"].to<JsonArray>(); rq.add("fala"); rq.add("lados"); rq.add("cima");

  String corpo; serializeJson(req, corpo);
  HTTPClient http;
  http.setTimeout(65000);   // maximo da ESP32: 65 segundos (90000 "estourava" e virava 24 s)
  http.begin(LMSTUDIO_URL);
  http.addHeader("Content-Type", "application/json");
  Serial.println("(pensando...)");
  int codigo = http.POST(corpo);
  if (codigo != 200) {
    Serial.printf("Erro ao falar com o LM Studio: %d %s\n", codigo, http.errorToString(codigo).c_str());
    Serial.println(http.getString());
    http.end(); return false;
  }
  String resp = http.getString(); http.end();

  JsonDocument r;
  if (deserializeJson(r, resp)) { Serial.println("Resposta estranha do LM Studio:"); Serial.println(resp); return false; }
  String conteudo = r["choices"][0]["message"]["content"] | "";
  int fim = conteudo.indexOf("</think>");                 // se o Qwen "pensou", ignora o pensamento
  if (fim >= 0) conteudo = conteudo.substring(fim + 8);
  int a = conteudo.indexOf('{'), b = conteudo.lastIndexOf('}');
  if (a < 0 || b < a) { Serial.println("A IA nao mandou JSON:"); Serial.println(conteudo); return false; }

  JsonDocument j;
  if (deserializeJson(j, conteudo.substring(a, b + 1))) { Serial.println("JSON da IA com erro:"); Serial.println(conteudo); return false; }
  fala  = j["fala"]  | "Hum, nao entendi.";
  lados = constrain((int)(j["lados"] | 90), 40, 140);
  cima  = constrain((int)(j["cima"]  | 90), 70, 110);
  return true;
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("Teste 13 - conversa com a IA local (LM Studio)");

  Wire.begin(8, 9);
  pca.begin(); pca.setOscillatorFrequency(27000000); pca.setPWMFreq(50);
  escreverMotor(CANAL_LADOS, 90); escreverMotor(CANAL_CIMA, 90);

  audio.setPinout(PINO_BCLK, PINO_LRC, PINO_DIN);
  audio.setVolume(VOLUME);

  WiFiManager wm;
  wm.setConfigPortalTimeout(300);   // espera ate 5 minutos voce configurar pelo celular
  Serial.println("Conectando no Wi-Fi... (se for a 1a vez, conecte o celular na rede 'Robo-Etiene')");
  if (!wm.autoConnect("Robo-Etiene")) { Serial.println("NAO conectou. Aperte RST e tente de novo."); return; }
  Serial.print(" conectado! IP do robo: "); Serial.println(WiFi.localIP());

  falar("Ola! Estou pronto para conversar.");
  Serial.println("\nDigite sua pergunta aqui em cima e aperte Enter:");
}

void loop() {
  audio.loop();
  if (Serial.available()) {
    String pergunta = Serial.readStringUntil('\n');
    pergunta.trim();
    if (pergunta.length() == 0) return;
    if (pergunta == "wifi") {                     // apaga o Wi-Fi guardado e reinicia
      Serial.println("Apagando o Wi-Fi guardado... o robo vai reiniciar e criar a rede 'Robo-Etiene'.");
      WiFiManager wm; wm.resetSettings(); delay(500); ESP.restart();
    }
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
