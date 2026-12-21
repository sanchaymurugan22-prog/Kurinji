@echo off
title Kurinji get_data
cd /d "%~dp0"
set PYTHONUTF8=1
chcp 65001 >nul
echo.
echo Close the Kurinji window first.
"..\Tools\assist\Scripts\python.exe" get_data.py
echo.
pause
