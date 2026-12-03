@echo off
(
  cd /d "%~dp0"
  if "%~1"=="" goto :noarg
  powershell -NoProfile -ExecutionPolicy Bypass -File "tools\update.ps1" -Zip "%~1"
  pause
  exit /b 0
  :noarg
  echo Glisse le zip de la nouvelle version sur ce fichier.
  pause
  exit /b 1
)
