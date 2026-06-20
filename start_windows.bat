@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
echo ========================================
echo  DESCARTE WEB ENTERPRISE FULL - START
echo ========================================

where py >nul 2>&1
if %errorlevel%==0 (
  set "PY=py -3"
) else (
  set "PY=python"
)

if not exist ".venv\Scripts\python.exe" (
  echo [INFO] Criando ambiente virtual...
  %PY% -m venv .venv
)

call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
pip install -r requirements.txt

if not exist data mkdir data
if not exist uploads mkdir uploads
if not exist LAUDOS_GOOGLE_DRIVE mkdir LAUDOS_GOOGLE_DRIVE
if not exist credentials mkdir credentials

echo [INFO] Iniciando servidor local...
start "" http://127.0.0.1:5000
python app.py
