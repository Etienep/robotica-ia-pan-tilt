// Teste 05c - Motor 2 (cima e baixo): mesmo diagnostico do 05b, no borne 13
// Faz 3 comandos UMA vez so e depois desliga o sinal do motor.
// Ligacao: marrom -> GND | vermelho -> 5Vin | laranja -> borne 13 (motor 1 desligado durante o teste)
// Monitor Serial: 115200
//
// Motor de 180 graus: vai para uma posicao e PARA em cada etapa.
// Motor de 360 graus: na etapa 1 fica parado (ou quase), na 2 gira para um lado
//                     e na 3 gira para o OUTRO lado.

const int PINO_MOTOR = 13;   // motor 2 (cima e baixo) no borne 13, ao lado do 14

void enviarPulso(int microssegundos) {
  ledcWrite(PINO_MOTOR, (uint32_t)microssegundos * 16384 / 20000);
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("Teste 05c - motor 2 (cima e baixo)");
  ledcAttach(PINO_MOTOR, 50, 14);

  Serial.println("Etapa 1 (4 s): comando MEIO (90 graus)");
  enviarPulso(1450);
  delay(4000);

  Serial.println("Etapa 2 (2 s): comando 60 graus");
  enviarPulso(1130);
  delay(2000);

  Serial.println("Etapa 3 (2 s): comando 120 graus");
  enviarPulso(1770);
  delay(2000);

  Serial.println("Etapa 4: MEIO de novo e depois sinal desligado");
  enviarPulso(1450);
  delay(1500);
  ledcWrite(PINO_MOTOR, 0);       // sem sinal: o motor fica solto e para
  Serial.println("Fim. Me conte o que o motor fez em cada etapa.");
}

void loop() {
}
