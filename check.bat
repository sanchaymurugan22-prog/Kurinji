@echo off
title Kurinji check
cd /d "%~dp0"
set PYTHONUTF8=1
chcp 65001 >nul
echo Checking every part of Kurinji with the real models. This takes about 5 to 10 minutes.
echo Close the Kurinji window first, because both need the graphics card.
echo.
"..\Tools\assist\Scripts\python.exe" check.py
echo.
pause
