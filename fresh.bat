@echo off
title Kurinji fresh test
cd /d "%~dp0"
set PYTHONUTF8=1
chcp 65001 >nul
echo.
echo Close the Kurinji window first.
"..\Tools\assist\Scripts\python.exe" get_data.py fresh
echo.
pause
