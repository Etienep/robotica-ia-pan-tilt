@echo off
title Reiniciar ponte de voz
cd /d "%~dp0"
curl -s http://localhost:5005/desligar >nul 2>nul
timeout /t 1 >nul
taskkill /f /im pythonw.exe >nul 2>nul
timeout /t 1 >nul
wscript "%~dp0iniciar_voz_escondido.vbs"
timeout /t 2 >nul
echo Ponte de voz reiniciada.
start "" http://localhost:5005/status
pause
