# MediaForge 2.5.2

## Novinky ve verzi 2.5.2

- **Audio stopy po souborech** (sekce Video i Titulky): stopy se načtou automaticky u každého souboru zvlášť, výchozí je **jen česká stopa** (jazyk cs/cze nebo „CZ“ v názvu; když ji soubor nemá, zůstanou všechny). U každého souboru lze výběr ručně změnit, tlačítka „Jen česky“, „Všechny stopy“, „Česky u všech“. Vybraná stopa se nastaví jako výchozí.
- **Vypalování titulků:** blok Profil je nahoře.
- **Výstupní složka se pamatuje** v každé sekci (Video, Titulky, Audio, MKV, Překlad, Ořez); tlačítko ↩ ji zruší.

## Novinky ve verzi 2.5.1

- **Vzdušnější vzhled**: větší mezery a zaoblení, přehlednější karty, lepší kontrast textu na tlačítkách ve všech motivech
- **Karty souborů** s miniaturou, délkou, rozlišením, kodekem a velikostí (Video, Audio, MKV, Překlad)
- **Odhad velikosti výstupu** před převodem videa; čas se odhaduje podle rychlosti předchozích převodů
- **Audio a MP3 Batch jsou jedna stránka**: přepínač „Soubory / Celá složka“ – celá složka zachová strukturu podsložek, ID3 tagy a zkopíruje obálky a playlisty; používá stejné profily a formáty jako běžná konverze
- **MKV Titulky**: náhled obsahu stopy, příznaky (výchozí / vynucené / pro neslyšící), „Extrahovat a přeložit“ (pošle SRT rovnou do Překladu), přibalení externích titulků do kopie MKV, odebrání vybraných stop bez překódování
- **Překlad**: karty s počtem titulků, „Vyzkoušet na prvních titulcích“ (náhled stylu před celým filmem), klíč se dá zadat i proměnnou `GEMINI_API_KEY`
- **Nový modul Ořez a spojení**: vystřižení části videa (rychle bez překódování, nebo přesně), více úseků, vystřižení reklam, spojení klipů (bez ztráty, když mají stejné parametry)

## Novinky ve verzi 2.5

- **Nový vzhled** podle AudioForge / Strážce: 7 motivů (Tmavý, Šedý, Světlý, **Mušle**, Retro 97, Jantar, Neon), barevné dlaždice modulů, volba se pamatuje
- **Souborová okna** jsou nativní systémová (Průzkumník / Dolphin), v prostředí bez nativní integrace světlý Qt dialog s místy z Dolphinu
- **Audio profily** (vestavěné i vlastní ⭐), jako u videa
- **Titulky**: velikost písma v předvolbách a v % výšky obrazu + živý **náhled na 720p / 1080p / 4K** se snímkem z videa
- **Překlad titulků** přirozeně: Gemini AI (zdarma, s kontextem), DeepL Free, Microsoft Translator (Azure F0), Groq/OpenRouter/Mistral/Ollama, Google Translate funguje i bez klíče (výchozí); automatické zalomení řádků, paměť překladů (navázání po vyčerpání limitu)
- **Přetahování souborů** kamkoli do okna (Video, Audio, MKV, Titulky, Překlad)
- **Opravy**: konverze do stejného formátu a složky (MP3→MP3), Opus 44,1 kHz, chybějící vyhledávání ID3 tagů, filtr jazyka a hromadná extrakce titulků z MKV, vlákna při stahování titulků, globální ochrana proti pádu (log `~/.mediaforge-error.log`)

Mediální nástroj v PyQt6 pro Linux a Windows: video converter s GPU akcelerací
(VAAPI / NVENC / AMF), audio converter s doplněním ID3 tagů, vypalování titulků,
extrakce titulků z MKV a překlad titulků.

## Instalace

| Systém | Soubor | Příkaz |
|---|---|---|
| Windows (instalátor) | `MediaForge-Setup-2.5.2.exe` | spustit |
| Windows (portable) | `MediaForge.exe` | spustit, nic se neinstaluje |
| Fedora / openSUSE | `mediaforge-2.5.2-1.noarch.rpm` | `sudo dnf install ./mediaforge-2.5.2-1.noarch.rpm` |
| Debian / Ubuntu | `mediaforge_2.5.2_all.deb` | `sudo apt install ./mediaforge_2.5.2_all.deb` |

Windows verze má ffmpeg a ffprobe zabalené uvnitř, nic se nestahuje.
Na Linuxu se používá systémový `ffmpeg` (na Fedoře plná verze vyžaduje
[RPM Fusion](https://rpmfusion.org/), v základních repozitářích je jen `ffmpeg-free`).

Spuštění ze zdrojáku (Linux i Windows):

```
pip install -r requirements.txt
python src/mediaforge.py
```

## Struktura

```
src/mediaforge.py        aplikace (jeden soubor)
assets/                  ikona: icon.ico (Windows), icon.png, icon_16 … icon_512.png (Linux)
windows/                 PyInstaller spec (onefile), NSIS instalátor, fetch_ffmpeg.ps1, build_windows.bat
linux/                   build_deb.sh, build_rpm.sh, mediaforge.desktop, rpm_build/mediaforge.spec
.github/workflows/       automatický build všech balíčků na GitHubu
release/                 hotové balíčky (jen v ZIPu, v gitu ignorováno)
```

## Build

**Nejjednodušeji přes GitHub Actions:** pushni tag `v2.5.2`, workflow `Build MediaForge`
postaví `.exe`, instalátor, `.deb` i `.rpm` a přiloží je k novému GitHub Release.
Windows počítač nepotřebuješ.

**Lokálně na Windows** (Python 3.11+, volitelně [NSIS](https://nsis.sourceforge.io)):

```
cd windows
build_windows.bat
```

Skript stáhne ffmpeg, postaví `windows\dist\MediaForge.exe` (onefile) a pokud je
v PATH `makensis`, i `windows\MediaForge-Setup-2.5.2.exe`.

**Lokálně na Linuxu:**

```
bash linux/build_deb.sh     # potřebuje dpkg-deb
bash linux/build_rpm.sh     # potřebuje rpmbuild
```

DEB i RPM instalují skript do `/opt/mediaforge/` a závisí na systémových balíčcích
`python3-pyqt6` a `ffmpeg`.

## Poznámky

- Onefile `.exe` se při každém startu rozbaluje do `%TEMP%` (ffmpeg uvnitř má cca 320 MB),
  start je proto o pár vteřin pomalejší.
- Zabalený ffmpeg je GPL build z [BtbN/FFmpeg-Builds](https://github.com/BtbN/FFmpeg-Builds);
  při šíření Windows binárky platí jeho licence. Zdrojový kód MediaForge je pod MIT (viz `LICENSE`).
- Údaje `Maintainer` a `URL` v `linux/build_deb.sh` a `linux/rpm_build/mediaforge.spec` jsou placeholdery,
  doplň je podle svého repozitáře.
