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
  // MONO no canal DIREITO: com o L/R no GND, o INMP441 fala no slot que esta placa chama de "direito"
  // (descoberto no teste de 22/12: o canal ESQ ficava vazio e o DIR tinha o som).
  if (!mic.begin(I2S_MODE_STD, 16000, I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_RIGHT)) {
    Serial.println("ERRO: nao consegui ligar o microfone (confira os fios SCK 15, WS 16, SD 17).");
    while (true) delay(1000);
  }
  Serial.println("Microfone ligado. Fique em silencio e depois fale: compare as barras.");
}

double volume(int32_t* a, int n) {
  double media = 0;
  for (int i = 0; i < n; i++) media += (a[i] >> 8);
  media /= n;
  double soma = 0;
  for (int i = 0; i < n; i++) { double v = (a[i] >> 8) - media; soma += v * v; }
  return sqrt(soma / n);
}

void loop() {
  static int32_t amostras[512];
  size_t lidos = mic.readBytes((char*)amostras, sizeof(amostras));
  int n = lidos / 4;
  if (n == 0) { Serial.println("(nenhum dado chegou)"); delay(500); return; }
  double v = volume(amostras, n);
  // barra em escala de "decibeis": silencio = poucas barras, fala alta = barra cheia
  int barras = constrain((int)((log10(v + 1) - 3.0) * 15), 0, 50);
  Serial.printf("%8.0f |", v);
  for (int i = 0; i < barras; i++) Serial.print('#');
  Serial.println();
  delay(100);
}
