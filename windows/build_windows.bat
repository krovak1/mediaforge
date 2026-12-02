@echo off
REM ════════════════════════════════════════════════════════════════════════
REM  MediaForge – kompletní Windows build (exe + instalátor)
REM  Spouštět z této složky (windows\) na Windows s Pythonem 3.11+
REM ════════════════════════════════════════════════════════════════════════

where python >nul 2>nul
if errorlevel 1 (
    echo [CHYBA] Python neni v PATH. Nainstaluj Python 3.11+ a zkus to znovu.
    exit /b 1
)

echo === 1/3: instalace zavislosti ===
python -m pip install --upgrade pip
python -m pip install pyinstaller PyQt6 mutagen

if not exist ffmpeg_bin\ffmpeg.exe (
    echo === stahuji ffmpeg ===
    powershell -NoProfile -ExecutionPolicy Bypass -File fetch_ffmpeg.ps1
    if errorlevel 1 (
        echo [CHYBA] Stazeni ffmpeg selhalo.
        exit /b 1
    )
)

echo === 2/3: build exe pomoci PyInstaller (vcetne ffmpeg.exe/ffprobe.exe) ===
pyinstaller --noconfirm mediaforge.spec
if errorlevel 1 (
    echo [CHYBA] PyInstaller build selhal.
    exit /b 1
)

echo === 3/3: build instalatoru pomoci NSIS ===
where makensis >nul 2>nul
if errorlevel 1 (
    echo [UPOZORNENI] makensis neni v PATH - NSIS neni nainstalovan.
    echo Stahni z https://nsis.sourceforge.io a pridej do PATH, pak spust:
    echo   makensis installer.nsi
    exit /b 0
)
makensis installer.nsi

echo.
echo Hotovo! ffmpeg.exe + ffprobe.exe jsou zabalene uvnitr jedineho .exe,
echo pri prvnim spusteni se tedy nic nestahuje (start appky bude o par
echo vterin pomalejsi - rozbaluje se pri kazdem spusteni do docasne slozky).
echo   Prenosna verze (jeden soubor):  windows\dist\MediaForge.exe
echo   Instalator:                     windows\MediaForge-Setup-1.3.exe
pause
