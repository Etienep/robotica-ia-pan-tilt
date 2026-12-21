@echo off
REM ================================================================================
REM  DESLIGAR TUDO DO ROBO: ponte de voz + cerebro, busca SearXNG e o INICIO AUTOMATICO.
REM  (O LM Studio nao e fechado: ele e seu, use normalmente.)
REM  Para ligar de novo: reiniciar_tudo.bat
REM ================================================================================
title Desligar tudo do robo
cd /d "%~dp0"
curl -s http://localhost:5005/desligar >nul 2>nul
timeout /t 1 >nul
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*ponte_voz.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" >nul 2>nul
echo Ponte de voz: DESLIGADA
where docker >nul 2>nul && (
  pushd "%~dp0searxng"
  docker compose down >nul 2>nul
  popd
  echo Busca SearXNG: DESLIGADA
)
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\robo_inicio.vbs" >nul 2>nul
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\robo_ponte_voz.vbs" >nul 2>nul
echo Inicio automatico: DESLIGADO
echo.
echo Tudo desligado. Para ligar de novo: reiniciar_tudo.bat
pause
