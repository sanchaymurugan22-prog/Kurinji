@echo off
title Kurinji on the internet
cd /d "%~dp0"
set PYTHONUTF8=1
set "PY=..\Tools\assist\Scripts\python.exe"
if not exist "%PY%" (echo Python was not found in Tools\assist. & pause & exit /b 1)

echo [1 of 3] Sending the code to GitHub
call github.bat auto || exit /b 1

echo.
echo [2 of 3] Packing your findings and keys into one private file
"%PY%" pack.py || (pause & exit /b 1)

echo.
echo [3 of 3] Opening Google Cloud Shell in your browser
echo rm -rf Kurinji; git clone -q https://github.com/sanchaymurugan22-prog/Kurinji; bash Kurinji/cloud/setup.sh| clip
start "" "https://shell.cloud.google.com/?project=kurinji-india&show=terminal"
echo.
echo  Now do this in the browser:
echo   1. Check at the top right that it is the Google account of the Kurinji project.
echo   2. Click the three dots at the top right of the black window, then Upload.
echo      Choose kurinji-private.zip from Downloads, and wait until it is finished.
echo   3. Click in the black window, press Ctrl+V, then Enter. The line is already copied.
echo      If it did not paste, type this:
echo.
echo      rm -rf Kurinji; git clone -q https://github.com/sanchaymurugan22-prog/Kurinji; bash Kurinji/cloud/setup.sh
echo.
echo  kurinji-private.zip has your secret keys. Do not share it. Delete it from Downloads when the website works.
echo.
pause
