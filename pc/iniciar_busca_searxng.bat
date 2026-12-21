@echo off
REM Liga a busca SearXNG do robo (precisa do Docker Desktop aberto).
cd /d "%~dp0searxng"
echo Ligando o SearXNG... (na 1a vez ele baixa uns 200 MB, pode demorar)
docker compose up -d
if errorlevel 1 (
  echo.
  echo NAO LIGOU. O Docker Desktop esta instalado e aberto?
  pause
  exit /b
)
echo Aguardando 10 segundos...
timeout /t 10 >nul
start "" "http://localhost:8888/search?q=teste+robo"
start "" "http://localhost:5005/buscar?q=previsao+do+tempo+sao+paulo"
echo Pronto! Abriram 2 abas: a do SearXNG e a da ponte do robo.
pause
