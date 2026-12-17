// Teste 05a - Motor sem Wi-Fi: a cabeca gira sozinha, devagar, de um lado para o outro
// Ligacao: fio branco do cabo -> borne 4 | vermelho -> 5Vin | preto -> GND
// Monitor Serial: 115200

const int PINO_MOTOR = 4;

void moverMotor(int angulo) {
  if (angulo < 10)  angulo = 10;     // nao forca o motor no fim do curso
  if (angulo > 170) angulo = 170;
  int pulso = map(angulo, 0, 180, 500, 2400);      // microssegundos
  ledcWrite(PINO_MOTOR, (uint32_t)pulso * 16384 / 20000);
  Serial.print("Angulo: ");
  Serial.println(angulo);
}

void setup() {
  Serial.begin(115200);
  delay(1000);
  Serial.println("Teste 05a - motor sem Wi-Fi");
  ledcAttach(PINO_MOTOR, 50, 14);   // sinal de servo: 50 vezes por segundo
  moverMotor(90);                   // comeca no meio
  delay(2000);
}

void loop() {
  moverMotor(45);  delay(1500);     // um lado
  moverMotor(90);  delay(1500);     // meio
  moverMotor(135); delay(1500);     // outro lado
  moverMotor(90);  delay(1500);     // meio
}
