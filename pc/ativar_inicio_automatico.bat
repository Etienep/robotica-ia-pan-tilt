@echo off
title Ativar inicio automatico da ponte de voz
set "INICIO=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
(
echo Set sh = CreateObject("WScript.Shell"^)
echo sh.CurrentDirectory = "%~dp0"
echo sh.Run "pythonw ""%~dp0ponte_voz.py""", 0, False
) > "%INICIO%\robo_ponte_voz.vbs"
echo.
echo Pronto! A ponte de voz vai ligar sozinha sempre que o Windows iniciar.
echo Ligando agora tambem...
wscript "%INICIO%\robo_ponte_voz.vbs"
echo Para conferir, abra no navegador: http://localhost:5005/status
pause
