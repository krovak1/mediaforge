@echo off
REM Nahrani na GitHub + build. Pouziti: "nahraj na git.bat" [repo] [private|public]
REM Funguje pro nove i existujici repo. Vyzaduje git a gh (gh auth login).
cd /d "%~dp0"
set REPO=%1
if "%REPO%"=="" set REPO=mediaforge
set VIS=%2
if "%VIS%"=="" set VIS=private
for /f "tokens=2 delims=^"" %%a in ('findstr /b "APP_VERSION" src\mediaforge.py') do set VER=%%a
for /f %%u in ('gh api user --jq .login') do set GHU=%%u

if not exist .git git init -b main
gh repo view %GHU%/%REPO% >nul 2>&1
if %errorlevel%==0 (
    git remote get-url origin >nul 2>&1 || git remote add origin https://github.com/%GHU%/%REPO%.git
    git fetch origin
    git reset origin/main -q
    git add .
    git commit -m "MediaForge %VER%"
    git push -u origin main
) else (
    git add .
    git commit -m "MediaForge %VER%"
    gh repo create %REPO% --%VIS% --source=. --remote=origin --push
)
git tag -f v%VER%
git push -f origin v%VER%
pause
