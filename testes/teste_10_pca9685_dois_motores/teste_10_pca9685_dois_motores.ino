// Teste 10 - Placa controladora PCA9685 com os 2 motores
// Antes, instale a biblioteca (uma vez so):
//   livrinhos (Library Manager) -> procure "Adafruit PWM Servo Driver" -> INSTALL
// Ligacao (fileira de 6 pinos da PCA9685 -> bornes da ESP32, jumpers femea-macho):
//   GND -> GND | SCL -> borne 9 | SDA -> borne 8 | VCC -> 3V3   (OE e V+ ficam livres)
// Borne verde da PCA9685: V+ e GND da fonte 5V 3A (pelo adaptador P4).
// Motores (nesta placa HW-170 o canal 0 fica do lado do capacitor;
//   o lado do "I2C Address" tem os canais 15, 14, 13...):
//   canal 15 = lados (grupo da ponta, lado I2C Address) | canal 14 = cima e baixo (ao lado)
//   marrom no pino preto (GND), vermelho no vermelho (V+), laranja no amarelo (sinal)
// Monitor Serial: 115200

#include <Wire.h>
#include <Adafruit_PWMServoDriver.h>

Adafruit_PWMServoDriver pca = Adafruit_PWMServoDriver(0x40);

const int CANAL_LADOS = 15;
const int CANAL_CIMA  = 14;

void moverMotor(int canal, int graus) {
  graus = constrain(graus, 10, 170);
  int microssegundos = map(graus, 0, 180, 500, 2400);
  pca.writeMicroseconds(canal, microssegundos);
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("Teste 10 - PCA9685 com 2 motores");
  Wire.begin(8, 9);   // SDA = 8, SCL = 9

  Wire.beginTransmission(0x40);
  if (Wire.endTransmission() != 0) {
    Serial.println("NAO encontrei a PCA9685 (endereco 0x40). Confira os 4 fios: GND, SCL->9, SDA->8, VCC->3V3.");
    while (true) delay(1000);
  }
  Serial.println("PCA9685 encontrada no endereco 0x40!");

  pca.begin();
  pca.setOscillatorFrequency(27000000);
  pca.setPWMFreq(50);   // motores SG90 usam 50 vezes por segundo
  delay(10);

  moverMotor(CANAL_LADOS, 90);
  moverMotor(CANAL_CIMA, 90);
  Serial.println("Os dois motores no meio (90 graus).");
  delay(2000);
}

void loop() {
  Serial.println("Lados: esquerda");  moverMotor(CANAL_LADOS, 60);  delay(1200);
  Serial.println("Lados: direita");   moverMotor(CANAL_LADOS, 120); delay(1200);
  Serial.println("Lados: meio");      moverMotor(CANAL_LADOS, 90);  delay(1200);
  Serial.println("Cima");             moverMotor(CANAL_CIMA, 75);   delay(1200);   // pouco, para a mascara nao bater
  Serial.println("Baixo");            moverMotor(CANAL_CIMA, 105);  delay(1200);
  Serial.println("Cima/baixo: meio"); moverMotor(CANAL_CIMA, 90);   delay(2000);
}
