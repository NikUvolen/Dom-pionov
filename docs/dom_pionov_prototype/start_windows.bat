@echo off
cd /d "%~dp0"
start "" python -m http.server 8765
timeout /t 1 >nul
start http://localhost:8765/index.html
