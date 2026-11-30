@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv
  if errorlevel 1 goto erro
)

".venv\Scripts\python.exe" -c "import playwright, dotenv" >nul 2>nul
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto erro
)

".venv\Scripts\python.exe" -m playwright install chromium
if errorlevel 1 goto erro

".venv\Scripts\python.exe" "%~dp0app.py" 1
if errorlevel 1 pause
exit /b

:erro
echo Falha ao preparar o ambiente Playwright.
pause
exit /b 1
