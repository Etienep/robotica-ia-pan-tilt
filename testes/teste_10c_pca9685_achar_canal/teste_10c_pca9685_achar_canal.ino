// Teste 10c - PCA9685: descobrir em qual CANAL cada motor esta
// Mexe um canal de cada vez (0, 1, 2 ... 15) e escreve o numero no Monitor Serial.
// Olhe qual numero aparece quando cada motor mexer. Monitor Serial: 115200

#include <Wire.h>
#include <Adafruit_PWMServoDriver.h>

Adafruit_PWMServoDriver pca = Adafruit_PWMServoDriver(0x40);

void canal(int c, int graus) { pca.writeMicroseconds(c, map(graus, 0, 180, 500, 2400)); }

void setup() {
  Serial.begin(115200);
  delay(1500);
  Wire.begin(8, 9);
  pca.begin();
  pca.setOscillatorFrequency(27000000);
  pca.setPWMFreq(50);
  for (int c = 0; c < 16; c++) canal(c, 90);   // todos no meio
  Serial.println("Teste 10c - procurando os canais. Todos no meio.");
  delay(2000);
}

void loop() {
  for (int c = 0; c < 16; c++) {
    Serial.print(">>> Mexendo o CANAL ");
    Serial.println(c);
    canal(c, 70);  delay(600);
    canal(c, 110); delay(600);
    canal(c, 90);  delay(1300);
  }
  Serial.println("----- recomecando -----");
}
