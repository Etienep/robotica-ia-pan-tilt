# Robótica com IA: cabeça pan-tilt com ESP32-S3

Projeto de uma "cabeça" robótica que gira e inclina (suporte pan-tilt com 2 micro servos SG90), controlada por uma placa **ESP32-S3**, com telinha OLED e câmera USB, para depois conversar com uma IA.

## Onde está cada coisa

| Pasta | O que tem |
|---|---|
| [`manual/`](manual/) | Manual ilustrado com desenho 3D animado (abra `manual/index.html` no navegador). Fotos das peças reais em `manual/img/`. |
| [`testes/`](testes/) | Um programa do Arduino IDE para cada teste, na ordem em que foram feitos, e o diário (`DIARIO.txt`). |

## Configuração usada no Arduino IDE

- Arduino IDE 2.3.4 + pacote **esp32 by Espressif Systems 3.3.12**
- Board: **ESP32S3 Dev Module** · Port: **COM7** · Flash Size: **16MB** · PSRAM: **OPI PSRAM**
- Serial Monitor: **115200 baud**

### Entradas USB-C da placa (ela não tem as letras impressas)

- **COM** (gravar programas): ao lado dos pinos 19 e 20 e do chip quadradinho. No Windows: `USB-Enhanced-SERIAL CH343 (COM7)`.
- **USB** (câmera, no futuro): ao lado dos pinos 14 e 5Vin. No Windows: `Dispositivo Serial USB (COM6)`, VID_303A.

## Diário de testes

| Nº | Teste | Data | Resultado |
|---|---|---|---|
| 01 | [Placa conversa com o computador](testes/teste_01_placa/teste_01_placa.ino) | 11/12/2026 | ✅ ESP32-S3, 8 MB de PSRAM, LED verde piscando |
| 02 | [Procurar redes Wi-Fi](testes/teste_02_wifi_redes/teste_02_wifi_redes.ino) | 11/12/2026 | ✅ 11 redes encontradas; rede 2.4 GHz de casa com sinal -73 |
| 03 | [Conectar no Wi-Fi](testes/teste_03_wifi_conectar/teste_03_wifi_conectar.ino) | 11/12/2026 | ✅ Conectou e recebeu um endereço na rede local |
| 04 | [LED pelo navegador (celular e computador)](testes/teste_04_wifi_led_celular/teste_04_wifi_led_celular.ino) | 11/12/2026 | ✅ Página com botões liga e desliga o LED da placa pelo Wi-Fi |
| 05 | [Girar a cabeça pelo celular](testes/teste_05_motor_celular/teste_05_motor_celular.ino) | 11/12/2026 | ⏳ Programa pronto; aguardando os jumpers para ligar o motor |
| 06 | [Placa conversa com a IA (Claude)](testes/teste_06_conversar_com_ia/teste_06_conversar_com_ia.ino) | 11/12/2026 | ⏳ Programa pronto; aguardando a chave de API |
| 07 | [A placa enxerga a câmera na entrada USB](testes/teste_07_camera_detectar/teste_07_camera_detectar.ino) | 14/12/2026 | ⚠️ Rodou, mas não detectou a câmera: falta energia na entrada USB (ponto de solda USB-OTG) |
| 05a | [Motor sem Wi-Fi](testes/teste_05a_motor_sem_wifi/teste_05a_motor_sem_wifi.ino) | 17/12/2026 | ⚠️ Motor antigo gira sem parar; comprados 4 SG90 de 180° |
| 05b | [Diagnóstico do motor](testes/teste_05b_motor_diagnostico/teste_05b_motor_diagnostico.ino) | 17/12/2026 | ⚠️ 2º motor só zumbe; aguardando motores novos |
| 05b ✔ | Motor novo 1 (gira para os lados), borne 14 | 19/12/2026 | ✅ Vai ao meio, um lado, outro lado e para |
| 05c | [Motor 2 (cima e baixo), borne 13](testes/teste_05c_motor2_cima_baixo/teste_05c_motor2_cima_baixo.ino) | 19/12/2026 | ✅ Funcionando |
| 08 | [Placa encontra a telinha OLED](testes/teste_08_telinha_procurar/teste_08_telinha_procurar.ino) | 18/12/2026 | ✅ Solda OK; telinha no endereço 0x3C |
| 09 | [Telinha: mensagem e olhos piscando](testes/teste_09_telinha_olhos/teste_09_telinha_olhos.ino) | 18/12/2026 | ⏳ Programa pronto (biblioteca Adafruit SSD1306) |
| 09b | [Diagnóstico da telinha](testes/teste_09b_telinha_diagnostico/teste_09b_telinha_diagnostico.ino) | 18/12/2026 | ⚠️ Acendeu uma vez e parou; suspeita de defeito na telinha |
| 10 | [PCA9685 com os 2 motores (canais 15 e 14)](testes/teste_10_pca9685_dois_motores/teste_10_pca9685_dois_motores.ino) | 19/12/2026 | ✅ Funcionando com a fonte 5V 3A |
| 10b | [PCA9685: todos os canais](testes/teste_10b_pca9685_todos_canais/teste_10b_pca9685_todos_canais.ino) | 19/12/2026 | ✅ Diagnóstico |
| 10c | [PCA9685: achar o canal](testes/teste_10c_pca9685_achar_canal/teste_10c_pca9685_achar_canal.ino) | 19/12/2026 | ✅ Canal 0 fica do lado do capacitor |
| 11 | [Som: bip e musiquinha (MAX98357A)](testes/teste_11_som_bip/teste_11_som_bip.ino) | 19/12/2026 | ✅ Funcionando |
| 12 | [Fala + cabeça + bip](testes/teste_12_fala_e_cabeca/teste_12_fala_e_cabeca.ino) | 19/12/2026 | ✅ Voz Google com efeito robótico |
| 13 | [Conversa com IA local (LM Studio)](testes/teste_13_conversa_lmstudio/teste_13_conversa_lmstudio.ino) | 20/12/2026 | ✅ Wi-Fi pelo celular (WiFiManager) |
| 14 | [Conversa 100% local + voz eSpeak](testes/teste_14_conversa_espeak/teste_14_conversa_espeak.ino) | 20/12/2026 | ✅ Sem thinking, com memória; ponte de voz em [pc/](pc/) |
| 15 | [Ajustes no PC (volume e cabeça sem upload)](testes/teste_15_ajustes_no_pc/teste_15_ajustes_no_pc.ino) | 21/12/2026 | 🔧 Preparado: [pc/ajustes_robo.txt](pc/ajustes_robo.txt) [SOM_E_CABECA]; confere parâmetros antes de executar |
| 16 | [Busca na internet (SearXNG + DuckDuckGo)](testes/teste_16_busca_internet/teste_16_busca_internet.ino) | 21/12/2026 | ✅ OK com o cérebro desligado (falta testar a IA pedindo busca): [pc/ajustes_robo.txt](pc/ajustes_robo.txt) [BUSCA]; chaves de API só no PC (`chaves_secretas.txt`) |
| 17 | [Placa simples: cérebro todo no PC](testes/teste_17_placa_simples/teste_17_placa_simples.ino) | 21/12/2026 | 🔧 Preparado: [pc/cerebro.py](pc/cerebro.py) — IA, busca, modo programador ABAP (código em partes) e leitura de código. Inteligência nova = sem upload |
| 18 | [Microfone INMP441 (I2S)](testes/teste_18_microfone/teste_18_microfone.ino) | 22/12/2026 | ✅ OK (som no canal direito): VDD→3V3, GND, L/R→GND, SCK→15, WS→16, SD→17 |
| 19 | [O robô ouve: "Hey Jarvis"](testes/teste_19_ouvido/teste_19_ouvido.ino) | 22/12/2026 | 🔧 Preparado: [pc/ouvido.py](pc/ouvido.py) (Whisper local) + tópico `[MICROFONE]` |
| 07b | [Conferir fios da câmera sem multímetro](testes/teste_07b_camera_fios/teste_07b_camera_fios.ino) | 18/12/2026 | ⚠️ Câmera não "aparece" nos bornes 19/20: sem energia ou emenda sem contato (fio esmaltado) |

> A senha do Wi-Fi e a chave de API **nunca** vão para este repositório. Nos arquivos elas aparecem como `COLOQUE_SUA_SENHA_AQUI` e `COLOQUE_SUA_CHAVE_DE_API_AQUI`.

## Situação da montagem

- ✅ Cabeça girando para os lados montada (1 servo).
- ✅ Placa ESP32-S3 testada, com Wi-Fi funcionando e controle pelo celular (LED).
- ⏳ Faltam: 2º servo SG90, jumpers macho-macho e fêmea-macho, solda dos pinos da telinha, cabo OTG curto (USB-C macho → USB-A fêmea) para a câmera, adaptador P4 para a fonte.
- 🔋 Bateria (opcional): power bank 2 A + cabo USB→P4 + adaptador P4 com borne, **ou** shield 18650 com saída 5V; regulador Mini560 5V fixo só se a bateria passar de 5 V; multímetro para medir antes de ligar.


## Rosto (máscara)

[3 jeitos de prender a máscara na cabeça, em 3D](manual/rosto_3_modelos.html): A · cruz de arame, B · plaquinha colada, C · arco de alumínio.


## Regra do projeto
Na placa (upload) fica só o que não tem alternativa: motores, som, Wi-Fi e a ligação com o PC.
Personalidade, frases, voz e ajustes ficam em arquivos na pasta [pc/](pc/) (no PC: `D:\Ollama_Models\robo`), editáveis sem upload.

Toda atualização desses arquivos é feita **sempre** em `D:\Ollama_Models\robo` (cópia aqui em [pc/](pc/)) e registrada em `HISTORICO_ATUALIZACOES.txt`.

**Arquivos de ajuste (21/12/2026):** tudo fica em [pc/ajustes_robo.txt](pc/ajustes_robo.txt) (tópicos `[VOZ]`, `[SOM_E_CABECA]`, `[IA]`, `[BUSCA]`, `[CONVERSA]`) e [pc/personalidades.txt](pc/personalidades.txt) (`[BRAVO]`, `[EDUCADO]`, `[PROGRAMACAO]` e as frases de espera). Chaves de API só no PC, em `chaves_secretas.txt`. Dispositivo novo ganha um tópico novo no `ajustes_robo.txt`.
Toda atualização de ajustes é feita **só** nesses dois arquivos: ajustar, criar tópicos novos ou mudar os existentes (nada de arquivos de ajuste separados).

**Dispositivos novos:** todo dispositivo adicionado (tela, câmera, sensores, luzes...) que tiver parâmetros fixos ganha um arquivo de ajustes em `D:\Ollama_Models\robo` (ex.: `ajustes_tela.txt`, no padrão de [ajustes_robo.txt](pc/ajustes_robo.txt)). Na placa fica só o código; os valores ficam no PC. Todo parâmetro é obrigatório e conferido antes de executar: se faltar, o robô avisa qual.


## Formato do robô
6 ideias em 3D (3 com LEGO, 3 com peças baratas): [manual/formato_robo_3d.html](manual/formato_robo_3d.html)
