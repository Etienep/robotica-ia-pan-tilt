@echo off
title Desativar inicio automatico da ponte de voz
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\robo_ponte_voz.vbs" 2>nul
echo Inicio automatico desativado. (A ponte que ja esta ligada continua ate reiniciar o PC.)
pause
