@echo off
title Kurinji and Adaption
cd /d "%~dp0"
set PYTHONUTF8=1
chcp 65001 >nul
set "PY=..\Tools\assist\Scripts\python.exe"
echo Installing the Adaption tool. This is needed only once.
"%PY%" -m pip install -q --disable-pip-version-check adaption==0.21.0
echo.
"%PY%" -m trainer.run
echo.
pause
