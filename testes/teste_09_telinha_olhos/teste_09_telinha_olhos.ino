// Teste 09 - A telinha mostra uma mensagem e depois dois olhos que piscam
// Antes, instale a biblioteca (uma vez so):
//   Sketch -> Include Library -> Manage Libraries... -> procure "Adafruit SSD1306"
//   -> INSTALL -> na pergunta, clique em "INSTALL ALL"
// Ligacao: GND -> GND | VDD -> 3V3 | SCK -> borne 9 | SDA -> borne 8
// Monitor Serial: 115200

#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

Adafruit_SSD1306 tela(128, 64, &Wire, -1);

void desenharOlhos(int altura) {
  tela.clearDisplay();
  int y = 32 - altura / 2;
  int canto = min(8, altura / 2);
  tela.fillRoundRect(22, y, 30, altura, canto, SSD1306_WHITE);   // olho esquerdo
  tela.fillRoundRect(76, y, 30, altura, canto, SSD1306_WHITE);   // olho direito
  tela.display();
}

void piscar() {
  for (int h = 36; h >= 4; h -= 8) { desenharOlhos(h); delay(15); }
  for (int h = 4; h <= 36; h += 8) { desenharOlhos(h); delay(15); }
}

void setup() {
  Serial.begin(115200);
  delay(1000);
  Wire.begin(8, 9);   // SDA = 8, SCK = 9
  if (!tela.begin(SSD1306_SWITCHCAPVCC, 0x3C)) {
    Serial.println("Nao consegui ligar a telinha. Confira os fios.");
    while (true) delay(1000);
  }
  Serial.println("Telinha ligada!");

  tela.clearDisplay();
  tela.setTextColor(SSD1306_WHITE);
  tela.setTextSize(2);
  tela.setCursor(0, 0);
  tela.println("Ola!");
  tela.setTextSize(1);
  tela.println();
  tela.println("Eu sou o robo");
  tela.println("da Etiene :)");
  tela.display();
  delay(4000);
}

void loop() {
  desenharOlhos(36);
  delay(random(1500, 4000));   // espera um tempo diferente a cada vez
  piscar();
}
