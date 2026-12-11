// Teste 05 - Girar a cabeca (motor 1) pelo celular
// Data: 11/12/2026 - Resultado: (preparado, aguardando os jumpers macho-macho)
// Troque a senha antes de gravar. Nao envie a senha para o GitHub.
//
// Ligacao do motor 1 (com o cabo de extensao + 3 jumpers macho-macho):
//   fio preto  (marrom do motor)  -> borne GND
//   fio vermelho                  -> borne 5V
//   fio branco (laranja do motor) -> borne 4
// Nao precisa instalar biblioteca: o motor e controlado direto pelo pino.

#include <WiFi.h>
#include <WebServer.h>

const char* REDE  = "Etienestarlink2g";
const char* SENHA = "COLOQUE_SUA_SENHA_AQUI";

const int PINO_MOTOR = 4;
const int ANG_MIN = 10;     // limites de seguranca (evita bater no fim do curso)
const int ANG_MAX = 170;

WebServer servidor(80);
int anguloAtual = 90;

// Converte angulo (0-180) em pulso de 500 a 2400 microssegundos (padrao SG90)
void moverMotor(int angulo) {
  angulo = constrain(angulo, ANG_MIN, ANG_MAX);
  int pulso = map(angulo, 0, 180, 500, 2400);
  uint32_t duty = (uint32_t)pulso * 16384 / 20000;   // 50 Hz, 14 bits
  ledcWrite(PINO_MOTOR, duty);
  anguloAtual = angulo;
  Serial.print("Angulo: ");
  Serial.println(anguloAtual);
}

const char PAGINA[] PROGMEM = R"HTML(
<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cabeca do robo</title>
<style>
body{font-family:sans-serif;text-align:center;background:#111;color:#eee;margin:0;padding:24px}
input[type=range]{width:90%;max-width:420px;height:40px}
button{font-size:22px;padding:16px 22px;margin:8px;border:0;border-radius:12px;background:#2f6fd6;color:#fff}
#v{font-size:48px;font-weight:bold}
</style></head><body>
<h1>Cabeca do robo</h1>
<div id="v">90</div><div>graus</div>
<input type="range" id="s" min="10" max="170" value="90" oninput="mover(this.value)">
<div>
<button onclick="mover(45)">Esquerda</button>
<button onclick="mover(90)">Meio</button>
<button onclick="mover(135)">Direita</button>
</div>
<script>
let t;
function mover(a){document.getElementById('v').textContent=a;document.getElementById('s').value=a;
clearTimeout(t);t=setTimeout(()=>fetch('/angulo?v='+a),60)}
fetch('/estado').then(r=>r.text()).then(a=>{document.getElementById('v').textContent=a;document.getElementById('s').value=a});
</script></body></html>
)HTML";

void mostrarPagina() { servidor.send_P(200, "text/html", PAGINA); }
void angulo() {
  if (servidor.hasArg("v")) moverMotor(servidor.arg("v").toInt());
  servidor.send(200, "text/plain", String(anguloAtual));
}
void estado() { servidor.send(200, "text/plain", String(anguloAtual)); }

void setup() {
  Serial.begin(115200);
  delay(1000);
  ledcAttach(PINO_MOTOR, 50, 14);   // sinal de servo: 50 vezes por segundo
  moverMotor(90);                   // comeca no meio

  Serial.print("Conectando em ");
  Serial.println(REDE);
  WiFi.begin(REDE, SENHA);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();
  Serial.print("Abra no navegador: http://");
  Serial.println(WiFi.localIP());

  servidor.on("/", mostrarPagina);
  servidor.on("/angulo", angulo);
  servidor.on("/estado", estado);
  servidor.begin();
}

void loop() {
  servidor.handleClient();
}
