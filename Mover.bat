@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv
  if errorlevel 1 goto erro
)

".venv\Scripts\python.exe" -c "import playwright, dotenv, numpy, pandas, openpyxl, oracledb, filelock" >nul 2>nul
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto erro
)

".venv\Scripts\python.exe" -m playwright install chromium
if errorlevel 1 goto erro

".venv\Scripts\python.exe" -m automacao_sitef.pipeline 1
exit /b %ERRORLEVEL%

:erro
echo Falha ao preparar o ambiente Playwright.
exit /b 1
