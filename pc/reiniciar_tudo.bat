@echo off
REM ================================================================================
REM  REINICIAR TUDO DO ROBO (ponte de voz + cerebro, busca SearXNG, servidor do LM Studio)
REM  - Dois cliques: reinicia tudo e mostra se esta tudo certo.
REM  - Tambem deixa o INICIO AUTOMATICO ligado: quando o Windows liga, este mesmo arquivo
REM    roda sozinho em modo "silencioso" (sem janela e sem perguntar nada).
REM  Para desligar tudo e o inicio automatico: desligar_tudo.bat
REM ================================================================================
cd /d "%~dp0"
set "MODO=%~1"
set "INICIO=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
if /i not "%MODO%"=="silencioso" title Reiniciar tudo do robo

REM 1) Desliga a ponte antiga (so ela: nao mexe em outros programas Python)
curl -s http://localhost:5005/desligar >nul 2>nul
timeout /t 1 >nul
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*ponte_voz.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" >nul 2>nul

REM 2) Inicio automatico: o Windows roda este arquivo em modo silencioso ao ligar
del "%INICIO%\robo_ponte_voz.vbs" >nul 2>nul
(
echo Set sh = CreateObject("WScript.Shell"^)
echo sh.Run "cmd /c ""%~dp0reiniciar_tudo.bat"" silencioso", 0, False
) > "%INICIO%\robo_inicio.vbs"

REM 3) Busca SearXNG (se o Docker estiver instalado). Ao ligar o PC o Docker demora: o SearXNG
REM    tambem liga sozinho quando o Docker termina de abrir (restart: unless-stopped).
where docker >nul 2>nul && (
  pushd "%~dp0searxng"
  docker compose up -d >nul 2>nul
  popd
)

REM 4) Servidor do LM Studio (se o comando "lms" estiver instalado)
where lms >nul 2>nul && lms server start >nul 2>nul

REM    Audio do Telegram: instala o conversor de MP3 (lameenc) se ainda nao tiver
python -c "import lameenc" >nul 2>nul || python -m pip install --quiet lameenc >nul 2>nul
REM    Ouvido do robo: instala o Whisper (reconhecimento de voz local) se ainda nao tiver. 1a vez demora.
python -c "import faster_whisper" >nul 2>nul || python -m pip install --quiet faster-whisper >nul 2>nul

REM 5) Liga a ponte escondida (sem janela)
start "" pythonw "%~dp0ponte_voz.py"

if /i "%MODO%"=="silencioso" exit /b

REM 6) Mostra como ficou
echo Aguardando tudo ligar...
timeout /t 4 >nul
echo.
echo ===================== ESTADO DO ROBO =====================
echo [Ponte de voz]
curl -s http://localhost:5005/status || echo DESLIGADA - veja o arquivo ponte_voz.log
echo.
echo.
echo [Cerebro]
curl -s http://localhost:5005/estado
echo.
echo.
echo [Ajustes - ajustes_robo.txt e personalidades.txt]
curl -s http://localhost:5005/verificar
echo.
echo.
echo [Busca SearXNG]
curl -s -o nul -w "codigo %%{http_code} (200 = ligada)" http://localhost:8888 || echo desligada - o robo usa o DuckDuckGo
echo.
echo ==========================================================
echo Inicio automatico: LIGADO (para desligar tudo: desligar_tudo.bat)
echo.
pause
