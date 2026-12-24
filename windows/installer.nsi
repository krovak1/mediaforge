; ══════════════════════════════════════════════════════════════════════════
;  MediaForge – NSIS instalátor (Windows)
;
;  Použití (na Windows, s nainstalovaným NSIS - https://nsis.sourceforge.io):
;    1) Nejdřív sestav appku:  pyinstaller mediaforge.spec
;       (musí existovat  dist\MediaForge.exe  – jeden soubor, onefile)
;    2) makensis installer.nsi
;    3) Vznikne  MediaForge-Setup-2.5.2.exe
; ══════════════════════════════════════════════════════════════════════════

!define APP_NAME    "MediaForge"
!define APP_VERSION "2.5.2"
!define APP_AUTHOR  "Marek Chromý"
!define APP_EXE     "MediaForge.exe"
!define DIST_EXE    "dist\MediaForge.exe"
!define ICON_FILE   "..\assets\icon.ico"

!include "MUI2.nsh"

Name "${APP_NAME} ${APP_VERSION}"
OutFile "MediaForge-Setup-${APP_VERSION}.exe"
InstallDir "$PROGRAMFILES64\${APP_NAME}"
InstallDirRegKey HKCU "Software\${APP_NAME}" "InstallDir"
RequestExecutionLevel admin
SetCompressor /SOLID lzma

; ── Vzhled ───────────────────────────────────────────────────────────────
!define MUI_ABORTWARNING
!define MUI_ICON   "${ICON_FILE}"
!define MUI_UNICON "${ICON_FILE}"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "Czech"

; ── Instalace ────────────────────────────────────────────────────────────
Section "MediaForge" SecMain
    SetOutPath "$INSTDIR"
    File "${DIST_EXE}"
    File "${ICON_FILE}"

    WriteUninstaller "$INSTDIR\Uninstall.exe"
    WriteRegStr HKCU "Software\${APP_NAME}" "InstallDir" "$INSTDIR"

    ; Zástupci
    CreateDirectory "$SMPROGRAMS\${APP_NAME}"
    CreateShortCut "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\icon.ico"
    CreateShortCut "$SMPROGRAMS\${APP_NAME}\Odinstalovat.lnk" "$INSTDIR\Uninstall.exe"
    CreateShortCut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\icon.ico"

    ; Přidat/odebrat programy
    WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" \
        "DisplayName" "${APP_NAME}"
    WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" \
        "UninstallString" "$INSTDIR\Uninstall.exe"
    WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" \
        "DisplayIcon" "$INSTDIR\icon.ico"
    WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" \
        "DisplayVersion" "${APP_VERSION}"
    WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" \
        "Publisher" "${APP_AUTHOR}"
SectionEnd

; ── Odinstalace ──────────────────────────────────────────────────────────
Section "Uninstall"
    RMDir /r "$INSTDIR"
    Delete "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk"
    Delete "$SMPROGRAMS\${APP_NAME}\Odinstalovat.lnk"
    RMDir "$SMPROGRAMS\${APP_NAME}"
    Delete "$DESKTOP\${APP_NAME}.lnk"
    DeleteRegKey HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}"
    DeleteRegKey HKCU "Software\${APP_NAME}"
SectionEnd
