# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec pro MediaForge (Windows) – ONEFILE
#
# Použití (na Windows, ve venv s nainstalovaným PyQt6 a pyinstaller):
#   pip install pyinstaller PyQt6 mutagen
#   pyinstaller mediaforge.spec
#
# Výstup: dist\MediaForge.exe  – jeden soubor, obsahuje i ffmpeg.exe/ffprobe.exe.
#
# POZN.: protože je ffmpeg zabalený uvnitř (2× ~155 MB), PyInstaller ho při
# KAŽDÉM spuštění rozbaluje do dočasné složky (%TEMP%\_MEIxxxxxx) – start appky
# tak bude o pár vteřin pomalejší než u varianty s volnými soubory vedle sebe.
# Pokud by to vadilo, řešením je nechat ffmpeg.exe/ffprobe.exe ležet jako
# samostatné soubory vedle MediaForge.exe (ne v "onefile" archivu) - dej vědět.

import sys
from pathlib import Path

block_cipher = None

# Cesty relativní ke složce, kde leží tento .spec soubor (windows/)
HERE = Path(SPECPATH)
SRC  = HERE.parent / "src" / "mediaforge.py"
ICON = HERE.parent / "assets" / "icon.ico"
ICON_PNG = HERE.parent / "assets" / "icon.png"
FFMPEG_EXE  = HERE / "ffmpeg_bin" / "ffmpeg.exe"
FFPROBE_EXE = HERE / "ffmpeg_bin" / "ffprobe.exe"

a = Analysis(
    [str(SRC)],
    pathex=[],
    # ffmpeg.exe/ffprobe.exe se zabalí přímo do jednoho .exe – find_ffmpeg()/
    # find_ffprobe() v appce je při startu najdou přes sys._MEIPASS, takže se
    # nic nestahuje.
    binaries=[
        (str(FFMPEG_EXE), "."),
        (str(FFPROBE_EXE), "."),
    ],
    # icon.png se zabalí stejně tak, aby ho get_app_icon() našel i v onefile režimu
    datas=[(str(ICON_PNG), ".")],
    hiddenimports=["mutagen", "mutagen.id3", "mutagen.easyid3"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,     # <- oproti onedir verzi jsou binaries/zipfiles/datas
    a.zipfiles,      #    rovnou tady, ne v samostatném COLLECT() kroku
    a.datas,
    [],
    name="MediaForge",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,   # výchozí %TEMP%\_MEIxxxxxx, promazává se po skončení
    console=False,          # GUI appka -> žádné konzolové okno
    icon=str(ICON),
    version=None,
)
