@echo off
title Kurinji to GitHub
cd /d "%~dp0"
set "PY=..\Tools\assist\Scripts\python.exe"
where git >nul 2>nul || (echo Git was not found. Install it from git-scm.com & pause & exit /b 1)
if not exist ".git" (
  git init -q -b main
  git remote add origin https://github.com/sanchaymurugan22-prog/Kurinji.git
)
git config user.name >nul || git config user.name "Sanchay Murugan"
git config user.email >nul || git config user.email "sanchaymurugan22-prog@users.noreply.github.com"
git add -A
"%PY%" safe.py || (pause & exit /b 1)
git diff --cached --quiet && (echo Nothing new to save. & goto push)
set "MSG="
set /p "MSG=What changed? Type a few words, or just press Enter: "
if not defined MSG set "MSG=Update Kurinji"
git commit -q -m "%MSG%" || (pause & exit /b 1)
:push
echo Sending to GitHub. If a window opens, sign in to GitHub there.
git push -u origin main || (echo. & echo It did not work. Send a photo of this window to Claude. & pause & exit /b 1)
echo.
echo Done. Open https://github.com/sanchaymurugan22-prog/Kurinji
if "%1"=="" pause
exit /b 0
