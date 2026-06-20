@echo off
cd /d "%~dp0\.."
echo ========================================
echo  PUBLICAR DESCARTE WEB NO GITHUB
echo ========================================
if "%~1"=="" (
  echo Uso: scripts\publicar_github.bat https://github.com/SEU-USUARIO/SEU-REPOSITORIO.git
  exit /b 1
)
git init
git add .
git commit -m "Descarte Web Enterprise Full GitHub"
git branch -M main
git remote remove origin 2>nul
git remote add origin %~1
git push -u origin main
