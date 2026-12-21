@echo off
title Ativar inicio automatico da ponte do robo
cd /d "%~dp0"
set "INICIO=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
echo Desligando a ponte antiga (se estiver ligada)...
curl -s http://localhost:5005/desligar >nul 2>nul
timeout /t 1 >nul
taskkill /f /im pythonw.exe >nul 2>nul
(
echo Set sh = CreateObject("WScript.Shell"^)
echo sh.CurrentDirectory = "%~dp0"
echo sh.Run "pythonw ""%~dp0ponte_voz.py""", 0, False
) > "%INICIO%\robo_ponte_voz.vbs"
echo.
echo Pronto! A ponte vai ligar sozinha sempre que o Windows iniciar, a partir desta pasta:
echo %~dp0
echo Ligando agora...
wscript "%INICIO%\robo_ponte_voz.vbs"
timeout /t 2 >nul
start "" http://localhost:5005/status
pause
