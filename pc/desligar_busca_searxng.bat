@echo off
cd /d "%~dp0searxng"
docker compose down
echo SearXNG desligado. O robo vai usar a busca reserva (DuckDuckGo).
pause
