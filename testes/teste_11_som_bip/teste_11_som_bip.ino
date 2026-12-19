// Teste 11 - Som: amplificador MAX98357A + alto-falante 4 ohm
// Toca um "bip" e depois uma musiquinha (do re mi fa sol).
// Nao precisa instalar biblioteca (ESP_I2S ja vem com a placa ESP32).
// Ligacao (jumpers femea-macho, do amplificador para os bornes da ESP32):
//   BCLK -> borne 5 | LRC -> borne 6 | DIN -> borne 7 | Vin -> 5Vin | GND -> um GND livre
//   GAIN e SD ficam livres. Alto-falante: preto no (-), vermelho no (+)
// Monitor Serial: 115200

#include <ESP_I2S.h>
#include <math.h>

const int PINO_BCLK = 5;
const int PINO_LRC  = 6;
const int PINO_DIN  = 7;
const int TAXA = 22050;        // amostras por segundo
const int VOLUME = 3000;       // 0 a 32000 (comece baixo!)

I2SClass i2s;

void tocarNota(float frequencia, int milissegundos) {
  int total = (long)TAXA * milissegundos / 1000;
  int16_t bloco[256];
  int i = 0;
  while (i < total) {
    int n = 0;
    for (; n < 256 && i < total; n++, i++) {
      float som = (frequencia > 0) ? sinf(2.0f * PI * frequencia * i / TAXA) : 0;
      bloco[n] = (int16_t)(som * VOLUME);
    }
    i2s.write((uint8_t*)bloco, n * sizeof(int16_t));
  }
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("Teste 11 - Som");
  i2s.setPins(PINO_BCLK, PINO_LRC, PINO_DIN);
  if (!i2s.begin(I2S_MODE_STD, TAXA, I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO)) {
    Serial.println("ERRO ao iniciar o som (I2S).");
    while (true) delay(1000);
  }
  Serial.println("Som pronto!");
}

void loop() {
  Serial.println("Bip!");
  tocarNota(1000, 300);
  tocarNota(0, 700);

  Serial.println("Do re mi fa sol");
  float notas[] = {262, 294, 330, 349, 392};
  for (int k = 0; k < 5; k++) { tocarNota(notas[k], 300); tocarNota(0, 50); }
  tocarNota(0, 3000);
}
