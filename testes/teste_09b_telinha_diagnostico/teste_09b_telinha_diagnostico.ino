// Teste 09b - Descobrir o "tipo" da telinha (SSD1306 ou SH1106)
// A placa encontra a telinha (teste 08), mas a tela ficou apagada no teste 09.
// Este teste tenta os dois tipos, um de cada vez, mais devagar.
// Antes, instale a biblioteca (uma vez so):
//   livrinhos (Library Manager) -> procure "U8g2" -> "U8g2 by oliver" -> INSTALL
// Ligacao: GND -> GND | VDD -> 3V3 | SCK -> borne 9 | SDA -> borne 8
// Monitor Serial: 115200

#include <Wire.h>
#include <U8g2lib.h>

// (girar, reset, pino SCK, pino SDA)
U8G2_SSD1306_128X64_NONAME_F_HW_I2C tipoA(U8G2_R0, U8X8_PIN_NONE, 9, 8);
U8G2_SH1106_128X64_NONAME_F_HW_I2C  tipoB(U8G2_R0, U8X8_PIN_NONE, 9, 8);

void mostrar(U8G2 &tela, const char *letra) {
  tela.setBusClock(100000);      // mais devagar, para fios compridos
  tela.begin();
  tela.setContrast(255);
  tela.clearBuffer();
  tela.setDrawColor(1);
  tela.drawBox(0, 0, 128, 64);   // tela toda acesa
  tela.setDrawColor(0);
  tela.setFont(u8g2_font_logisoso32_tf);
  tela.drawStr(52, 48, letra);   // letra apagada no meio
  tela.setDrawColor(1);
  tela.sendBuffer();
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("Teste 09b - diagnostico da telinha");
}

void loop() {
  Serial.println("Tipo A (SSD1306): a tela acendeu toda branca com a letra A?");
  mostrar(tipoA, "A");
  delay(6000);

  Serial.println("Tipo B (SH1106): a tela acendeu toda branca com a letra B?");
  mostrar(tipoB, "B");
  delay(6000);
}
