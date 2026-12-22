// Teste 19 - O ROBO OUVE: "Hey Jarvis, ..." (igual ao teste 17 + microfone INMP441)
// A placa percebe quando alguem fala (acima do barulho do ambiente), grava a frase e manda o audio
// para a ponte do PC. La o Whisper transforma em texto; se comecar com "Hey Jarvis", o cerebro responde.
// Microfone: VDD->3V3, GND->GND, L/R->GND, SCK/WS/SD nos pinos do [MICROFONE] (15, 16, 17).
// Todos os ajustes do ouvido ficam no [MICROFONE] do ajustes_robo.txt (sem upload).
//
// (do teste 17) PLACA SIMPLES: "boca, ouvido e pescoco". Todo o cerebro fica no PC (ponte).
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
#include <ESP_I2S.h>      // microfone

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

// ---- Ouvido (microfone INMP441). Ajustes do [MICROFONE] no PC ----
I2SClass mic;
bool micLigado = false;
int  micSCK = -1, micWS = -1, micSD = -1, micGanho = 4, micSilencioMs = 900, micMaxSeg = 12, micMinMs = 400;
float micSensib = 3.0;
const int TAXA = 16000;
int16_t* gravacao = NULL;        // fica na PSRAM
float ruido = 0;                 // barulho de fundo medido sem parar (chuva, ventilador...)
unsigned long ouvirDepoisDe = 0; // nao escuta logo depois de falar (para nao ouvir a propria voz)

float lerDecimal(const String& texto, const char* chave, float padrao) {
  String t = String("\n") + texto + "\n";
  int i = t.indexOf(String("\n") + chave + "=");
  if (i < 0) return padrao;
  int ini = i + strlen(chave) + 2, fim = t.indexOf('\n', ini);
  String v = t.substring(ini, fim); v.trim(); v.replace(",", ".");
  return v.length() ? v.toFloat() : padrao;
}

void carregarMicrofone() {
  String t = textoDoPC("/ajustes_microfone");
  if (t.length() == 0) { Serial.println("(ouvido: sem ajustes do [MICROFONE] no PC)"); return; }
  int sck = (int)lerDecimal(t, "PINO_SCK", -1), ws = (int)lerDecimal(t, "PINO_WS", -1), sd = (int)lerDecimal(t, "PINO_SD", -1);
  micGanho = (int)lerDecimal(t, "GANHO", 4);
  micSensib = lerDecimal(t, "SENSIBILIDADE", 3.0);
  micSilencioMs = (int)lerDecimal(t, "SILENCIO_FIM_MS", 900);
  micMaxSeg = (int)lerDecimal(t, "MAX_FALA_SEG", 12);
  micMinMs = (int)lerDecimal(t, "MIN_FALA_MS", 400);
  if (micLigado && (sck != micSCK || ws != micWS || sd != micSD))
    Serial.println("(ouvido: os pinos mudaram no PC: aperte RST para usar os novos)");
  if (micLigado || sck < 0 || ws < 0 || sd < 0) return;
  micSCK = sck; micWS = ws; micSD = sd;
  if (!gravacao) gravacao = (int16_t*)ps_malloc((size_t)30 * TAXA * 2);   // ate 30 s
  mic.setPins(micSCK, micWS, -1, micSD);
  // com o L/R no GND, o INMP441 fala no canal que esta placa chama de DIREITO (teste 18)
  micLigado = gravacao && mic.begin(I2S_MODE_STD, TAXA, I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_RIGHT);
  Serial.println(micLigado ? "(ouvido ligado: diga \"Hey Jarvis\" e a pergunta)" : "(ouvido: nao consegui ligar o microfone)");
}

// le 20 ms do microfone (320 amostras), converte para 16 bits e devolve o volume (RMS)
float lerBloco(int16_t* destino) {
  static int32_t bruto[320];
  size_t lidos = mic.readBytes((char*)bruto, sizeof(bruto));
  int n = lidos / 4;
  double soma = 0;
  for (int i = 0; i < n; i++) {
    int32_t v = (bruto[i] >> 16) * micGanho;
    v = constrain(v, -32767, 32767);
    if (destino) destino[i] = (int16_t)v;
    soma += (double)v * v;
  }
  return n ? sqrt(soma / n) : 0;
}

void limparMicrofone() {               // joga fora o audio acumulado (ex.: a voz do proprio robo)
  for (int i = 0; i < 15; i++) lerBloco(NULL);
}

// Espera alguem falar; grava ate a pessoa parar. Devolve o numero de amostras (0 = nada).
int escutar() {
  int16_t bloco[320];
  float v = lerBloco(bloco);
  if (ruido == 0) ruido = v;
  if (v < ruido * micSensib || v < 150) {             // silencio: vai aprendendo o barulho de fundo
    ruido = ruido * 0.98 + v * 0.02;
    return 0;
  }
  // comecou uma fala!
  Serial.println("(ouvindo...)");
  int limite = micMaxSeg * TAXA, n = 0;
  memcpy(gravacao, bloco, sizeof(bloco)); n = 320;
  unsigned long ultimaVoz = millis();
  while (n + 320 <= limite) {
    float x = lerBloco(gravacao + n);
    n += 320;
    if (x >= ruido * micSensib * 0.7) ultimaVoz = millis();
    if (millis() - ultimaVoz > (unsigned long)micSilencioMs) break;
  }
  if (n * 1000L / TAXA < micMinMs + micSilencioMs) { Serial.println("(barulho curto: ignorado)"); return 0; }
  return n;
}

// Manda a gravacao (WAV) para a ponte. Devolve o "job" da conversa ou "" se foi ignorada.
String enviarAudio(int amostras) {
  static uint8_t cab[44];
  uint32_t dados = amostras * 2, total = dados + 36;
  memcpy(cab, "RIFF", 4); memcpy(cab + 4, &total, 4); memcpy(cab + 8, "WAVEfmt ", 8);
  uint32_t v32 = 16; memcpy(cab + 16, &v32, 4);
  uint16_t v16 = 1; memcpy(cab + 20, &v16, 2); memcpy(cab + 22, &v16, 2);
  v32 = TAXA; memcpy(cab + 24, &v32, 4); v32 = TAXA * 2; memcpy(cab + 28, &v32, 4);
  v16 = 2; memcpy(cab + 32, &v16, 2); v16 = 16; memcpy(cab + 34, &v16, 2);
  memcpy(cab + 36, "data", 4); memcpy(cab + 40, &dados, 4);
  uint8_t* wav = (uint8_t*)ps_malloc(44 + dados);
  if (!wav) return "";
  memcpy(wav, cab, 44); memcpy(wav + 44, gravacao, dados);
  HTTPClient http; http.setTimeout(60000);
  http.begin(String("http://") + IP_DO_PC + ":5005/ouvir");
  http.addHeader("Content-Type", "audio/wav");
  int c = http.POST(wav, 44 + dados);
  String r = (c == 200) ? http.getString() : "";
  http.end();
  free(wav);
  JsonDocument d;
  if (c != 200 || deserializeJson(d, r)) { Serial.println("(a ponte nao entendeu o audio)"); return ""; }
  String ouviu = (const char*)(d["ouviu"] | "");
  if (ouviu.length()) { Serial.print("Ouvi: "); Serial.println(ouviu); }
  if (d["aviso"].is<const char*>()) Serial.println((const char*)d["aviso"]);
  if (d["ignorar"] | false) { Serial.println("(sem \"Hey Jarvis\": ignorado)"); return ""; }
  return (const char*)(d["job"] | "");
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
void acompanhar(const String& job);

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
    if (c != 200 || deserializeJson(d, r)) { Serial.println("(a ponte nao respondeu: rode reiniciar_tudo.bat no PC)"); return; }
    job = (const char*)(d["job"] | "");
  }
  acompanhar(job);
}

void acompanhar(const String& job) {
  String base = String("http://") + IP_DO_PC + ":5005";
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
      String txt = (const char*)(p["texto"] | "");
      if (txt.length() == 0) falarSo("");             // so movimento da cabeca (pausa curta)
      else if (p["espera"] | false) { Serial.print("Robo (esperando): "); Serial.println(txt); falarSo(txt); }
      else falar(txt);
    }
  }
  moverSuave(CANAL_LADOS, posLados, ladosCentro);
  moverSuave(CANAL_CIMA, posCima, cimaCentro);
  ouvirDepoisDe = millis() + 700;                  // nao escuta o finzinho da propria voz
}

void conferirPC() {
  if (!servicoLigado(String("http://") + IP_DO_PC + ":5005/status")) procurarPC();
  Serial.println("----- Conferindo o PC -----");
  bool voz = servicoLigado(String("http://") + IP_DO_PC + ":5005/status");
  Serial.println(voz ? "Ponte (voz + cerebro): LIGADA" : "Ponte (voz + cerebro): DESLIGADA -> no PC: D:\\Ollama_Models\\robo\\reiniciar_tudo.bat");
  if (voz) Serial.println(textoDoPC("/estado"));
  Serial.println("---------------------------");
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("Teste 19 - o robo ouve: diga \"Hey Jarvis\" e a pergunta");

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
    carregarMicrofone();
    falar("Ola! Estou pronto para conversar.");
    ouvirDepoisDe = millis() + 1000;
  } else {
    Serial.println("(robo parado ate os ajustes ficarem completos)");
  }
  Serial.println("\nDigite sua pergunta e aperte Enter  (novo | bravo | educado | calibrar | status | config | wifi):");
  Serial.println("Ou FALE: \"Hey Jarvis, ...\"");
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
      if (carregarAjustes()) { mostrarAjustes(); carregarMicrofone(); Serial.println("(ajustes OK)"); }
      return;
    }
    if (WiFi.status() != WL_CONNECTED) { Serial.println("Sem Wi-Fi! Aperte RST."); return; }
    Serial.print("\nVoce: "); Serial.println(pergunta);
    conversar(pergunta);
    limparMicrofone();
    Serial.println("\nDigite outra pergunta (ou fale \"Hey Jarvis\"):");
    return;
  }
  // ---- ouvido: escuta o tempo todo quando o robo esta parado ----
  if (micLigado && ajustesOK && millis() > ouvirDepoisDe && WiFi.status() == WL_CONNECTED) {
    int n = escutar();
    if (n > 0) {
      String job = enviarAudio(n);
      if (job.length()) { acompanhar(job); Serial.println("\nFale \"Hey Jarvis\" ou digite:"); }
      limparMicrofone();
      ruido = 0;                                     // reaprende o barulho de fundo
    }
    return;
  }
  delay(1);
}
