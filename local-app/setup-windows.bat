@echo off
setlocal
cd /d "%~dp0"
py -3.11 -m venv .venv
if errorlevel 1 goto fail
.venv\Scripts\python.exe -m pip install --upgrade pip
if errorlevel 1 goto fail
.venv\Scripts\python.exe -m pip install -e ".[demo,mcp,cpu,mic]"
if errorlevel 1 goto fail
echo Setup complete. Run start-windows.bat next.
pause
exit /b 0
:fail
echo Setup failed. Read the error above and START-HERE.txt.
pause
exit /b 1
