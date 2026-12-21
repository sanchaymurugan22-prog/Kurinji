@echo off
title Kurinji train
cd /d "%~dp0"
set PYTHONUTF8=1
chcp 65001 >nul
echo.
echo Close the Kurinji window first.
"..\Tools\assist\Scripts\python.exe" train.py
echo.
pause
