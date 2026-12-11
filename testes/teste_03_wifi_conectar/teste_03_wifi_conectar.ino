// Teste 03 - Conectar na rede Wi-Fi de casa
// Data: 11/12/2026 - Resultado: OK (conectou; endereco da placa: 192.168.1.118)
// ATENCAO: troque a senha abaixo antes de gravar. Nao suba a senha para o GitHub.

#include <WiFi.h>

const char* REDE  = "Etienestarlink2g";
const char* SENHA = "COLOQUE_SUA_SENHA_AQUI";

void setup() {
  Serial.begin(115200);
  delay(1000);
  Serial.print("Conectando em ");
  Serial.println(REDE);
  WiFi.begin(REDE, SENHA);
  int tentativas = 0;
  while (WiFi.status() != WL_CONNECTED && tentativas < 40) {
    delay(500);
    Serial.print(".");
    tentativas++;
  }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("Conectado!");
    Serial.print("Endereco da placa na rede: ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("Nao conectou. Confira a senha.");
  }
}

void loop() {}
