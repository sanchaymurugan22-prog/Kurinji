@echo off
title Kurinji
cd /d "%~dp0"
set PYTHONUTF8=1
set "PY=..\Tools\assist\Scripts\python.exe"
if not exist "%PY%" (
  echo Python was not found in Tools\assist. Check that this folder is inside "Ooty Hacks".
  pause
  exit /b 1
)
echo Starting Kurinji. Your browser opens in a few seconds.
echo Keep this window open. Close it to stop Kurinji.
start "" /min cmd /c "timeout /t 4 /nobreak >nul & start http://localhost:8000"
"%PY%" -m backend.app %*
echo.
echo Kurinji stopped. If you did not close it, send a photo of this window to Claude.
pause
