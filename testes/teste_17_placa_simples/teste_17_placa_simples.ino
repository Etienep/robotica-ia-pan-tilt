// Teste 17 - PLACA SIMPLES: "boca, ouvido e pescoco". Todo o cerebro fica no PC (ponte).
// A placa so:  manda a pergunta para a ponte  ->  vai buscando o que falar  ->  fala e mexe a cabeca.
// A ponte (D:\Ollama_Models\robo\ponte_voz.py + cerebro.py) faz: IA, memoria, personalidades,
// busca na internet, modo programador ABAP (codigo em partes, salvo em arquivo) e leitura de codigo.
// => Funcoes novas de inteligencia (SAP, Telegram...) NAO precisam mais de upload.
//    Upload so quando entrar hardware novo na placa.
//
// Ajustes (sem upload), pasta D:\Ollama_Models\robo:
//   ajustes_som_e_cabeca.txt, voz_config.txt, ia_config.txt, ajustes_busca.txt, ajustes_conversa.txt,
//   personalidade_*.txt, frases_espera_*.txt
// Antes de cada pergunta o robo CONFERE se todos os parametros estao preenchidos (senao, mostra o que falta).
//
// Placa: OPI PSRAM, 16MB, "Huge APP". Monitor Serial: 115200 + "New Line".
// Comandos no Monitor Serial:
//   (na ponte)  novo = esquece a conversa | bravo / educado / abap = troca o modo
//   (na placa)  status = confere o PC | config = recarrega volume e cabeca | wifi = trocar de Wi-Fi

#include <WiFi.h>
#include <WiFiManager.h>
#include <WiFiUdp.h>
#include <Wire.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <Preferences.h>     // guarda o IP do PC
#include <Adafruit_PWMServoDriver.h>
#include "Audio.h"

// O robo ACHA o PC sozinho na rede (sem IP fixo)
String IP_DO_PC = "";

// Busca um texto na ponte do PC
String textoDoPC(const char* caminho) {
  HTTPClient http; http.setTimeout(4000);
  http.begin(String("http://") + IP_DO_PC + ":5005" + caminho);
  int c = http.GET();
  String t = (c == 200) ? http.getString() : "";
  http.end();
  return t;
}

// ---- Ajustes que vem do PC (ajustes_som_e_cabeca.txt). Nada fixo aqui! ----
int  cfgVolume, cfgEfeitoRobo, cfgFreqEfeito;
int  CANAL_LADOS = -1, CANAL_CIMA = -1;
int  ladosCentro, cimaCentro, ladosMin, ladosMax, cimaMin, cimaMax;
int  pensandoLados, pensandoCima, passoMotor, tempoPassoMs;
unsigned long ESPERA_FRASE_MS;
bool ajustesOK = false;   // so vira true quando TODOS os parametros vieram certinhos


// ---- Som ----
const int PINO_BCLK = 5, PINO_LRC = 6, PINO_DIN = 7;

void audio_process_i2s(int32_t* buf, int16_t palavras, bool* continuar) {
  *continuar = true;
  if (cfgEfeitoRobo != 1) return;
  static float fase = 0;
  const float passo = 2.0f * PI * cfgFreqEfeito / 48000.0f;
  for (int i = 0; i + 1 < palavras; i += 2) {
    float m = sinf(fase);
    buf[i] = (int32_t)(buf[i] * m);
    buf[i + 1] = (int32_t)(buf[i + 1] * m);
    fase += passo; if (fase > 2.0f * PI) fase -= 2.0f * PI;
  }
}

Adafruit_PWMServoDriver pca(0x40);
Audio audio;
int posLados = 90, posCima = 90;
Preferences memoria;

// Procura o PC na rede (a ponte responde na porta 5006). Devolve true se achou.
bool procurarPC() {
  WiFiUDP udp;
  udp.begin(5007);
  for (int tentativa = 0; tentativa < 4; tentativa++) {
    udp.beginPacket(WiFi.broadcastIP(), 5006);
    udp.print("ROBO_PROCURA");
    udp.endPacket();
    unsigned long t0 = millis();
    while (millis() - t0 < 700) {
      if (udp.parsePacket()) {
        char buf[16] = {0};
        udp.read(buf, sizeof(buf) - 1);
        if (String(buf).startsWith("ROBO_PC")) {
          String ip = udp.remoteIP().toString();
          udp.stop();
          if (ip != IP_DO_PC) { IP_DO_PC = ip; memoria.putString("ip_pc", ip); }
          Serial.print("PC encontrado na rede: "); Serial.println(IP_DO_PC);
          return true;
        }
      }
      delay(10);
    }
  }
  udp.stop();
  Serial.println("Nao achei o PC na rede (a ponte do robo esta ligada no PC?)");
  return false;
}

void escreverMotor(int canal, int graus) {
  if (canal < 0 || canal > 15) return;              // sem ajustes validos: nao mexe
  pca.writeMicroseconds(canal, map(graus, 0, 180, 500, 2400));
}

void moverSuave(int canal, int &atual, int destino) {
  if (!ajustesOK) return;
  while (atual != destino) {
    atual += (destino > atual) ? min(passoMotor, destino - atual) : -min(passoMotor, atual - destino);
    escreverMotor(canal, atual);
    delay(tempoPassoMs);
  }
}

// ---- Confere e carrega os ajustes do PC ----
// 1) a ponte confere os 3 arquivos (voz, robo, ia) e diz o que falta
// 2) a placa carrega o ajustes_som_e_cabeca.txt e confere de novo se recebeu tudo
bool lerNumero(const String& texto, const char* chave, int& destino, String& faltando) {
  String t = String("\n") + texto + "\n";
  int i = t.indexOf(String("\n") + chave + "=");
  if (i < 0) { faltando += String("   ajustes_som_e_cabeca.txt: falta preencher ") + chave + "\n"; return false; }
  int ini = i + strlen(chave) + 2, fim = t.indexOf('\n', ini);
  String v = t.substring(ini, fim); v.trim();
  if (v.length() == 0) { faltando += String("   ajustes_som_e_cabeca.txt: falta preencher ") + chave + "\n"; return false; }
  destino = v.toInt();
  return true;
}

bool carregarAjustes() {
  ajustesOK = false;
  HTTPClient http; http.setTimeout(4000);
  http.begin(String("http://") + IP_DO_PC + ":5005/verificar");
  int c = http.GET();
  String v = (c == 200) ? http.getString() : "";
  http.end();
  if (c != 200) {
    Serial.println("!! Nao consegui conferir os ajustes: a ponte do PC esta ligada e atualizada?");
    Serial.println("   No PC: D:\\Ollama_Models\\robo\\reiniciar_voz.bat");
    return false;
  }
  v.trim();
  if (v != "OK") {
    Serial.println("!! AJUSTES INCOMPLETOS - preencha no PC (pasta D:\\Ollama_Models\\robo) e salve:");
    int a = 0;
    while (a < (int)v.length()) {
      int n = v.indexOf('\n', a); if (n < 0) n = v.length();
      Serial.print("   - "); Serial.println(v.substring(a, n));
      a = n + 1;
    }
    Serial.println("   Depois e so perguntar de novo (ou digitar: config). Nao precisa de upload.");
    return false;
  }

  String t = textoDoPC("/ajustes_som_e_cabeca");
  String faltando = "";
  int espera = 0;
  lerNumero(t, "VOLUME", cfgVolume, faltando);
  lerNumero(t, "EFEITO_ROBO", cfgEfeitoRobo, faltando);
  lerNumero(t, "FREQ_EFEITO", cfgFreqEfeito, faltando);
  lerNumero(t, "CANAL_LADOS", CANAL_LADOS, faltando);
  lerNumero(t, "CANAL_CIMA", CANAL_CIMA, faltando);
  lerNumero(t, "LADOS_CENTRO", ladosCentro, faltando);
  lerNumero(t, "CIMA_CENTRO", cimaCentro, faltando);
  lerNumero(t, "LADOS_MIN", ladosMin, faltando);
  lerNumero(t, "LADOS_MAX", ladosMax, faltando);
  lerNumero(t, "CIMA_MIN", cimaMin, faltando);
  lerNumero(t, "CIMA_MAX", cimaMax, faltando);
  lerNumero(t, "PENSANDO_LADOS", pensandoLados, faltando);
  lerNumero(t, "PENSANDO_CIMA", pensandoCima, faltando);
  lerNumero(t, "PASSO_MOTOR", passoMotor, faltando);
  lerNumero(t, "TEMPO_PASSO_MS", tempoPassoMs, faltando);
  lerNumero(t, "ESPERA_FRASE_SEG", espera, faltando);
  if (faltando.length()) {
    Serial.println("!! AJUSTES INCOMPLETOS - preencha no PC e salve:");
    Serial.print(faltando);
    return false;
  }
  ESPERA_FRASE_MS = (unsigned long)espera * 1000UL;
  audio.setVolume(cfgVolume);
  ajustesOK = true;
  return true;
}

void mostrarAjustes() {
  Serial.printf("(ajustes do PC: volume %d | lados %d-%d centro %d | cima %d-%d centro %d | canais %d/%d)\n",
                cfgVolume, ladosMin, ladosMax, ladosCentro, cimaMin, cimaMax, cimaCentro, CANAL_LADOS, CANAL_CIMA);
}

void esperarSomAcabar(unsigned long limiteMs) {
  unsigned long t0 = millis();
  while (millis() - t0 < 300) { audio.loop(); delay(1); }
  while (audio.isRunning() && millis() - t0 < limiteMs) { audio.loop(); delay(1); }
}

// Transforma o texto em formato de endereco (espaco -> %20, acentos -> %C3%A1 ...)
String paraURL(const String& t) {
  String r; char h[4];
  for (unsigned int i = 0; i < t.length(); i++) {
    uint8_t c = t[i];
    if (isalnum(c) || c == '-' || c == '_' || c == '.' || c == '~') r += (char)c;
    else { snprintf(h, sizeof(h), "%%%02X", c); r += h; }
  }
  return r;
}

void falarSo(const String& frase) {
  String url = String("http://") + IP_DO_PC + ":5005/falar?texto=" + paraURL(frase);
  if (!audio.connecttohost(url.c_str())) Serial.println("(nao consegui falar: a ponte de voz esta ligada no PC?)");
  esperarSomAcabar(120000);
}

void falar(const String& frase) {
  Serial.print("Robo: "); Serial.println(frase);
  String url = String("http://") + IP_DO_PC + ":5005/falar?texto=" + paraURL(frase);
  if (!audio.connecttohost(url.c_str())) Serial.println("(nao consegui falar: a ponte de voz esta ligada no PC?)");
  esperarSomAcabar(120000);
}

// Confere se o cerebro (LM Studio) e a voz (ponte) estao ligados no PC
bool servicoLigado(const String& url) {
  HTTPClient http; http.setTimeout(3000);
  http.begin(url); int c = http.GET(); http.end();
  return c == 200;
}


// ---- A conversa: manda a pergunta e vai falando o que a ponte devolver ----
void conversar(const String& texto) {
  if (IP_DO_PC.length() == 0 || !servicoLigado(String("http://") + IP_DO_PC + ":5005/status")) procurarPC();
  if (!carregarAjustes()) return;                 // nada executa com ajuste faltando

  String base = String("http://") + IP_DO_PC + ":5005";
  String job;
  {
    HTTPClient http; http.setTimeout(8000);
    http.begin(base + "/conversar?texto=" + paraURL(texto));
    int c = http.GET();
    String r = (c == 200) ? http.getString() : "";
    http.end();
    JsonDocument d;
    if (c != 200 || deserializeJson(d, r)) { Serial.println("(a ponte nao respondeu: rode reiniciar_voz.bat no PC)"); return; }
    job = (const char*)(d["job"] | "");
  }

  bool pensando = false;
  unsigned long ultimoContato = millis();
  while (true) {
    HTTPClient http; http.setTimeout(8000);
    http.begin(base + "/proxima?job=" + job);
    int c = http.GET();
    String r = (c == 200) ? http.getString() : "";
    http.end();
    if (c != 200) {                                // ponte sumiu? espera um pouco (desiste em 2 min)
      if (millis() - ultimoContato > 120000) { Serial.println("(perdi a ponte do PC)"); break; }
      delay(500); continue;
    }
    ultimoContato = millis();
    JsonDocument p;
    if (deserializeJson(p, r)) { delay(300); continue; }
    String tipo = (const char*)(p["tipo"] | "");

    if (tipo == "fim") break;
    if (tipo == "pensando") {                      // a IA esta trabalhando: cabeca "pensando"
      if (!pensando) {
        moverSuave(CANAL_CIMA, posCima, pensandoCima);
        moverSuave(CANAL_LADOS, posLados, pensandoLados);
        pensando = true;
      }
      delay(300); continue;
    }
    if (tipo == "aviso") { Serial.println((const char*)(p["texto"] | "")); continue; }
    if (tipo == "fala") {
      if (!p["lados"].isNull()) { moverSuave(CANAL_LADOS, posLados, constrain((int)p["lados"], ladosMin, ladosMax)); pensando = false; }
      if (!p["cima"].isNull())  { moverSuave(CANAL_CIMA,  posCima,  constrain((int)p["cima"],  cimaMin,  cimaMax));  pensando = false; }
      if (p["espera"] | false) { Serial.print("Robo (esperando): "); Serial.println((const char*)(p["texto"] | "")); falarSo((const char*)(p["texto"] | "")); }
      else falar((const char*)(p["texto"] | ""));
    }
  }
  moverSuave(CANAL_LADOS, posLados, ladosCentro);
  moverSuave(CANAL_CIMA, posCima, cimaCentro);
}

void conferirPC() {
  if (!servicoLigado(String("http://") + IP_DO_PC + ":5005/status")) procurarPC();
  Serial.println("----- Conferindo o PC -----");
  bool voz = servicoLigado(String("http://") + IP_DO_PC + ":5005/status");
  Serial.println(voz ? "Ponte (voz + cerebro): LIGADA" : "Ponte (voz + cerebro): DESLIGADA -> no PC: D:\\Ollama_Models\\robo\\reiniciar_voz.bat");
  if (voz) Serial.println(textoDoPC("/estado"));
  Serial.println("---------------------------");
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("Teste 17 - placa simples: o cerebro todo fica no PC");

  memoria.begin("robo", false);
  IP_DO_PC = memoria.getString("ip_pc", "");

  Wire.begin(8, 9);
  pca.begin(); pca.setOscillatorFrequency(27000000); pca.setPWMFreq(50);
  // os motores so se mexem depois de ler os canais e posicoes no PC

  audio.setPinout(PINO_BCLK, PINO_LRC, PINO_DIN);
  audio.setVolume(0);       // mudo ate ler o VOLUME no PC

  WiFiManager wm;
  wm.setConfigPortalTimeout(300);
  Serial.println("Conectando no Wi-Fi... (se for a 1a vez, conecte o celular na rede 'Robo-Etiene')");
  if (!wm.autoConnect("Robo-Etiene")) { Serial.println("NAO conectou. Aperte RST."); return; }
  Serial.print("Conectado! IP do robo: "); Serial.println(WiFi.localIP());
  procurarPC();

  conferirPC();
  if (carregarAjustes()) {
    mostrarAjustes();
    posLados = ladosCentro; posCima = cimaCentro;
    escreverMotor(CANAL_LADOS, ladosCentro); escreverMotor(CANAL_CIMA, cimaCentro);
    falar("Ola! Estou pronto para conversar.");
  } else {
    Serial.println("(robo parado ate os ajustes ficarem completos)");
  }
  Serial.println("\nDigite sua pergunta e aperte Enter  (novo | bravo | educado | abap | status | config | wifi):");
}

void loop() {
  audio.loop();
  if (Serial.available()) {
    String pergunta = Serial.readStringUntil('\n');
    pergunta.trim();
    if (pergunta.length() == 0) return;
    if (pergunta == "wifi") { WiFiManager wm; wm.resetSettings(); delay(500); ESP.restart(); }
    if (pergunta == "status") { conferirPC(); return; }
    if (pergunta == "config") {
      if (carregarAjustes()) { mostrarAjustes(); Serial.println("(ajustes OK)"); }
      return;
    }
    if (WiFi.status() != WL_CONNECTED) { Serial.println("Sem Wi-Fi! Aperte RST."); return; }
    Serial.print("\nVoce: "); Serial.println(pergunta);
    conversar(pergunta);
    Serial.println("\nDigite outra pergunta:");
  }
  delay(1);
}
