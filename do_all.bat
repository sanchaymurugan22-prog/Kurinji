@echo off
title Kurinji, all steps
cd /d "%~dp0"
set PYTHONUTF8=1
chcp 65001 >nul
set "PY=..\Tools\assist\Scripts\python.exe"
echo Close the Kurinji window first. Keep this window open, and keep the charger connected.
echo This takes about 20 to 25 minutes.
echo.
echo ===== STEP 1 of 3: check every part =====
"%PY%" check.py
echo.
echo ===== STEP 2 of 3: train our own sound model =====
"%PY%" train.py
echo.
echo ===== STEP 3 of 3: get real photos and sounds of Nilgiri animals =====
"%PY%" get_data.py
echo.
echo ALL STEPS ARE FINISHED.
pause
