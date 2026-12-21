@echo off
rem DocVault - demarrage (Windows). Le lien a ouvrir s'affiche dans cette fenetre.
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo DocVault n'est pas encore installe. Lancez d'abord setup.cmd
  pause
  exit /b 1
)
set PYTHONUTF8=1
".venv\Scripts\python.exe" -m docvault %*
pause
