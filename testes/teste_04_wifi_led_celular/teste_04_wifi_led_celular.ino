// Teste 04 - Controlar o LED da placa pelo navegador (celular ou computador)
// Data: 11/12/2026 - Resultado: OK (funcionou no computador e no celular, endereco 192.168.1.118)
// Troque a senha antes de gravar. Nao envie a senha para o GitHub.
// Depois de gravar, abra no navegador o endereco que aparece no Serial Monitor.

#include <WiFi.h>
#include <WebServer.h>

const char* REDE  = "Etienestarlink2g";
const char* SENHA = "COLOQUE_SUA_SENHA_AQUI";

WebServer servidor(80);
bool ledLigado = false;

const char PAGINA[] PROGMEM = R"HTML(
<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Robo</title>
<style>
body{font-family:sans-serif;text-align:center;background:#111;color:#eee;margin:0;padding:30px}
button{font-size:26px;width:80%;max-width:320px;padding:22px;margin:12px;border:0;border-radius:14px}
.on{background:#2ea043;color:#fff}.off{background:#555;color:#fff}
</style></head><body>
<h1>Robo ESP32-S3</h1>
<p>LED da placa: <b id="st">?</b></p>
<button class="on" onclick="go('/ligar')">Ligar LED</button>
<button class="off" onclick="go('/desligar')">Desligar LED</button>
<script>
function go(u){fetch(u).then(r=>r.text()).then(t=>document.getElementById('st').textContent=t)}
go('/estado');
</script></body></html>
)HTML";

void mostrarPagina()  { servidor.send_P(200, "text/html", PAGINA); }
void ligar()          { ledLigado = true;  rgbLedWrite(48, 0, 40, 0); servidor.send(200, "text/plain", "ligado");    Serial.println("LED ligado pelo navegador"); }
void desligar()       { ledLigado = false; rgbLedWrite(48, 0, 0, 0);  servidor.send(200, "text/plain", "desligado"); Serial.println("LED desligado pelo navegador"); }
void estado()         { servidor.send(200, "text/plain", ledLigado ? "ligado" : "desligado"); }

void setup() {
  Serial.begin(115200);
  delay(1000);
  rgbLedWrite(48, 0, 0, 0);
  Serial.print("Conectando em ");
  Serial.println(REDE);
  WiFi.begin(REDE, SENHA);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();
  Serial.println("Conectado!");
  Serial.print("Abra no navegador: http://");
  Serial.println(WiFi.localIP());

  servidor.on("/", mostrarPagina);
  servidor.on("/ligar", ligar);
  servidor.on("/desligar", desligar);
  servidor.on("/estado", estado);
  servidor.begin();
}

void loop() {
  servidor.handleClient();
}
