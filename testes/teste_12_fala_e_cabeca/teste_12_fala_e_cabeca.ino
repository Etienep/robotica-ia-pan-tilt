// Teste 12 - O robo fala, mexe a cabeca e faz bip
// Sequencia (roda 1 vez; aperte RST para repetir):
//   1) fala a frase 1
//   2) cabeca: esquerda total -> direita total -> centro -> bip
//   3) fala a frase 2
//   4) cabeca: cima total -> baixo total -> centro -> bip
//   5) fala a frase 3
//
// Precisa de Wi-Fi (a voz vem do Google, em portugues).
// Bibliotecas: "Adafruit PWM Servo Driver" (ja instalada) e "ESP32-audioI2S" (schreibfaul1).
// Ligacao: igual aos testes 10 (PCA9685: SCL 9, SDA 8; motores canais 15 e 14)
//          e 11 (amplificador: BCLK 5, LRC 6, DIN 7).
// Placa: Tools -> PSRAM: "OPI PSRAM"; Flash Size 16MB; Partition Scheme "Huge APP (3MB No OTA/1MB SPIFFS)". Monitor Serial: 115200

#include <WiFi.h>
#include <Wire.h>
#include <LittleFS.h>
#include <Adafruit_PWMServoDriver.h>
#include "Audio.h"

// ---- Wi-Fi (NUNCA mande foto desta parte com a senha!) ----
const char* WIFI_NOME  = "COLOQUE_O_NOME_DO_WIFI_AQUI";
const char* WIFI_SENHA = "COLOQUE_SUA_SENHA_AQUI";

// ---- Frases ----
const char* FRASE_1 = "Ola! Eu sou o robo do Etiene. Agora vou olhar para os lados.";
const char* FRASE_2 = "Agora vou olhar para cima e para baixo.";
const char* FRASE_3 = "Etiene ama Danielle, a nutricionista do futuro!";

// ---- Motores (PCA9685) ----
const int CANAL_LADOS = 15;
const int CANAL_CIMA  = 14;
// Limites iguais ao teste 10 (que funcionou bem). Pode aumentar aos poucos depois.
const int LADOS_ESQ = 60,  LADOS_DIR = 120;
const int CIMA_MAX  = 75,  BAIXO_MAX = 105;

// ---- Som ----
const int PINO_BCLK = 5, PINO_LRC = 6, PINO_DIN = 7;
const int VOLUME = 18;   // 0 a 21

// ---- Voz de robo ----
// true = voz robotica (efeito "modulacao em anel") | false = voz normal do Google
const bool  VOZ_ROBO  = true;
const float FREQ_ROBO = 50.0;   // 30 a 80: muda o "metalico" da voz

// A biblioteca chama esta funcao com cada pedacinho de som antes de tocar.
// Aqui multiplicamos o som por uma onda de 50 Hz: isso deixa a voz robotica.
void audio_process_i2s(int32_t* buf, int16_t palavras, bool* continuar) {
  *continuar = true;
  if (!VOZ_ROBO) return;
  static float fase = 0;
  const float passo = 2.0f * PI * FREQ_ROBO / 48000.0f;
  for (int i = 0; i + 1 < palavras; i += 2) {       // esquerda e direita juntas
    float m = sinf(fase);
    buf[i]     = (int32_t)(buf[i] * m);
    buf[i + 1] = (int32_t)(buf[i + 1] * m);
    fase += passo; if (fase > 2.0f * PI) fase -= 2.0f * PI;
  }
}

Adafruit_PWMServoDriver pca(0x40);
Audio audio;
int posLados = 90, posCima = 90;

void escreverMotor(int canal, int graus) {
  pca.writeMicroseconds(canal, map(graus, 0, 180, 500, 2400));
}

// Move devagar (2 graus a cada 15 ms) para nao dar tranco
void moverSuave(int canal, int &atual, int destino) {
  while (atual != destino) {
    atual += (destino > atual) ? min(2, destino - atual) : -min(2, atual - destino);
    escreverMotor(canal, atual);
    delay(15);
  }
  delay(300);
}

void esperarSomAcabar(unsigned long limiteMs) {
  unsigned long t0 = millis();
  while (millis() - t0 < 300) { audio.loop(); delay(1); }           // da tempo de comecar
  while (audio.isRunning() && millis() - t0 < limiteMs) { audio.loop(); delay(1); }
  delay(200);
}

void falar(const char* frase) {
  Serial.print("Falando: "); Serial.println(frase);
  if (!audio.connecttospeech(frase, "pt")) Serial.println("Nao consegui falar (sem internet?)");
  esperarSomAcabar(20000);
}

// Cria um arquivo bip.wav (1000 Hz, 0,3 s) na memoria da placa
void criarBip() {
  const int taxa = 16000, n = taxa * 3 / 10;
  File f = LittleFS.open("/bip.wav", "w");
  uint32_t dados = n * 2, tam = 36 + dados, v32; uint16_t v16;
  f.write((const uint8_t*)"RIFF", 4); f.write((uint8_t*)&tam, 4); f.write((const uint8_t*)"WAVEfmt ", 8);
  v32 = 16; f.write((uint8_t*)&v32, 4); v16 = 1; f.write((uint8_t*)&v16, 2); f.write((uint8_t*)&v16, 2);
  v32 = taxa; f.write((uint8_t*)&v32, 4); v32 = taxa * 2; f.write((uint8_t*)&v32, 4);
  v16 = 2; f.write((uint8_t*)&v16, 2); v16 = 16; f.write((uint8_t*)&v16, 2);
  f.write((const uint8_t*)"data", 4); f.write((uint8_t*)&dados, 4);
  for (int i = 0; i < n; i++) {
    int16_t s = (int16_t)(12000 * sinf(2 * PI * 1000.0f * i / taxa));
    f.write((uint8_t*)&s, 2);
  }
  f.close();
}

void bip() {
  Serial.println("Bip!");
  audio.connecttoFS(LittleFS, "/bip.wav");
  esperarSomAcabar(3000);
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("Teste 12 - fala + cabeca + bip");

  Wire.begin(8, 9);
  pca.begin();
  pca.setOscillatorFrequency(27000000);
  pca.setPWMFreq(50);
  escreverMotor(CANAL_LADOS, 90);
  escreverMotor(CANAL_CIMA, 90);

  if (!LittleFS.begin(true)) Serial.println("Erro na memoria LittleFS (o bip nao vai tocar)");
  else criarBip();

  audio.setPinout(PINO_BCLK, PINO_LRC, PINO_DIN);
  audio.setVolume(VOLUME);

  Serial.print("Conectando no Wi-Fi");
  WiFi.begin(WIFI_NOME, WIFI_SENHA);
  for (int i = 0; i < 40 && WiFi.status() != WL_CONNECTED; i++) { delay(500); Serial.print("."); }
  Serial.println(WiFi.status() == WL_CONNECTED ? " conectado!" : " NAO conectou (confira nome e senha)");

  // ----- A sequencia -----
  falar(FRASE_1);
  moverSuave(CANAL_LADOS, posLados, LADOS_ESQ);
  moverSuave(CANAL_LADOS, posLados, LADOS_DIR);
  moverSuave(CANAL_LADOS, posLados, 90);
  bip();

  falar(FRASE_2);
  moverSuave(CANAL_CIMA, posCima, CIMA_MAX);
  moverSuave(CANAL_CIMA, posCima, BAIXO_MAX);
  moverSuave(CANAL_CIMA, posCima, 90);
  bip();

  falar(FRASE_3);

  Serial.println("Fim! Aperte RST para repetir.");
}

void loop() {
  audio.loop();
  delay(1);
}
