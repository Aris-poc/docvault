@echo off
rem DocVault - installation (Windows). Une seule commande : setup.cmd
rem Options : setup.cmd -Profil leger^|equilibre^|qualite   -NoStart   -Backend cuda^|vulkan^|cpu
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\setup.ps1" %*
if errorlevel 1 (
  echo.
  echo L'installation a echoue. Lisez le message ci-dessus, puis relancez setup.cmd.
  pause
  exit /b 1
)
