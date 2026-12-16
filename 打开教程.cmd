@echo off
setlocal
cd /d "%~dp0"
where.exe node.exe >nul 2>&1
if errorlevel 1 (
  echo Install Node.js to open this guide.
  pause
  exit /b 1
)
powershell.exe -NoProfile -Command "Start-Process -WindowStyle Hidden -FilePath 'node.exe' -ArgumentList 'scripts/serve.mjs','--open' -WorkingDirectory (Get-Location).Path"
