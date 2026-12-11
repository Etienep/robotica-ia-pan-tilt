// Teste 02 - Procurar redes Wi-Fi (nao precisa de senha)
// Data: 11/12/2026 - Resultado: OK (11 redes; Etienestarlink2g com sinal -73)
// Obs.: a ESP32 so enxerga redes de 2.4 GHz.

#include <WiFi.h>

void setup() {
  Serial.begin(115200);
  delay(1000);
  WiFi.mode(WIFI_STA);
}

void loop() {
  Serial.println("Procurando redes Wi-Fi...");
  int n = WiFi.scanNetworks();
  Serial.print("Redes encontradas: ");
  Serial.println(n);
  for (int i = 0; i < n; i++) {
    Serial.print(i + 1);
    Serial.print(") ");
    Serial.print(WiFi.SSID(i));
    Serial.print("  sinal: ");
    Serial.println(WiFi.RSSI(i));
  }
  Serial.println("----");
  delay(10000);
}
