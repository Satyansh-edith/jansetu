@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Run setup-windows.bat first.
  pause
  exit /b 1
)
echo Starting JanSetu. First run downloads models; please wait.
echo Open http://127.0.0.1:7860 when the server is ready.
.venv\Scripts\python.exe -m yojana_sahayak.cli --gradio
pause
