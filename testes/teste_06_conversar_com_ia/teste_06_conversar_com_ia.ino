// Teste 06 - A placa conversa com a IA (Claude) pela internet
// Data: 11/12/2026 - Resultado: (aguardando a chave de API)
// Troque a senha do Wi-Fi e a chave de API antes de gravar.
// NUNCA envie a chave de API para o GitHub nem mostre em fotos: ela gasta creditos da sua conta.
//
// Como usar: grave, abra o Serial Monitor (115200), escreva uma pergunta
// na caixa de cima e aperte Enter. A resposta aparece embaixo.

#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>

const char* REDE    = "Etienestarlink2g";
const char* SENHA   = "COLOQUE_SUA_SENHA_AQUI";
const char* API_KEY = "COLOQUE_SUA_CHAVE_DE_API_AQUI";   // comeca com sk-ant-
const char* MODELO  = "claude-haiku-5-5";                // modelo rapido e barato

// Prepara um texto para ir dentro do JSON (escapa aspas, barras e quebras de linha)
String escaparJson(const String& s) {
  String r;
  for (size_t i = 0; i < s.length(); i++) {
    char c = s[i];
    if (c == '"') r += "\\\"";
    else if (c == '\\') r += "\\\\";
    else if (c == '\n') r += "\\n";
    else if (c == '\r') continue;
    else r += c;
  }
  return r;
}

// Pega o texto da resposta: o que vem depois de "text":" ate a aspa que fecha
String extrairTexto(const String& json) {
  int i = json.indexOf("\"text\":\"");
  if (i < 0) return "";
  i += 8;
  String r;
  while (i < (int)json.length()) {
    char c = json[i];
    if (c == '\\' && i + 1 < (int)json.length()) {
      char n = json[i + 1];
      if (n == 'n') r += '\n';
      else if (n == 't') r += ' ';
      else if (n == 'u' && i + 5 < (int)json.length()) {   // caracteres especiais
        long cp = strtol(json.substring(i + 2, i + 6).c_str(), NULL, 16);
        if (cp < 0x80) r += (char)cp;
        else if (cp < 0x800) { r += (char)(0xC0 | (cp >> 6)); r += (char)(0x80 | (cp & 0x3F)); }
        else { r += (char)(0xE0 | (cp >> 12)); r += (char)(0x80 | ((cp >> 6) & 0x3F)); r += (char)(0x80 | (cp & 0x3F)); }
        i += 6;
        continue;
      }
      else r += n;
      i += 2;
      continue;
    }
    if (c == '"') break;
    r += c;
    i++;
  }
  return r;
}

String perguntarIA(const String& pergunta) {
  WiFiClientSecure cliente;
  cliente.setInsecure();   // teste: nao confere o certificado do site
  HTTPClient http;
  http.setTimeout(30000);
  if (!http.begin(cliente, "https://api.anthropic.com/v1/messages")) return "Erro: nao abriu a conexao.";
  http.addHeader("content-type", "application/json");
  http.addHeader("x-api-key", API_KEY);
  http.addHeader("anthropic-version", "2023-06-01");

  String corpo = String("{\"model\":\"") + MODELO + "\",\"max_tokens\":300,"
    "\"system\":\"Voce e o cerebro de um pequeno robo feito com uma placa ESP32-S3. "
    "Responda sempre em portugues do Brasil, de forma curta e simpatica (no maximo 3 frases).\","
    "\"messages\":[{\"role\":\"user\",\"content\":\"" + escaparJson(pergunta) + "\"}]}";

  int codigo = http.POST(corpo);
  String resposta = http.getString();
  http.end();

  if (codigo != 200) {
    return "Erro " + String(codigo) + ": " + resposta.substring(0, 300);
  }
  String texto = extrairTexto(resposta);
  if (texto.length() == 0) texto = "Resposta vazia: " + resposta.substring(0, 300);
  return texto;
}

void setup() {
  Serial.begin(115200);
  delay(1000);
  Serial.print("Conectando em ");
  Serial.println(REDE);
  WiFi.begin(REDE, SENHA);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();
  Serial.println("Conectado! Escreva uma pergunta na caixa do Serial Monitor e aperte Enter.");
}

void loop() {
  if (Serial.available()) {
    String pergunta = Serial.readStringUntil('\n');
    pergunta.trim();
    if (pergunta.length() == 0) return;
    Serial.println();
    Serial.print("Voce: ");
    Serial.println(pergunta);
    Serial.println("Pensando...");
    String resposta = perguntarIA(pergunta);
    Serial.print("Robo: ");
    Serial.println(resposta);
    Serial.println("----");
  }
}
