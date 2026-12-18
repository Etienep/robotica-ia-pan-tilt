// Teste 08 - A placa enxerga a telinha OLED? (confere se a solda ficou boa)
// Nao precisa instalar nenhuma biblioteca.
// Ligacao (jumpers femea-macho):
//   GND -> GND   |   VDD -> 3V3   |   SCK -> borne 9   |   SDA -> borne 8
// Monitor Serial: 115200

#include <Wire.h>

const int PINO_SDA = 8;
const int PINO_SCL = 9;   // na telinha esse pino se chama SCK

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println();
  Serial.println("Teste 08 - procurando a telinha...");
  Wire.begin(PINO_SDA, PINO_SCL);
}

void loop() {
  int achados = 0;
  for (byte endereco = 1; endereco < 127; endereco++) {
    Wire.beginTransmission(endereco);
    if (Wire.endTransmission() == 0) {
      Serial.printf("Encontrei um aparelho no endereco 0x%02X", endereco);
      if (endereco == 0x3C || endereco == 0x3D) Serial.print("  <-- E A TELINHA! A solda esta boa.");
      Serial.println();
      achados++;
    }
  }
  if (achados == 0) {
    Serial.println("Nada encontrado. Confira os 4 fios e, se estiverem certos, a solda.");
  }
  Serial.println("--- procurando de novo em 5 segundos ---");
  delay(5000);
}
