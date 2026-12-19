// Teste 05b - Descobrir se o motor e de 180 graus ou de 360 graus (giro continuo)
// Faz 3 comandos UMA vez so e depois desliga o sinal do motor.
// Ligacao (3 bornes vizinhos): marrom -> GND | vermelho -> 5Vin | laranja -> borne 14
// Monitor Serial: 115200
//
// Motor de 180 graus: vai para uma posicao e PARA em cada etapa.
// Motor de 360 graus: na etapa 1 fica parado (ou quase), na 2 gira para um lado
//                     e na 3 gira para o OUTRO lado.

const int PINO_MOTOR = 14;   // borne 14, ao lado do 5Vin e do GND (era 4)

void enviarPulso(int microssegundos) {
  ledcWrite(PINO_MOTOR, (uint32_t)microssegundos * 16384 / 20000);
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("Teste 05b - diagnostico do motor");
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
