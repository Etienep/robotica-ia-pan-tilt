// Teste 10b - PCA9685: mexe TODOS os 16 canais ao mesmo tempo (diagnostico)
// Serve para descobrir se o problema e o canal (lugar do plugue) ou a forca (fonte).
// Ligacao igual ao teste 10. Monitor Serial: 115200
// Com a fonte ligada, os motores devem ir para 70 e 110 graus, em qualquer canal que estejam.

#include <Wire.h>
#include <Adafruit_PWMServoDriver.h>

Adafruit_PWMServoDriver pca = Adafruit_PWMServoDriver(0x40);

void todosCanais(int graus) {
  int us = map(graus, 0, 180, 500, 2400);
  for (int canal = 0; canal < 16; canal++) pca.writeMicroseconds(canal, us);
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("Teste 10b - todos os canais");
  Wire.begin(8, 9);
  Wire.beginTransmission(0x40);
  if (Wire.endTransmission() != 0) {
    Serial.println("NAO encontrei a PCA9685 (0x40). Confira os 4 fios.");
    while (true) delay(1000);
  }
  Serial.println("PCA9685 encontrada!");
  pca.begin();
  pca.setOscillatorFrequency(27000000);
  pca.setPWMFreq(50);
}

void loop() {
  Serial.println("Todos os canais: 70 graus");  todosCanais(70);  delay(1500);
  Serial.println("Todos os canais: 110 graus"); todosCanais(110); delay(1500);
}
