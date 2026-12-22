// Teste 18 - Microfone INMP441 (I2S): o robo "escuta"
// Mostra no Monitor Serial uma barrinha com o volume do som que o microfone ouve.
// Fale, bata palmas ou assopre perto do microfone: a barra tem que crescer.
//
// Ligacao (INMP441 -> borne da placa):
//   VDD -> 3V3   (NUNCA no 5V!)
//   GND -> GND
//   L/R -> GND   (canal esquerdo)
//   SCK -> 15
//   WS  -> 16
//   SD  -> 17
// O som (MAX98357A nos pinos 5, 6, 7) continua separado: a placa tem 2 portas I2S.
//
// Placa: ESP32S3 Dev Module. Monitor Serial: 115200.

#include <ESP_I2S.h>

const int PINO_SCK = 15;
const int PINO_WS  = 16;
const int PINO_SD  = 17;

I2SClass mic;

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("Teste 18 - microfone INMP441. Fale perto dele!");
  mic.setPins(PINO_SCK, PINO_WS, -1, PINO_SD);          // (bclk, ws, saida, entrada)
  if (!mic.begin(I2S_MODE_STD, 16000, I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT)) {
    Serial.println("ERRO: nao consegui ligar o microfone (confira os fios SCK 15, WS 16, SD 17).");
    while (true) delay(1000);
  }
  Serial.println("Microfone ligado. Silencio = barra pequena; fala = barra grande.");
}

void loop() {
  static int32_t amostras[512];
  size_t lidos = mic.readBytes((char*)amostras, sizeof(amostras));
  int n = lidos / 4;
  if (n == 0) { Serial.println("(nenhum dado: confira VDD no 3V3, GND e L/R no GND)"); delay(500); return; }

  // o INMP441 manda 24 bits dentro de 32: tira o "zero" medio e calcula o volume (RMS)
  double media = 0;
  for (int i = 0; i < n; i++) media += (amostras[i] >> 8);
  media /= n;
  double soma = 0;
  for (int i = 0; i < n; i++) { double v = (amostras[i] >> 8) - media; soma += v * v; }
  double rms = sqrt(soma / n);

  int barras = constrain((int)(log10(rms + 1) * 12) - 24, 0, 50);   // escala que o ouvido entende
  Serial.printf("%7.0f |", rms);
  for (int i = 0; i < barras; i++) Serial.print('#');
  Serial.println();
  delay(100);
}
