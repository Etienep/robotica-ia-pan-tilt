@echo off
REM Instala o abaplint (validador de sintaxe ABAP, gratuito, licenca MIT) SO nesta pasta.
REM Precisa do Node.js. Rode uma vez. O codigo ABAP nunca sai do PC.
cd /d "%~dp0"
where node >nul 2>nul || (echo Falta o Node.js: instale a versao LTS de https://nodejs.org e rode de novo. & pause & exit /b 1)
call npm install --prefix "%~dp0." --no-audit --no-fund @abaplint/cli@2.120.152
if exist "node_modules\@abaplint\cli\abaplint" (echo. & echo VALIDADOR INSTALADO.) else (echo. & echo NAO INSTALOU: veja o erro acima.)
pause
