// Teste 07b - Conferir os fios da camera SEM multimetro
// Uma camera USB ligada e com energia "puxa para cima" o fio D+.
// Aqui a placa so OLHA os bornes 19 e 20 (nao manda nada para a camera).
// Ligacao: fios da camera em 5Vin, GND, 19 e 20 (como no teste 07).
// Monitor Serial: 115200

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("Teste 07b - olhando os fios 19 e 20 da camera");
  pinMode(19, INPUT_PULLDOWN);
  pinMode(20, INPUT_PULLDOWN);
}

void loop() {
  int b19 = digitalRead(19);
  int b20 = digitalRead(20);
  Serial.printf("borne 19 = %s   |   borne 20 = %s   ->  ",
                b19 ? "ALTO" : "baixo", b20 ? "ALTO" : "baixo");
  if (!b19 && !b20)     Serial.println("camera SEM energia ou fio D+ solto (confira vermelho, preto e emendas)");
  else if (b20 && !b19) Serial.println("OK: energia chegando e D+ no borne 20 (posicao certa)");
  else if (b19 && !b20) Serial.println("energia OK, mas D+ esta no 19: TROQUE os fios dos bornes 19 e 20");
  else                  Serial.println("os dois altos: estranho, me mande uma foto");
  delay(1000);
}
