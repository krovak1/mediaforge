@echo off
REM Nahrani na GitHub (vyzaduje git a gh, gh auth login). Pouziti: "nahraj na git.bat" [repo] [private|public]
cd /d "%~dp0"
set REPO=%1
if "%REPO%"=="" set REPO=mediaforge
set VIS=%2
if "%VIS%"=="" set VIS=private
git init -b main
git add .
git commit -m "MediaForge 2.0"
gh repo create %REPO% --%VIS% --source=. --remote=origin --push
git tag v2.0
git push origin v2.0
pause
