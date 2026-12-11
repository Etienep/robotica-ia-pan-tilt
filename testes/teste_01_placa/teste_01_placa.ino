// Teste 01 - A placa conversa com o computador
// Data: 11/12/2026 - Resultado: OK
// Placa: ESP32S3 Dev Module | Porta: COM7 (entrada COM, ao lado dos pinos 19 e 20)
// Flash Size: 16MB | PSRAM: OPI PSRAM | Serial Monitor: 115200 baud
// Esperado: frases a cada 2 s, chip ESP32-S3, 8 MB de PSRAM, LED verde piscando.

void setup() {
  Serial.begin(115200);
  delay(1000);
}

void loop() {
  Serial.println("Ola! A ESP32 esta falando com o computador.");
  Serial.print("Chip: ");
  Serial.println(ESP.getChipModel());
  Serial.print("Memoria extra (PSRAM): ");
  Serial.print(ESP.getPsramSize() / 1024 / 1024);
  Serial.println(" MB");
  rgbLedWrite(48, 0, 40, 0);   // LED verde
  delay(1000);
  rgbLedWrite(48, 0, 0, 0);    // apaga
  delay(1000);
}
