// Teste 07 - A placa enxerga a camera ligada na entrada USB?
// So DETECTA a camera e mostra o nome dela. Ainda nao mostra imagem.
//
// Ligacao: camera na entrada USB-C "USB" (a do lado dos pinos 14 / 5Vin).
//          Cabo do computador na entrada "COM" (COM7), como sempre.
// Ferramentas: placa ESP32S3 Dev Module, porta COM7, USB Mode = Hardware CDC and JTAG.
// Monitor Serial: 115200.

#include "usb/usb_host.h"

static usb_host_client_handle_t cliente;
static volatile uint8_t novoEndereco = 0;
static volatile bool cameraSaiu = false;

// Chamado quando algo e ligado ou desligado na entrada USB
static void eventoUSB(const usb_host_client_event_msg_t *msg, void *arg) {
  if (msg->event == USB_HOST_CLIENT_EVENT_NEW_DEV) {
    novoEndereco = msg->new_dev.address;
  } else if (msg->event == USB_HOST_CLIENT_EVENT_DEV_GONE) {
    cameraSaiu = true;
  }
}

// Converte o nome que vem do aparelho (UTF-16) para texto simples
static void imprimirNome(const char *rotulo, const usb_str_desc_t *s) {
  Serial.print(rotulo);
  if (s == NULL) { Serial.println("(sem nome)"); return; }
  int n = (s->bLength - 2) / 2;
  for (int i = 0; i < n; i++) {
    uint16_t c = s->wData[i];
    Serial.print(c < 128 ? (char)c : '?');
  }
  Serial.println();
}

static void mostrarAparelho(uint8_t endereco) {
  usb_device_handle_t aparelho;
  if (usb_host_device_open(cliente, endereco, &aparelho) != ESP_OK) {
    Serial.println("Achei um aparelho, mas nao consegui abrir.");
    return;
  }

  const usb_device_desc_t *d;
  usb_host_get_device_descriptor(aparelho, &d);
  usb_device_info_t info;
  usb_host_device_info(aparelho, &info);

  Serial.println();
  Serial.println("=== APARELHO USB ENCONTRADO ===");
  imprimirNome("Fabricante: ", info.str_desc_manufacturer);
  imprimirNome("Produto:    ", info.str_desc_product);
  Serial.printf("Codigo (VID:PID): %04X:%04X\n", d->idVendor, d->idProduct);
  Serial.printf("Velocidade: %s\n", info.speed == USB_SPEED_FULL ? "Full speed (12 Mbit/s)" : "Low speed");

  // Procura dentro da configuracao as partes de VIDEO (classe 0x0E) e AUDIO (0x01)
  const usb_config_desc_t *cfg;
  int video = 0, audio = 0;
  if (usb_host_get_active_config_descriptor(aparelho, &cfg) == ESP_OK) {
    const uint8_t *p = (const uint8_t *)cfg;
    int total = cfg->wTotalLength;
    int pos = 0;
    while (pos + 1 < total && p[pos] > 0) {
      if (p[pos + 1] == 0x04 && p[pos + 3] == 0) {   // interface (sem alternativas)
        if (p[pos + 5] == 0x0E) video++;
        if (p[pos + 5] == 0x01) audio++;
      }
      pos += p[pos];
    }
  }
  Serial.printf("Partes de video: %d   Partes de audio (microfone): %d\n", video, audio);
  if (video > 0) Serial.println(">>> E UMA CAMERA (UVC). A placa enxerga a camera! <<<");
  else           Serial.println("Nao parece ser uma camera.");
  Serial.println("===============================");

  usb_host_device_close(cliente, aparelho);
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println();
  Serial.println("Teste 07 - procurando camera na entrada USB...");

  usb_host_config_t config = {};
  config.skip_phy_setup = false;
  config.intr_flags = ESP_INTR_FLAG_LEVEL1;
  esp_err_t e = usb_host_install(&config);
  if (e != ESP_OK) {
    Serial.printf("Erro ao ligar o modo USB host: %s\n", esp_err_to_name(e));
    return;
  }

  usb_host_client_config_t cc = {};
  cc.is_synchronous = false;
  cc.max_num_event_msg = 5;
  cc.async.client_event_callback = eventoUSB;
  cc.async.callback_arg = NULL;
  e = usb_host_client_register(&cc, &cliente);
  if (e != ESP_OK) {
    Serial.printf("Erro ao registrar: %s\n", esp_err_to_name(e));
    return;
  }
  Serial.println("Pronto. Se nada aparecer em 10 segundos, tire e recoloque a camera.");
}

void loop() {
  uint32_t avisos;
  usb_host_lib_handle_events(1, &avisos);
  usb_host_client_handle_events(cliente, 1);

  if (novoEndereco != 0) {
    uint8_t end = novoEndereco;
    novoEndereco = 0;
    mostrarAparelho(end);
  }
  if (cameraSaiu) {
    cameraSaiu = false;
    Serial.println("A camera foi desligada da entrada USB.");
  }

  static unsigned long ultimo = 0;
  if (millis() - ultimo > 10000) {
    ultimo = millis();
    Serial.println("... esperando (camera ligada na entrada USB? luz da camera acesa?)");
  }
}
