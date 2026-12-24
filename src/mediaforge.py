#!/usr/bin/env python3
# MediaForge v2.5.2
# Autor: Marek Chromý
# Licence: MIT

"""
MediaForge – Kompletní mediální nástroj  [Linux verze]
Kombinuje: Video Converter, Audio Converter, MP3 Batch, MKV Titulky, ID3 Fixer, Movie Renamer
Styl: Format Factory – boční panel + stránkový obsah

Závislosti:
  sudo apt install python3-pyqt6 ffmpeg          # Ubuntu/Debian
  sudo pacman -S python-pyqt6 ffmpeg             # Arch/Manjaro
  pip install mutagen --break-system-packages    # ID3 modul

GPU akcelerace na Linuxu:
  AMD  → VAAPI  (h264_vaapi / hevc_vaapi)  – /dev/dri/renderD128
  NVIDIA → NVENC (h264_nvenc / hevc_nvenc)
  Intel  → VAAPI (h264_vaapi / hevc_vaapi)  – /dev/dri/renderD128
"""

import threading, hashlib, sys, os, re, json, shutil, subprocess, platform, time, threading, zipfile, urllib.request, functools
from pathlib import Path

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QComboBox, QFileDialog, QProgressBar,
    QListWidget, QListWidgetItem, QGroupBox, QSplitter, QFrame,
    QMessageBox, QSpinBox, QCheckBox, QTextEdit, QLineEdit,
    QAbstractItemView, QTableWidget, QTableWidgetItem, QHeaderView,
    QScrollArea, QGridLayout, QSizePolicy, QStackedWidget, QSlider,
    QStyledItemDelegate, QStyle, QTabWidget, QDoubleSpinBox
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QSize, QUrl, QMimeData, QTimer, QPoint, QPointF, QRectF
from PyQt6.QtGui import QFont, QFontMetricsF, QColor, QDragEnterEvent, QDropEvent, QPainter, QLinearGradient, QBrush, QPen, QIcon, QPixmap, QPolygon, QPolygonF, QPainterPath


# ══════════════════════════════════════════════════════════════════════════════
#  WINDOWS: potlačení blikajícího konzolového okna při spouštění ffmpeg/ffprobe
# ══════════════════════════════════════════════════════════════════════════════
if platform.system() == "Windows":
    _NO_WINDOW_FLAG = subprocess.CREATE_NO_WINDOW

    _orig_popen_init = subprocess.Popen.__init__
    def _popen_init_no_window(self, *a, **kw):
        kw["creationflags"] = kw.get("creationflags", 0) | _NO_WINDOW_FLAG
        _orig_popen_init(self, *a, **kw)
    subprocess.Popen.__init__ = _popen_init_no_window

    _orig_run = subprocess.run
    def _run_no_window(*a, **kw):
        kw["creationflags"] = kw.get("creationflags", 0) | _NO_WINDOW_FLAG
        return _orig_run(*a, **kw)
    subprocess.run = _run_no_window
# Od tohoto bodu žádné subprocess.Popen/.run (tedy ani volání ffmpeg/ffprobe)
# na Windows nevyskočí s černým konzolovým oknem.


# ══════════════════════════════════════════════════════════════════════════════
#  WINDOWS: vynutí světlý (light) motiv nativních common dialogů (Průzkumník
#  souborů, Otevřít/Uložit, výběr složky) bez ohledu na to, jestli má Windows
#  nastavený systémový tmavý režim. Používá nedokumentované, ale hojně
#  používané uxtheme.dll::SetPreferredAppMode (ordinál 135) – musí se zavolat
#  před vytvořením QApplication / prvního okna.
# ══════════════════════════════════════════════════════════════════════════════
def _force_light_native_dialogs():
    if platform.system() != "Windows":
        return
    try:
        import ctypes
        uxtheme = ctypes.WinDLL("uxtheme", use_last_error=True)
        set_mode = uxtheme[135]  # SetPreferredAppMode
        set_mode.restype = ctypes.c_int
        set_mode.argtypes = [ctypes.c_int]
        set_mode(3)  # PreferredAppMode.ForceLight
    except Exception:
        pass  # starší Windows / API se změnilo -> tiše necháme systémový motiv


# ══════════════════════════════════════════════════════════════════════════════
#  Výběrová okna souborů – zpátky na nativní (Explorer-style) dialog na všech
#  platformách; světlé barvy na Windows zajišťuje _force_light_native_dialogs().
# ══════════════════════════════════════════════════════════════════════════════
def _light_dlg_qss():
    """Styl záložního Qt dialogu – vždy motiv „Světlý“, nezávisle na motivu aplikace."""
    t = THEMES["light"]
    return f"""
QDialog, QWidget {{ background:{t['bg']}; color:{t['text']}; }}
QLineEdit, QComboBox, QListView, QTreeView, QTableView, QAbstractItemView {{
    background:{t['field']}; color:{t['text']}; border:1px solid {t['border']}; border-radius:8px;
    selection-background-color:{t['accent']}; selection-color:{t['on_accent']}; }}
QHeaderView::section {{ background:{t['bg']}; color:{t['muted']}; border:none; padding:4px; }}
QPushButton, QToolButton {{ background:{t['card2']}; color:{t['text']}; border:1px solid {t['border']};
    border-radius:9px; padding:5px 14px; min-height:22px; }}
QPushButton:hover, QToolButton:hover {{ border-color:{t['accent']}; }}
QPushButton:default {{ background:{t['accent']}; color:{t['on_accent']}; border-color:{t['accent']}; }}
QSplitter::handle {{ background:{t['border']}; }}
QScrollBar:vertical {{ background:{t['bg']}; width:10px; }}
QScrollBar::handle:vertical {{ background:{t['scroll_h']}; border-radius:5px; min-height:24px; }}
QScrollBar:horizontal {{ background:{t['bg']}; height:10px; }}
QScrollBar::handle:horizontal {{ background:{t['scroll_h']}; border-radius:5px; min-width:24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width:0; height:0; }}
"""

def _light_palette():
    from PyQt6.QtGui import QPalette
    t = THEMES["light"]
    pal = QPalette()
    for role, key in ((QPalette.ColorRole.Window, "bg"), (QPalette.ColorRole.WindowText, "text"),
                      (QPalette.ColorRole.Base, "field"), (QPalette.ColorRole.AlternateBase, "card"),
                      (QPalette.ColorRole.Text, "text"), (QPalette.ColorRole.Button, "card2"),
                      (QPalette.ColorRole.ButtonText, "text"), (QPalette.ColorRole.Highlight, "accent"),
                      (QPalette.ColorRole.HighlightedText, "on_accent")):
        pal.setColor(role, QColor(t[key]))
    return pal

def _dolphin_places():
    """Místa ze sidebaru Dolphinu (~/.local/share/user-places.xbel) + připojené
    disky. Qt dialog umí jen lokální složky, proto se přeskočí trash:/, remote:/
    apod. a položky, které má uživatel v Dolphinu skryté."""
    from PyQt6.QtCore import QUrl, QStandardPaths, QStorageInfo
    urls, seen = [], set()

    def add(path):
        if path and os.path.isdir(path) and path not in seen:
            seen.add(path); urls.append(QUrl.fromLocalFile(path))

    try:
        import xml.etree.ElementTree as ET
        xbel = os.path.join(
            QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation),
            "user-places.xbel")
        if os.path.exists(xbel):
            from urllib.parse import unquote, urlparse
            for bm in ET.parse(xbel).getroot().iter("bookmark"):
                href = bm.get("href", "")
                if not href.startswith("file:"):
                    continue
                hidden = False
                for el in bm.iter():
                    if el.tag.endswith("IsHidden") and (el.text or "").strip().lower() == "true":
                        hidden = True
                if not hidden:
                    add(unquote(urlparse(href).path))
    except Exception:
        pass
    if not urls:   # bez Dolphinu: běžné složky uživatele
        SL = QStandardPaths.StandardLocation
        for loc in (SL.HomeLocation, SL.DesktopLocation, SL.DocumentsLocation,
                    SL.DownloadLocation, SL.MusicLocation, SL.PicturesLocation,
                    SL.MoviesLocation):
            add(QStandardPaths.writableLocation(loc))
    add("/")
    try:   # připojené disky / USB (sekce „Zařízení“ v Dolphinu)
        for v in QStorageInfo.mountedVolumes():
            rp = v.rootPath()
            if v.isValid() and v.isReady() and rp.startswith(("/run/media", "/media", "/mnt")):
                add(rp)
    except Exception:
        pass
    return urls

def _make_dialog(parent=None, caption="", directory="", filter=""):
    """Souborový dialog, který je VŽDY světlý.
    Windows: nativní Průzkumník (světlý díky SetPreferredAppMode).
    Linux/macOS: vlastní Qt dialog s pevnou světlou paletou (nativní KDE dialog
    by jinak následoval tmavý motiv Plasmy)."""
    dlg = QFileDialog(parent, caption, directory, filter)
    if not _native_dialogs():
        dlg.setOption(QFileDialog.Option.DontUseNativeDialog, True)
        dlg.setPalette(_light_palette())
        dlg.setStyleSheet(_light_dlg_qss())
        try:
            dlg.setSidebarUrls(_dolphin_places())
        except Exception:
            pass
    return dlg

def _native_dialogs():
    """True = nativní systémová okna (Průzkumník / Dolphin / GTK portál) jako v AudioForge.
    Na Linuxu jen v prostředí s nativní integrací (KDE, GNOME…); jinde by Qt dialog zdědil
    styl aplikace, proto tam nastoupí vlastní světlý Qt dialog. Vynutit jde proměnnou
    MEDIAFORGE_DIALOG=native|qt."""
    force = os.environ.get("MEDIAFORGE_DIALOG", "").lower()
    if force in ("native", "qt"):
        return force == "native"
    if platform.system() == "Windows":
        return True
    desk = os.environ.get("XDG_CURRENT_DESKTOP", "").upper()
    return any(x in desk for x in ("KDE", "GNOME", "UNITY", "CINNAMON", "MATE", "XFCE", "LXQT", "BUDGIE", "PANTHEON", "COSMIC"))

def _pick_open_files(parent=None, caption="", directory="", filter="", **kw):
    if _native_dialogs():
        return QFileDialog.getOpenFileNames(parent, caption, directory, filter, **kw)
    dlg = _make_dialog(parent, caption, directory, filter)
    dlg.setFileMode(QFileDialog.FileMode.ExistingFiles)
    dlg.setAcceptMode(QFileDialog.AcceptMode.AcceptOpen)
    if dlg.exec():
        return dlg.selectedFiles(), dlg.selectedNameFilter()
    return [], ""

def _pick_open_file(parent=None, caption="", directory="", filter="", **kw):
    if _native_dialogs():
        return QFileDialog.getOpenFileName(parent, caption, directory, filter, **kw)
    dlg = _make_dialog(parent, caption, directory, filter)
    dlg.setFileMode(QFileDialog.FileMode.ExistingFile)
    dlg.setAcceptMode(QFileDialog.AcceptMode.AcceptOpen)
    if dlg.exec():
        return (dlg.selectedFiles() or [""])[0], dlg.selectedNameFilter()
    return "", ""

def _pick_dir(parent=None, caption="", directory="", **kw):
    if _native_dialogs():
        return QFileDialog.getExistingDirectory(parent, caption, directory)
    dlg = _make_dialog(parent, caption, directory)
    dlg.setFileMode(QFileDialog.FileMode.Directory)
    dlg.setOption(QFileDialog.Option.ShowDirsOnly, True)
    if dlg.exec():
        return (dlg.selectedFiles() or [""])[0]
    return ""


# ══════════════════════════════════════════════════════════════════════════════
#  TEMA / BARVY  –  Dark / Light / Grey
# ══════════════════════════════════════════════════════════════════════════════

def _mix(a, b, t):
    """Smíchá dvě barvy (t = 0 → a, t = 1 → b)."""
    a, b = QColor(a), QColor(b)
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in
                                   ((a.red(), b.red()), (a.green(), b.green()), (a.blue(), b.blue())))

def _lighten(color, amt=0.14):
    return _mix(color, "#ffffff", amt)

def _contrast(a, b):
    def lum(c):
        c = QColor(c)
        v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4
             for x in (c.redF(), c.greenF(), c.blueF())]
        return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
    lo, hi = sorted((lum(a), lum(b)))
    return (hi + .05) / (lo + .05)

# Základní palety – stejná sada motivů jako v AudioForge / Strážci / Čističi
_BASE_THEMES = {
    "dark":   {"bg": "#0d1014", "side": "#11151a", "surface": "#161b21", "surface2": "#1c222a", "hover": "#232a33",
               "border": "#262d36", "text": "#e8ebf0", "muted": "#8a94a3", "accent": "#14b8a6", "accent2": "#0ea5e9",
               "ok": "#22c55e", "warn": "#f59e0b", "danger": "#ef4444"},
    "grey":   {"bg": "#1e1f22", "side": "#26272b", "surface": "#2b2d31", "surface2": "#33353a", "hover": "#3d3f45",
               "border": "#3f4147", "text": "#e6e7ea", "muted": "#9a9da5", "accent": "#14b8a6", "accent2": "#0ea5e9",
               "ok": "#22c55e", "warn": "#f59e0b", "danger": "#ef4444"},
    "light":  {"bg": "#f3f5f8", "side": "#ffffff", "surface": "#ffffff", "surface2": "#f0f3f6", "hover": "#e8edf2",
               "border": "#dde3ea", "text": "#141a22", "muted": "#5f6b7a", "accent": "#0d9488", "accent2": "#0284c7",
               "ok": "#16a34a", "warn": "#d97706", "danger": "#dc2626"},
    "mussel": {"bg": "#f4f2f8", "side": "#ece9f4", "surface": "#ffffff", "surface2": "#f4f1f9", "hover": "#e8e3f2",
               "border": "#ddd7e8", "text": "#1c1e35", "muted": "#6a6782", "accent": "#3d4a8f", "accent2": "#7b5aa6",
               "ok": "#17876a", "warn": "#c07812", "danger": "#c0334f"},
    "retro":  {"bg": "#1d1d2b", "side": "#232334", "surface": "#29293d", "surface2": "#323249", "hover": "#3b3b56",
               "border": "#45455f", "text": "#e6e6ef", "muted": "#9c9cb6", "accent": "#2ee62e", "accent2": "#c9a63a",
               "ok": "#2ee62e", "warn": "#e6b422", "danger": "#ef4444"},
    "amber":  {"bg": "#12100c", "side": "#17140f", "surface": "#1f1b14", "surface2": "#28231a", "hover": "#332c20",
               "border": "#3a3224", "text": "#f3ead9", "muted": "#a89a80", "accent": "#f59e0b", "accent2": "#ea580c",
               "ok": "#84cc16", "warn": "#f59e0b", "danger": "#ef4444"},
    "neon":   {"bg": "#0e0a18", "side": "#130d21", "surface": "#1a122c", "surface2": "#221839", "hover": "#2d2049",
               "border": "#33254f", "text": "#f1ebff", "muted": "#9d8fc0", "accent": "#ec4899", "accent2": "#8b5cf6",
               "ok": "#22d3ee", "warn": "#fbbf24", "danger": "#f43f5e"},
}
THEME_NAMES = {"dark": "Tmavý", "grey": "Šedý", "light": "Světlý", "mussel": "Mušle",
               "retro": "Retro 97", "amber": "Jantar", "neon": "Neon"}


def _make_theme(b):
    """Z palety ve stylu AudioForge odvodí všechny klíče, které MediaForge používá."""
    acc = b["accent"]
    mid = _mix(acc, b["accent2"], .5)
    acc_text = acc if _contrast(acc, b["surface"]) >= 3.0 else _mix(acc, b["text"], .45)
    return {
        "bg": b["bg"], "bg2": b["surface2"], "panel": b["side"],
        "card": b["surface"], "card2": b["hover"], "field": b["surface2"],
        "border": b["border"], "border2": _mix(b["border"], b["text"], .22),
        "accent": acc, "accent2": b["accent2"], "accent_h": _lighten(acc),
        "accent_dim": _mix(acc, b["surface"], .86), "accent_text": acc_text,
        "on_accent": max(("#ffffff", "#0b0f14"),
                         key=lambda c: min(_contrast(c, acc), _contrast(c, b["accent2"]), _contrast(c, mid))),
        "text": b["text"], "text2": _mix(b["text"], b["muted"], .5), "muted": b["muted"],
        "success": b["ok"], "error": b["danger"], "warning": b["warn"], "info": b["accent2"],
        "sidebar_bg": b["side"], "sidebar_w": "244",
        "scroll_h": _mix(b["border"], b["muted"], .5),
        "dark": "1" if QColor(b["bg"]).lightnessF() < .5 else "0",
    }


THEMES = {k: _make_theme(v) for k, v in _BASE_THEMES.items()}

C = dict(THEMES["light"])
_current_theme = "light"

def set_theme(name: str):
    global _current_theme
    if name not in THEMES:
        name = "light"
    _current_theme = name
    C.clear()
    C.update(THEMES[name])


def _settings_path():
    return _config_dir() / "settings.json"

def load_saved_theme():
    try:
        p = _settings_path()
        if p.exists():
            t = json.loads(p.read_text(encoding="utf-8")).get("theme")
            if t in THEMES:
                return t
    except Exception:
        pass
    return "light"

def save_theme(name):
    try:
        p = _settings_path()
        d = {}
        if p.exists():
            try: d = json.loads(p.read_text(encoding="utf-8"))
            except Exception: d = {}
        d["theme"] = name
        p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def load_outdir(key):
    """Naposledy zvolená výstupní složka dané sekce (jen pokud ještě existuje)."""
    try:
        d = json.loads(_settings_path().read_text(encoding="utf-8")).get("outdirs", {}).get(key, "")
        return d if d and os.path.isdir(d) else ""
    except Exception:
        return ""

def save_outdir(key, path):
    try:
        p = _settings_path(); d = {}
        if p.exists():
            try: d = json.loads(p.read_text(encoding="utf-8"))
            except Exception: d = {}
        d.setdefault("outdirs", {})[key] = path or ""
        p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def _asset_png(key, size, draw):
    """Malé PNG pro url() ve stylu (šipky, fajfka). Kreslí QImage → funguje i před QApplication."""
    import tempfile, zlib
    from PyQt6.QtGui import QImage
    d = os.path.join(tempfile.gettempdir(), "mediaforge-assets-%s" % (os.getuid() if hasattr(os, "getuid") else "win"))
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "%s-%08x.png" % (key.split(":")[0], zlib.crc32(key.encode())))
    if not os.path.exists(path):
        img = QImage(size * 2, size * 2, QImage.Format.Format_ARGB32)
        img.fill(0)
        qp = QPainter(img)
        qp.setRenderHint(QPainter.RenderHint.Antialiasing)
        qp.scale(2, 2)
        draw(qp, size)
        qp.end()
        img.save(path)
    return path.replace("\\", "/")

def _arrow_asset(kind, color):
    def draw(qp, s):
        pen = QPen(QColor(color), 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap); pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        qp.setPen(pen)
        m = s * 0.28
        if kind == "down":
            qp.drawPolyline(QPolygonF([QPointF(m, s * .38), QPointF(s / 2, s * .64), QPointF(s - m, s * .38)]))
        else:
            qp.drawPolyline(QPolygonF([QPointF(m, s * .62), QPointF(s / 2, s * .36), QPointF(s - m, s * .62)]))
    return _asset_png(f"arrow-{kind}:{color}", 14, draw)

def _check_asset(color):
    def draw(qp, s):
        pen = QPen(QColor(color), 2.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap); pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        qp.setPen(pen)
        qp.drawPolyline(QPolygonF([QPointF(s * .22, s * .52), QPointF(s * .42, s * .72), QPointF(s * .78, s * .30)]))
    return _asset_png(f"check:{color}", 14, draw)


def build_stylesheet():
    t = C
    g  = (f"qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 {t['accent']},stop:1 {t['accent2']})")
    gh = (f"qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 {_lighten(t['accent'])},stop:1 {_lighten(t['accent2'])})")
    oa = t["on_accent"]
    arrow_dn = _arrow_asset("down", t["muted"])
    arrow_dn_h = _arrow_asset("down", t["accent"])
    spin_up = _arrow_asset("up", t["muted"])
    check = _check_asset(oa)
    return f"""
QWidget {{ background-color: transparent; color: {t['text']};
    font-family: "Inter", "Segoe UI Variable Text", "Segoe UI", "Noto Sans", "Cantarell", "DejaVu Sans", sans-serif; font-size: 13px; }}
QMainWindow, QDialog {{ background-color: {t['bg']}; }}
QMessageBox {{ background-color: {t['bg']}; }}

QGroupBox {{ background-color: {t['card']}; border: 1px solid {t['border']}; border-radius: 18px;
    margin-top: 0px; padding: 46px 20px 18px 20px; }}
QGroupBox::title {{ subcontrol-origin: padding; subcontrol-position: top left; left: 22px; top: 17px;
    padding: 0; background-color: transparent; color: {t['muted']}; font-size: 11px; font-weight: 700; }}

QPushButton {{ background-color: {t['card2']}; color: {t['text']}; border: 1px solid {t['border']};
    border-radius: 12px; padding: 8px 20px; font-size: 13px; font-weight: 600; min-height: 38px; outline: 0; }}
QPushButton:hover {{ border-color: {t['accent']}; color: {t['accent_text']}; }}
QPushButton:pressed {{ background-color: {t['accent_dim']}; border-color: {t['accent']}; }}
QPushButton:disabled {{ background-color: {t['card']}; color: {t['muted']}; border-color: {t['border']}; }}
QPushButton#primary {{ background: {g}; color: {oa}; border: none; font-weight: 700; font-size: 15px;
    min-height: 50px; border-radius: 14px; padding: 10px 30px; }}
QPushButton#primary:hover {{ background: {gh}; color: {oa}; }}
QPushButton#primary:pressed {{ background: {t['accent']}; }}
QPushButton#primary:disabled {{ background: {t['border']}; color: {t['muted']}; }}
QPushButton#danger {{ background-color: transparent; color: {t['error']}; border: 1px solid {t['border2']}; border-radius: 10px; }}
QPushButton#danger:hover {{ background-color: {t['error']}; color: white; border-color: {t['error']}; }}
QPushButton#danger:disabled {{ background-color: transparent; color: {t['muted']}; border-color: {t['border']}; }}
QPushButton#pill {{ background-color: {t['card2']}; color: {t['text2']}; border: 1px solid {t['border']};
    border-radius: 17px; padding: 5px 16px; font-size: 12px; min-height: 28px; }}
QPushButton#pill:hover {{ background-color: {t['accent_dim']}; border-color: {t['accent']}; color: {t['accent_text']}; }}
QPushButton#pill_active {{ background: {g}; color: {oa}; border: none; border-radius: 16px;
    padding: 5px 14px; font-size: 12px; font-weight: 600; min-height: 28px; }}

QComboBox {{ background-color: {t['field']}; border: 1px solid {t['border']}; border-radius: 10px;
    padding: 7px 14px; color: {t['text']}; min-height: 38px; }}
QComboBox:hover {{ border-color: {t['border2']}; }}
QComboBox:focus, QComboBox:on {{ border-color: {t['accent']}; }}
QComboBox::drop-down {{ border: none; width: 30px; }}
QComboBox::down-arrow {{ image: url({arrow_dn}); width: 14px; height: 14px; }}
QComboBox::down-arrow:on, QComboBox::down-arrow:hover {{ image: url({arrow_dn_h}); }}
QComboBox QAbstractItemView {{ background-color: {t['card']}; border: 1px solid {t['border2']}; border-radius: 10px;
    outline: none; padding: 4px; selection-background-color: {t['accent_dim']}; selection-color: {t['accent_text']}; }}

QLineEdit, QSpinBox, QDoubleSpinBox {{ background-color: {t['field']}; border: 1px solid {t['border']};
    border-radius: 12px; padding: 7px 14px; color: {t['text']}; min-height: 38px;
    selection-background-color: {t['accent']}; selection-color: {oa}; }}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border: 1px solid {t['accent']}; }}
QLineEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover {{ border-color: {t['border2']}; }}
QSpinBox::up-button, QSpinBox::down-button {{ background-color: transparent; border: none; width: 20px; border-radius: 4px; }}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background-color: {t['accent_dim']}; }}
QSpinBox::up-arrow {{ image: url({spin_up}); width: 12px; height: 12px; }}
QSpinBox::down-arrow {{ image: url({arrow_dn}); width: 12px; height: 12px; }}

QListWidget {{ background-color: {t['card']}; border: 1px solid {t['border']}; border-radius: 18px; outline: none; padding: 12px; }}
QListWidget::item {{ background-color: {t['field']}; border: 1px solid {t['border']}; border-radius: 14px;
    padding: 13px 16px; margin: 4px 2px; color: {t['text']}; }}
QListWidget::item:selected {{ background-color: {t['accent_dim']}; border: 1px solid {t['accent']}; color: {t['accent_text']}; }}
QListWidget::item:hover:!selected {{ border-color: {t['border2']}; background-color: {t['card2']}; }}

QProgressBar {{ background-color: {t['field']}; border: 1px solid {t['border']}; border-radius: 7px; height: 12px;
    text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 {t['accent']},stop:1 {t['accent2']}); border-radius: 6px; }}

QTextEdit, QPlainTextEdit {{ background-color: {t['card']}; border: 1px solid {t['border']}; border-radius: 18px;
    color: {t['text2']}; font-family: "JetBrains Mono", "Fira Code", "DejaVu Sans Mono", "Consolas", monospace;
    font-size: 12px; padding: 14px 16px; selection-background-color: {t['accent']}; selection-color: {oa}; }}

QCheckBox {{ spacing: 10px; color: {t['text']}; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border: 2px solid {t['muted']}; border-radius: 6px; background-color: {t['field']}; }}
QCheckBox::indicator:hover {{ border-color: {t['accent']}; }}
QCheckBox::indicator:checked {{ background: {g}; border-color: {t['accent']}; image: url({check}); }}
QCheckBox::indicator:disabled {{ border-color: {t['border']}; background-color: {t['bg']}; }}
QRadioButton {{ spacing: 10px; color: {t['text']}; }}

QTableWidget {{ background-color: {t['card']}; border: 1px solid {t['border']}; border-radius: 14px;
    gridline-color: {t['border']}; outline: none; alternate-background-color: {t['field']}; }}
QTableWidget::item {{ padding: 6px 10px; border: none; }}
QTableWidget::item:selected {{ background-color: {t['accent_dim']}; color: {t['accent_text']}; }}
QHeaderView::section {{ background-color: {t['card']}; color: {t['muted']}; border: none;
    border-bottom: 1px solid {t['border']}; padding: 8px 10px; font-size: 11px; font-weight: 700; }}
QHeaderView {{ background-color: transparent; border-radius: 10px; }}

QSplitter::handle {{ background-color: transparent; border-radius: 3px; }}
QSplitter::handle:hover {{ background-color: {t['accent']}; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t['scroll_h']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {t['muted']}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {t['scroll_h']}; border-radius: 4px; min-width: 30px; }}
QScrollBar::handle:horizontal:hover {{ background: {t['muted']}; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollArea {{ border: none; background: transparent; }}

QSlider::groove:horizontal {{ height: 5px; background: {t['border']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 {t['accent']},stop:1 {t['accent2']}); border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {t['text']}; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }}
QSlider::handle:horizontal:hover {{ background: {t['accent']}; }}

QMenu {{ background-color: {t['card']}; border: 1px solid {t['border']}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 22px 7px 12px; border-radius: 6px; }}
QMenu::item:selected {{ background-color: {t['card2']}; }}
QMenu::separator {{ height: 1px; background: {t['border']}; margin: 5px 8px; }}

QLabel#title {{ font-size: 28px; font-weight: 700; color: {t['text']}; }}
QLabel#subtitle {{ font-size: 13px; color: {t['muted']}; }}
QLabel#muted {{ color: {t['muted']}; font-size: 12px; }}
QLabel#ok {{ color: {t['success']}; font-weight: 600; }}
QLabel#err {{ color: {t['error']}; font-weight: 600; }}
QLabel#warn {{ color: {t['warning']}; font-weight: 600; }}
QLabel#badge {{ background-color: {t['accent_dim']}; color: {t['accent_text']}; border-radius: 9px;
    padding: 2px 9px; font-size: 11px; font-weight: 700; }}
QFrame#separator {{ background-color: {t['border']}; max-height: 1px; min-height: 1px; }}
QTabWidget::pane {{ border: none; background: transparent; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ background: transparent; color: {t['muted']}; padding: 11px 24px; border-radius: 13px;
    margin: 0 8px 6px 0; font-weight: 700; font-size: 14px; }}
QTabBar::tab:selected {{ background-color: {t['accent_dim']}; color: {t['accent_text']}; }}
QTabBar::tab:hover:!selected {{ background-color: {t['card2']}; color: {t['text']}; }}
QToolTip {{ background-color: {t['card2']}; color: {t['text']}; border: 1px solid {t['border']};
    border-radius: 8px; padding: 6px 9px; font-size: 12px; }}
"""



# ══════════════════════════════════════════════════════════════════════════════
#  POMOCNÉ FUNKCE
# ══════════════════════════════════════════════════════════════════════════════

def get_sub_profiles_path():
    """Cesta k vlastním subtitle profilům."""
    if platform.system() == "Windows":
        base = Path(os.environ.get("APPDATA", Path.home())) / "MediaForge"
    else:
        xdg  = os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))
        base = Path(xdg) / "MediaForge"
    base.mkdir(parents=True, exist_ok=True)
    return base / "subtitle_profiles.json"

def load_custom_profiles_sub():
    p = get_sub_profiles_path()
    try:
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}

def save_custom_profiles_sub(profiles):
    p = get_sub_profiles_path()
    try:
        p.write_text(json.dumps(profiles, ensure_ascii=False, indent=2), encoding="utf-8")
        return True
    except Exception:
        return False


def _dl_ffmpeg_linux():
    import subprocess, shutil
    for cmd, pm in [
        (["sudo","apt-get","install","-y","ffmpeg"], "apt-get"),
        (["sudo","dnf","install","-y","ffmpeg"],     "dnf"),
        (["sudo","pacman","-S","--noconfirm","ffmpeg"], "pacman"),
    ]:
        if shutil.which(pm):
            try:
                subprocess.run(cmd, check=True, timeout=180)
                return bool(shutil.which("ffmpeg"))
            except Exception:
                pass
    return False


def _dl_ffmpeg_windows(target_dir):
    import urllib.request, zipfile, tempfile, os
    from pathlib import Path
    url = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
    tmp  = os.path.join(tempfile.gettempdir(), "ffmpeg_dl.zip")
    try:
        urllib.request.urlretrieve(url, tmp)
        with zipfile.ZipFile(tmp) as z:
            for m in z.namelist():
                n = Path(m).name
                if n in ("ffmpeg.exe","ffprobe.exe"):
                    with open(os.path.join(target_dir, n),"wb") as f:
                        f.write(z.read(m))
        os.unlink(tmp)
        return True
    except Exception:
        try: os.unlink(tmp)
        except: pass
        return False


def ensure_ffmpeg():
    """Při prvním spuštění zkontroluje ffmpeg a nabídne auto-instalaci."""
    ff = find_ffmpeg()
    if ff:
        return True
    from PyQt6.QtWidgets import QMessageBox, QProgressDialog
    from PyQt6.QtCore import Qt
    system = platform.system()
    app_dir = str(Path(sys.executable).parent if getattr(sys,"frozen",False) else Path(__file__).parent)

    if system == "Linux":
        r = QMessageBox.question(None, "ffmpeg nenalezen",
            "ffmpeg není nainstalován.\n\nNainstalovat automaticky přes package manager?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if r == QMessageBox.StandardButton.Yes:
            pd = QProgressDialog("Instaluji ffmpeg...", None, 0, 0)
            pd.setWindowModality(Qt.WindowModality.ApplicationModal)
            pd.setMinimumDuration(0); pd.show()
            QApplication.processEvents()
            ok = _dl_ffmpeg_linux()
            pd.close()
            if ok:
                QMessageBox.information(None, "Hotovo", "ffmpeg byl nainstalován.")
                return True
            QMessageBox.warning(None, "Chyba",
                "Instalace selhala.\n\nRuční instalace:\n"
                "  Ubuntu/Debian: sudo apt install ffmpeg\n"
                "  Fedora:        sudo dnf install ffmpeg\n"
                "  Arch/Manjaro:  sudo pacman -S ffmpeg")

    elif system == "Windows":
        r = QMessageBox.question(None, "ffmpeg nenalezen",
            "ffmpeg není nainstalován.\n\nStáhnout automaticky? (~90 MB z gyan.dev)",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if r == QMessageBox.StandardButton.Yes:
            pd = QProgressDialog("Stahuji ffmpeg z gyan.dev...", None, 0, 0)
            pd.setWindowModality(Qt.WindowModality.ApplicationModal)
            pd.setMinimumDuration(0); pd.show()
            QApplication.processEvents()
            ok = _dl_ffmpeg_windows(app_dir)
            pd.close()
            if ok:
                QMessageBox.information(None, "Hotovo", f"ffmpeg stažen do:\n{app_dir}")
                return True
            QMessageBox.warning(None, "Chyba",
                "Stažení selhalo.\nRuční stažení: https://www.gyan.dev/ffmpeg/builds/")
    return False


def _bundled_resource(name):
    """Najde soubor zabalený vedle appky – funguje jak pro PyInstaller onedir
    (soubor leží přímo vedle .exe), tak pro onefile (soubor se při startu
    rozbalí do dočasného sys._MEIPASS)."""
    app_dir = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
    candidates = [app_dir / name]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / name)
    for c in candidates:
        if c.exists():
            return c
    return None

def find_ffmpeg():
    """Najde ffmpeg – nejdřív zabalený vedle appky (i s příponou .exe na
    Windows, onedir i onefile), pak v PATH."""
    name = "ffmpeg.exe" if platform.system() == "Windows" else "ffmpeg"
    found = _bundled_resource(name)
    if found:
        return str(found)
    return shutil.which("ffmpeg")

def find_ffprobe():
    """Najde ffprobe – nejdřív zabalený vedle appky (i s příponou .exe na
    Windows, onedir i onefile), pak v PATH."""
    name = "ffprobe.exe" if platform.system() == "Windows" else "ffprobe"
    found = _bundled_resource(name)
    if found:
        return str(found)
    return shutil.which("ffprobe")

def detect_vaapi_device():
    """Vrátí cestu k VAAPI render zařízení (typicky /dev/dri/renderD128)."""
    for i in range(128, 140):
        dev = f"/dev/dri/renderD{i}"
        if os.path.exists(dev):
            return dev
    return "/dev/dri/renderD128"

def detect_gpu():
    """
    Detekuje dostupné GPU enkodéry – cross-platform (Linux + Windows).

    Linux:
      AMD/Intel → VAAPI  (h264_vaapi/hevc_vaapi) přes /dev/dri/renderD128
      NVIDIA    → NVENC  (h264_nvenc/hevc_nvenc)

    Windows:
      AMD    → AMF   (h264_amf/hevc_amf)
      NVIDIA → NVENC (h264_nvenc/hevc_nvenc)
      Intel  → QSV   (h264_qsv/hevc_qsv)
    """
    available = {"cpu"}
    is_win = platform.system() == "Windows"
    ff = shutil.which("ffmpeg") or find_ffmpeg()
    if not ff:
        return available

    try:
        r = subprocess.run([ff, "-encoders"],
                           capture_output=True, text=True, timeout=10)
        enc = r.stdout + r.stderr
    except Exception:
        return available

    # NVIDIA NVENC – funguje na obou platformách
    if "h264_nvenc" in enc:
        available.add("nvidia")

    if is_win:
        # Windows: AMD = AMF, Intel = QSV
        if "h264_amf" in enc:
            available.add("amd")
        if "h264_qsv" in enc:
            available.add("intel")
    else:
        # Linux: AMD + Intel oba přes VAAPI
        has_vaapi = "h264_vaapi" in enc
        vaapi_dev = detect_vaapi_device()
        if has_vaapi and os.path.exists(vaapi_dev):
            gpu_vendor = "amd"  # výchozí
            try:
                import glob
                for sysf in glob.glob("/sys/class/drm/renderD*/device/vendor"):
                    vid = open(sysf).read().strip()
                    if vid == "0x8086":
                        gpu_vendor = "intel"; break
                    elif vid == "0x1002":
                        gpu_vendor = "amd";   break
            except Exception:
                pass
            available.add(gpu_vendor)

    return available


# Zpětná kompatibilita – alias
detect_gpu_linux = detect_gpu

FFMPEG       = find_ffmpeg()
FFPROBE      = find_ffprobe()
VAAPI_DEV    = detect_vaapi_device()
AVAIL_GPUS   = detect_gpu()

def get_custom_profiles_path():
    """Vrátí cestu k vlastním profilům – platform-aware."""
    if platform.system() == "Windows":
        base = Path(os.environ.get("APPDATA", Path.home())) / "MediaForge"
    else:
        xdg  = os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))
        base = Path(xdg) / "MediaForge"
    base.mkdir(parents=True, exist_ok=True)
    return base / "custom_profiles.json"

def load_custom_profiles():
    p = get_custom_profiles_path()
    try:
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}

def save_custom_profiles(profiles: dict):
    p = get_custom_profiles_path()
    try:
        p.write_text(json.dumps(profiles, ensure_ascii=False, indent=2), encoding="utf-8")
        return True
    except Exception:
        return False

def _config_dir():
    if platform.system() == "Windows":
        base = Path(os.environ.get("APPDATA", Path.home())) / "MediaForge"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))) / "MediaForge"
    base.mkdir(parents=True, exist_ok=True)
    return base

def load_audio_profiles():
    try:
        p = _config_dir() / "audio_profiles.json"
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
    except Exception:
        pass
    return {}

def save_audio_profiles(profiles: dict):
    try:
        (_config_dir() / "audio_profiles.json").write_text(
            json.dumps(profiles, ensure_ascii=False, indent=2), encoding="utf-8")
        return True
    except Exception:
        return False

def get_app_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).parent

def get_app_icon():
    """Načte ikonu – icon.png vedle skriptu/exe (onedir i onefile), nebo vygeneruje fallback."""
    for name in ("icon.png", "icon.ico"):
        path = _bundled_resource(name)
        if path is None:
            continue
        px = QPixmap(str(path))
        if not px.isNull():
            return QIcon(px)
    return _make_fallback_icon()

def _make_fallback_icon():
    """Vygeneruje ikonu programově pokud icon.png chybí."""
    S = 64
    px = QPixmap(S, S)
    px.fill(Qt.GlobalColor.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QBrush(QColor("#1a1a2e")))
    p.setPen(QPen(QColor("#FF6B00"), 2))
    p.drawRoundedRect(1, 1, S-2, S-2, 10, 10)
    # Bílá lišta
    p.setBrush(QBrush(QColor("white")))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(8, 9, S-16, 18, 3, 3)
    # Černé pruhy
    p.setBrush(QBrush(QColor("#141423")))
    sw = (S-16) // 7
    for i in range(0, 7, 2):
        p.drawRect(8 + i*sw, 9, sw, 18)
    # Oranžová linka
    p.setBrush(QBrush(QColor("#FF6B00")))
    p.drawRoundedRect(8, 6, S-16, 5, 2, 2)
    # Tělo
    p.setBrush(QBrush(QColor("#f0f0f5")))
    p.drawRoundedRect(8, 30, S-16, 26, 3, 3)
    # Play trojúhelník
    p.setBrush(QBrush(QColor("#FF6B00")))
    tri = QPolygon([QPoint(36, 36), QPoint(36, 50), QPoint(50, 43)])
    p.drawPolygon(tri)
    p.end()
    return QIcon(px)


# ══════════════════════════════════════════════════════════════════════════════
#  SIDEBAR  –  Fluent/Plasma styl s přepínačem témat
# ══════════════════════════════════════════════════════════════════════════════

APP_VERSION = "2.5.2"
APP_AUTHOR  = "Marek Chromý"

MODULES = [
    ("🎬", "Video",        "Konverze a komprese videa s GPU akcelerací"),
    ("🔤", "Titulky",      "Vypálení titulků přímo do obrazu s nastavením stylu"),
    ("🎵", "Audio",        "Konverze souborů i celých složek, profily, ID3 tagy"),
    ("📝", "MKV Titulky",  "Extrakce titulků z MKV souborů do SRT/ASS"),
    ("🌍", "Překlad",      "Překlad SRT titulků do jiného jazyka (Gemini, DeepL, Microsoft, Google)"),
    ("✂", "Ořez",         "Vystřihni část videa nebo spoj klipy – bez ztráty kvality"),
]


def paint_nav_icon(p, idx, x, y, size, color, width=1.8):
    """Čárové ikony modulů (mřížka 24×24) – kreslené QPainterem, bez QtSvg."""
    p.save()
    p.translate(x, y)
    p.scale(size / 24.0, size / 24.0)
    pen = QPen(QColor(color), width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    P = QPointF
    if idx == 0:      # Video
        p.drawRoundedRect(QRectF(3, 5, 18, 14), 3, 3)
        p.drawPolygon(QPolygonF([P(10, 9.5), P(10, 14.5), P(14.5, 12)]))
    elif idx == 1:    # Titulky
        p.drawRoundedRect(QRectF(3, 5, 18, 14), 3, 3)
        for a, b in (((7, 11), (10, 11)), ((13, 11), (17, 11)),
                     ((7, 15), (12, 15)), ((14, 15), (17, 15))):
            p.drawLine(P(*a), P(*b))
    elif idx == 2:    # Audio
        path = QPainterPath()
        path.moveTo(9, 18); path.lineTo(9, 6); path.lineTo(19, 4); path.lineTo(19, 16)
        p.drawPath(path)
        p.drawEllipse(P(6.5, 18), 2.5, 2.5)
        p.drawEllipse(P(16.5, 16), 2.5, 2.5)
    elif idx == 3:    # MKV Titulky (dokument)
        p.drawPolygon(QPolygonF([P(6, 3), P(14, 3), P(19, 8), P(19, 21), P(6, 21)]))
        p.drawPolyline(QPolygonF([P(14, 3), P(14, 8), P(19, 8)]))
        p.drawLine(P(9, 13), P(16, 13)); p.drawLine(P(9, 17), P(14, 17))
    elif idx == 5:    # Ořez (nůžky)
        p.drawEllipse(P(6, 6.5), 2.6, 2.6); p.drawEllipse(P(6, 17.5), 2.6, 2.6)
        p.drawLine(P(8.2, 8), P(20, 17)); p.drawLine(P(8.2, 16), P(20, 7))
    else:             # Překlad (glóbus)
        p.drawEllipse(P(12, 12), 9, 9)
        p.drawLine(P(3, 12), P(21, 12))
        for sgn in (1, -1):
            path = QPainterPath()
            path.moveTo(12, 3)
            path.cubicTo(12 + 3 * sgn, 6.5, 12 + 3 * sgn, 17.5, 12, 21)
            p.drawPath(path)
    p.restore()


# Barevné dlaždice modulů (gradient jako v AudioForge) – stejné ve všech motivech
NAV_TILES = [("#f43f5e", "#8b5cf6"),   # Video
             ("#eab308", "#f97316"),   # Titulky
             ("#0ea5e9", "#6366f1"),   # Audio
             ("#a855f7", "#ec4899"),   # MKV Titulky
             ("#38bdf8", "#2563eb"),   # Překlad
             ("#10b981", "#0ea5e9")]   # Ořez


def paint_tile(p, idx, x, y, size, radius=None):
    """Zaoblená dlaždice s gradientem, leskem a bílou ikonou modulu."""
    a, b = NAV_TILES[idx % len(NAV_TILES)]
    r = radius if radius is not None else size * 0.28
    g = QLinearGradient(x, y, x + size, y + size)
    g.setColorAt(0, QColor(a)); g.setColorAt(1, QColor(b))
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(g))
    p.drawRoundedRect(QRectF(x, y, size, size), r, r)
    # lesk na horní polovině
    gloss = QPainterPath()
    gloss.addRoundedRect(QRectF(x, y, size, size), r, r)
    clip = QPainterPath(); clip.addRect(QRectF(x, y, size, size * 0.48))
    p.setClipPath(gloss.intersected(clip))
    p.setBrush(QColor(255, 255, 255, 36))
    p.drawRect(QRectF(x, y, size, size * 0.48))
    p.restore()
    pad = size * 0.2
    paint_nav_icon(p, idx, x + pad, y + pad, size - 2 * pad, "#ffffff", 2.0)


def nav_tile_pixmap(idx, size=36):
    dpr = 2
    pm = QPixmap(size * dpr, size * dpr)
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    paint_tile(p, idx, 0, 0, size)
    p.end()
    return pm


class SidebarButton(QPushButton):
    def __init__(self, emoji, label, tooltip, index, parent=None):
        super().__init__(parent)
        self.index = index
        self._label = label
        self._active = False
        self.setToolTip(tooltip)
        self.setCheckable(True)
        self.setFixedHeight(46)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setStyleSheet('QPushButton{background:transparent;border:none;padding:0;min-height:46px;}')

    def _refresh_style(self, active):
        self._active = active
        self.update()

    def set_active(self, active):
        self._refresh_style(active)

    def apply_theme(self):
        self.update()

    def enterEvent(self, e):
        self.update(); super().enterEvent(e)

    def leaveEvent(self, e):
        self.update(); super().leaveEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        if self._active:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(C["card2"]))
            p.drawRoundedRect(QRectF(0, 0, w, h), 12, 12)
            p.setBrush(QColor(C["accent"]))
            p.drawRoundedRect(QRectF(0, 12, 3.5, h - 24), 1.75, 1.75)
            col = C["accent_text"]
        elif self.underMouse():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(C["card2"]))
            p.drawRoundedRect(QRectF(0, 0, w, h), 12, 12)
            col = C["text"]
        else:
            col = C["text2"]
        paint_tile(p, self.index, 12, (h - 28) / 2.0, 28)
        f = QFont(self.font())
        f.setPixelSize(14)
        f.setWeight(QFont.Weight.DemiBold if self._active else QFont.Weight.Medium)
        p.setFont(f)
        p.setPen(QColor(col))
        p.drawText(QRectF(52, 0, w - 58, h),
                   int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                   self._label)
        p.end()


class Sidebar(QWidget):
    module_selected = pyqtSignal(int)
    theme_changed   = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("sidebar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(int(C["sidebar_w"]))
        self._active_idx   = 0
        self._active_theme = _current_theme
        self._setup()

    def _setup(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 18, 14, 16)
        lay.setSpacing(0)

        # ── Logo ────────────────────────────────────────────────────────
        self.logo_w = QWidget()
        ll = QHBoxLayout(self.logo_w)
        ll.setContentsMargins(6, 2, 6, 18)
        ll.setSpacing(12)
        self.icon_lbl = QLabel()
        self.icon_lbl.setFixedSize(40, 40)
        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        title_col.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        self.logo_title = QLabel("MediaForge")
        self.logo_sub   = QLabel(f"Media Toolkit · v{APP_VERSION}")
        title_col.addWidget(self.logo_title)
        title_col.addWidget(self.logo_sub)
        ll.addWidget(self.icon_lbl)
        ll.addLayout(title_col, 1)
        lay.addWidget(self.logo_w)

        self.logo_sep = QFrame()          # zachováno kvůli kompatibilitě, skryté
        self.logo_sep.setFixedHeight(0)
        lay.addWidget(self.logo_sep)

        self.sec_lbl = QLabel("NÁSTROJE")
        lay.addWidget(self.sec_lbl)

        # ── Moduly ──────────────────────────────────────────────────────
        self.buttons = []
        navbox = QVBoxLayout()
        navbox.setSpacing(4)
        for i, (emoji, label, tooltip) in enumerate(MODULES):
            btn = SidebarButton(emoji, label, tooltip, i)
            btn.clicked.connect(lambda checked, idx=i: self._select(idx))
            navbox.addWidget(btn)
            self.buttons.append(btn)
        lay.addLayout(navbox)
        lay.addStretch()

        self.bottom_sep = QFrame()        # kompatibilita, skryté
        self.bottom_sep.setFixedHeight(0)
        lay.addWidget(self.bottom_sep)

        # ── Přepínač motivů ─────────────────────────────────────────────
        theme_card = QFrame()
        theme_card.setObjectName("sidecard")
        tl = QVBoxLayout(theme_card)
        tl.setContentsMargins(12, 10, 12, 12)
        tl.setSpacing(8)
        self.theme_title_lbl = QLabel("VZHLED")
        tl.addWidget(self.theme_title_lbl)
        self.theme_btns = {}              # kompatibilita (dřív segmenty)
        self.theme_combo = QComboBox()
        self.theme_combo.setToolTip("Vzhled aplikace – tmavý, šedý, světlý, Mušle, Retro 97, Jantar, Neon")
        for key, name in THEME_NAMES.items():
            self.theme_combo.addItem(name, key)
        self.theme_combo.currentIndexChanged.connect(
            lambda i: self._change_theme(self.theme_combo.itemData(i)))
        tl.addWidget(self.theme_combo)
        lay.addWidget(theme_card)
        lay.addSpacing(10)

        # ── Stav ffmpeg / GPU ───────────────────────────────────────────
        status_card = QFrame()
        status_card.setObjectName("sidecard")
        stl = QHBoxLayout(status_card)
        stl.setContentsMargins(14, 10, 12, 10)
        stl.setSpacing(12)
        self.status_dot = QLabel()
        self.status_dot.setFixedSize(9, 9)
        self.ffmpeg_lbl = QLabel("ffmpeg: hledám...")
        self.ffmpeg_lbl.setTextFormat(Qt.TextFormat.RichText)
        self.ffmpeg_lbl.setWordWrap(True)
        stl.addWidget(self.status_dot, 0, Qt.AlignmentFlag.AlignVCenter)
        stl.addWidget(self.ffmpeg_lbl, 1)
        lay.addWidget(status_card)

        self._ff_ok, self._ff_info = None, ""
        self._select(0)
        self._apply_styles()
        self._update_theme_btns()

    # ── vzhled ───────────────────────────────────────────────────────────
    def _draw_logo_icon(self):
        S = 40
        dpr = 2
        pm = QPixmap(S * dpr, S * dpr)
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        g = QLinearGradient(0, 0, S, S)
        g.setColorAt(0, QColor(C["accent"]))
        g.setColorAt(1, QColor(C["accent2"]))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(g))
        p.drawRoundedRect(QRectF(0, 0, S, S), 12, 12)
        paint_nav_icon(p, 0, 9, 9, 22, C["on_accent"], 2.0)
        p.end()
        self.icon_lbl.setPixmap(pm)

    def _apply_styles(self):
        self.setStyleSheet(
            f"#sidebar{{background-color:{C['sidebar_bg']};"
            f"border-right:1px solid {C['border']};}}"
            f"#sidebar QWidget{{background:transparent;}}"
            f"#sidebar QFrame#sidecard{{background-color:{C['card']};"
            f"border:1px solid {C['border']};border-radius:12px;}}"
            f"#sidebar QFrame#segwrap{{background-color:{C['field']};"
            f"border:1px solid {C['border']};border-radius:10px;}}"
        )
        self.logo_title.setStyleSheet(
            f"font-size:16px;font-weight:700;color:{C['text']};background:transparent;border:none;")
        self.logo_sub.setStyleSheet(
            f"font-size:12px;color:{C['muted']};background:transparent;border:none;")
        self.sec_lbl.setStyleSheet(
            f"font-size:11px;font-weight:700;color:{C['muted']};"
            f"padding:4px 10px 8px 10px;background:transparent;")
        self.theme_title_lbl.setStyleSheet(
            f"font-size:11px;font-weight:700;color:{C['muted']};background:transparent;border:none;")
        self._draw_logo_icon()
        self._render_status()

    def _render_status(self):
        if self._ff_ok is None:
            return
        if self._ff_ok:
            title, color = "ffmpeg OK", C["success"]
        else:
            title, color = "ffmpeg chybí!", C["error"]
        info = (f"<br><span style='color:{C['muted']};font-size:12px;'>{self._ff_info}</span>"
                if self._ff_info else "")
        self.ffmpeg_lbl.setText(
            f"<span style='color:{C['text']};font-weight:600;font-size:13px;'>{title}</span>{info}")
        self.ffmpeg_lbl.setStyleSheet("background:transparent;border:none;")
        self.status_dot.setStyleSheet(
            f"background:{color};border-radius:4px;border:none;")

    def _select(self, idx):
        for i, b in enumerate(self.buttons):
            b.set_active(i == idx)
        self._active_idx = idx
        self.module_selected.emit(idx)

    def _change_theme(self, key):
        if not key:
            return
        self._active_theme = key
        self.theme_changed.emit(key)

    def _update_theme_btns(self):
        i = self.theme_combo.findData(self._active_theme)
        if i >= 0 and i != self.theme_combo.currentIndex():
            self.theme_combo.blockSignals(True)
            self.theme_combo.setCurrentIndex(i)
            self.theme_combo.blockSignals(False)

    def set_ffmpeg(self, ok, gpu_info=""):
        self._ff_ok, self._ff_info = ok, gpu_info
        self._render_status()

    def apply_theme(self):
        self._apply_styles()
        for btn in self.buttons:
            btn.apply_theme()
        self._update_theme_btns()


# ══════════════════════════════════════════════════════════════════════════════
#  SPOLEČNÉ WIDGETY
# ══════════════════════════════════════════════════════════════════════════════

# ══════════════════════════════════════════════════════════════════════════════
#  KARTY SOUBORŮ – náhled, informace o médiu, odhad velikosti
# ══════════════════════════════════════════════════════════════════════════════

INFO_ROLE = Qt.ItemDataRole.UserRole + 10
KIND_ROLE = Qt.ItemDataRole.UserRole + 11
_THUMB_DIR = None

def _thumb_dir():
    global _THUMB_DIR
    if _THUMB_DIR is None:
        import tempfile
        _THUMB_DIR = Path(tempfile.gettempdir()) / "mediaforge_thumbs"
        _THUMB_DIR.mkdir(exist_ok=True)
    return _THUMB_DIR

def fmt_dur(sec):
    if not sec or sec <= 0: return "–"
    sec = int(round(sec)); h, r = divmod(sec, 3600); m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"

def fmt_size(b):
    if b is None: return "–"
    for unit, div in (("GB", 1 << 30), ("MB", 1 << 20), ("kB", 1 << 10)):
        if b >= div: return f"{b/div:.1f} {unit}" if unit != "kB" else f"{b/div:.0f} {unit}"
    return f"{int(b)} B"

_CODEC_NAMES = {"h264": "H.264", "hevc": "H.265", "av1": "AV1", "vp9": "VP9", "mpeg4": "MPEG-4",
                "mpeg2video": "MPEG-2", "wmv3": "WMV", "vc1": "VC-1", "aac": "AAC", "mp3": "MP3",
                "ac3": "AC3", "eac3": "E-AC3", "dts": "DTS", "flac": "FLAC", "opus": "Opus",
                "vorbis": "Vorbis", "wmav2": "WMA", "pcm_s16le": "WAV", "alac": "ALAC", "truehd": "TrueHD"}

def probe_media(path):
    """ffprobe → slovník s délkou, rozlišením, kodeky, bitratem. Nikdy nevyhodí výjimku."""
    info = {"size": None, "duration": None, "w": None, "h": None, "vcodec": "", "acodec": "",
            "fps": None, "vbr": None, "abr": None, "sr": None, "ch": None, "subs": 0, "atracks": 0}
    try: info["size"] = os.path.getsize(path)
    except OSError: pass
    if not FFPROBE: return info
    try:
        r = subprocess.run([FFPROBE, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", path],
                           capture_output=True, text=True, timeout=25)
        d = json.loads(r.stdout or "{}")
    except Exception:
        return info
    fmt = d.get("format", {})
    try: info["duration"] = float(fmt.get("duration"))
    except (TypeError, ValueError): pass
    total_br = None
    try: total_br = float(fmt.get("bit_rate"))
    except (TypeError, ValueError): pass
    for st in d.get("streams", []):
        t = st.get("codec_type")
        if t == "video" and not info["vcodec"] and st.get("disposition", {}).get("attached_pic", 0) != 1:
            info["vcodec"] = st.get("codec_name", "")
            info["w"], info["h"] = st.get("width"), st.get("height")
            try:
                a, b = st.get("avg_frame_rate", "0/1").split("/"); info["fps"] = float(a) / float(b) if float(b) else None
            except Exception: pass
            try: info["vbr"] = float(st.get("bit_rate"))
            except (TypeError, ValueError): pass
            if info["duration"] is None:
                try: info["duration"] = float(st.get("duration"))
                except (TypeError, ValueError): pass
        elif t == "audio":
            info["atracks"] += 1
            if not info["acodec"]:
                info["acodec"] = st.get("codec_name", "")
                try: info["abr"] = float(st.get("bit_rate"))
                except (TypeError, ValueError): pass
                try: info["sr"] = int(st.get("sample_rate"))
                except (TypeError, ValueError): pass
                info["ch"] = st.get("channels")
        elif t == "subtitle":
            info["subs"] += 1
    if info["vbr"] is None and total_br and info["vcodec"]:
        info["vbr"] = max(total_br - (info["abr"] or 128000), total_br * 0.5)
    if info["abr"] is None and total_br and not info["vcodec"]:
        info["abr"] = total_br
    return info

def media_meta_line(info, kind):
    """Řádek pod názvem souboru: rozlišení · kodek · délka · velikost."""
    if not info: return ""
    parts = []
    if kind == "video":
        if info.get("w"): parts.append(f"{info['w']}×{info['h']}")
        if info.get("vcodec"): parts.append(_CODEC_NAMES.get(info["vcodec"], info["vcodec"].upper()))
        if info.get("fps"): parts.append(f"{info['fps']:.0f} fps")
        if info.get("atracks"): parts.append(f"🔊{info['atracks']}")
        if info.get("subs"): parts.append(f"💬{info['subs']}")
    elif kind == "audio":
        if info.get("acodec"): parts.append(_CODEC_NAMES.get(info["acodec"], info["acodec"].upper()))
        if info.get("abr"): parts.append(f"{int(info['abr']/1000)} kbps")
        if info.get("sr"): parts.append(f"{info['sr']/1000:g} kHz")
    elif kind == "translate":
        if info.get("cues") is not None: parts.append(f"{info['cues']} titulků")
        if info.get("last"): parts.append(f"délka {fmt_dur(info['last'])}")
    elif kind == "mkv":
        if info.get("w"): parts.append(f"{info['w']}×{info['h']}")
        if info.get("subs") is not None: parts.append(f"{info['subs']} titulků")
    if info.get("duration"): parts.append(fmt_dur(info["duration"]))
    if info.get("size") is not None: parts.append(fmt_size(info["size"]))
    return "  ·  ".join(parts)

def make_thumb(path, duration):
    """Miniatura videa (jpg) z ~10 % délky; cache podle cesty+mtime."""
    if not FFMPEG: return None
    try:
        key = hashlib.sha1(f"{path}|{os.path.getmtime(path)}".encode()).hexdigest()[:16]
    except OSError:
        return None
    out = _thumb_dir() / f"{key}.jpg"
    if out.exists(): return str(out)
    t = max(0.0, min((duration or 0) * 0.1, 60.0))
    try:
        subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", path, "-frames:v", "1",
                        "-vf", "scale=240:-2", "-q:v", "4", str(out)], capture_output=True, timeout=30)
    except Exception:
        return None
    return str(out) if out.exists() else None


class MediaInfoWorker(QThread):
    info_ready = pyqtSignal(str, object, str)      # cesta, info, miniatura

    def __init__(self, paths, kind):
        super().__init__()
        self.paths, self.kind = list(paths), kind

    def run(self):
        for p in self.paths:
            info = probe_media(p)
            thumb = make_thumb(p, info.get("duration")) if self.kind in ("video", "mkv") and info.get("vcodec") else ""
            self.info_ready.emit(p, info, thumb or "")


KIND_TILE = {"video": 0, "srt": 1, "audio": 2, "mkv": 3, "translate": 4, "trim": 5}


class FileCardDelegate(QStyledItemDelegate):
    """Vykreslí položku seznamu jako kartu: miniatura, název, informace o souboru."""
    H = 78

    def __init__(self, parent, kind="video"):
        super().__init__(parent)
        self.kind = kind

    def sizeHint(self, option, index):
        return QSize(option.rect.width(), self.H)

    def paint(self, p, option, index):
        lst = self.parent()
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(option.rect).adjusted(2, 4, -2, -4)
        sel = bool(option.state & QStyle.StateFlag.State_Selected)
        hov = bool(option.state & QStyle.StateFlag.State_MouseOver)
        p.setPen(QPen(QColor(C["accent"] if sel else (C["border2"] if hov else C["border"])), 1.2))
        p.setBrush(QColor(C["accent_dim"] if sel else (C["card2"] if hov else C["field"])))
        p.drawRoundedRect(r, 14, 14)

        path = index.data(Qt.ItemDataRole.ToolTipRole) or ""
        data = index.data(INFO_ROLE) or {}
        info = data.get("info")
        thumb = data.get("pix")
        # miniatura / dlaždice
        th_h = r.height() - 16
        th_w = th_h * 16 / 9 if self.kind in ("video", "mkv") else th_h
        tr = QRectF(r.x() + 10, r.y() + 8, th_w, th_h)
        if thumb is not None and not thumb.isNull():
            clip = QPainterPath(); clip.addRoundedRect(tr, 9, 9)
            p.setClipPath(clip)
            sc = thumb.scaled(int(tr.width() * 2), int(tr.height() * 2),
                              Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            sx = (sc.width() - tr.width() * 2) / 2; sy = (sc.height() - tr.height() * 2) / 2
            p.drawPixmap(tr, sc, QRectF(sx, sy, tr.width() * 2, tr.height() * 2))
            p.setClipping(False)
            if info and info.get("duration"):                       # štítek s délkou
                f = QFont(lst.font()); f.setPixelSize(10); f.setBold(True); p.setFont(f)
                txt = fmt_dur(info["duration"]); w = QFontMetricsF(f).horizontalAdvance(txt) + 10
                br = QRectF(tr.right() - w - 4, tr.bottom() - 18, w, 14)
                p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(0, 0, 0, 170)); p.drawRoundedRect(br, 6, 6)
                p.setPen(QColor("#ffffff")); p.drawText(br, int(Qt.AlignmentFlag.AlignCenter), txt)
        else:
            sz = min(tr.width(), tr.height())
            paint_tile(p, KIND_TILE.get(self.kind, 0), tr.x() + (tr.width() - sz) / 2, tr.y(), sz, radius=10)
        # texty
        x = tr.right() + 16
        w = r.right() - x - 14
        title = index.data(Qt.ItemDataRole.DisplayRole) or Path(path).name
        fb = index.data(Qt.ItemDataRole.ForegroundRole)
        col = fb.color() if fb is not None and hasattr(fb, "color") and fb.style() != Qt.BrushStyle.NoBrush else None
        f = QFont(lst.font()); f.setPixelSize(14); f.setBold(True); p.setFont(f)
        p.setPen(col if col is not None else QColor(C["accent_text"] if sel else C["text"]))
        fm = QFontMetricsF(f)
        p.drawText(QRectF(x, r.y() + 12, w, 22), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                   fm.elidedText(title, Qt.TextElideMode.ElideMiddle, w))
        meta = media_meta_line(info, self.kind) if info else ("Načítám informace…" if self.kind in ("video", "audio", "mkv") else "")
        if not meta and path:
            meta = str(Path(path).parent)
        badge = index.data(Qt.ItemDataRole.UserRole + 20)
        if badge and self.kind == "video":
            meta = (meta + "  ·  " if meta else "") + "audio:" + badge.replace(" 🔊", "").strip()
        f2 = QFont(lst.font()); f2.setPixelSize(12); p.setFont(f2)
        p.setPen(QColor(C["muted"]))
        fm2 = QFontMetricsF(f2)
        p.drawText(QRectF(x, r.y() + 36, w, 20), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                   fm2.elidedText(meta, Qt.TextElideMode.ElideRight, w))
        p.restore()


def use_cards(lst, kind):
    """Přepne QListWidget na zobrazení karet (bez QSS rámečků položek)."""
    lst.setItemDelegate(FileCardDelegate(lst, kind))
    lst.setMouseTracking(True)
    lst.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    lst.setProperty("cards", True)


def load_speed_stats():
    try: return json.loads((_config_dir() / "encode_speed.json").read_text(encoding="utf-8"))
    except Exception: return {}

def record_speed(key, x):
    """Zapamatuje rychlost kódování (násobek reálného času) – klouzavý průměr."""
    d = load_speed_stats()
    d[key] = round(0.6 * d[key] + 0.4 * x, 3) if key in d else round(x, 3)
    try: (_config_dir() / "encode_speed.json").write_text(json.dumps(d), encoding="utf-8")
    except Exception: pass

def estimate_video(info, st):
    """Orientační odhad velikosti výstupu (bajty) pro jeden soubor. None = nelze odhadnout."""
    dur = info.get("duration")
    if not dur: return None
    src_h = info.get("h") or 1080
    res_h = {"4K": 2160, "1080": 1080, "720p": 720, "480p": 480}
    out_h = src_h
    for k, v in res_h.items():
        if st.get("resolution", "").startswith(k) or (k == "1080" and st.get("resolution", "").startswith("1080p")):
            out_h = min(v, src_h)
    pix = (out_h / src_h) ** 2
    if st.get("bitrate", 0) > 0:
        v = st["bitrate"] * 1000.0
    else:
        base = info.get("vbr") or 4_000_000.0
        factor = 0.55 * 2 ** ((23 - st.get("crf", 23)) / 6.0)
        c = st.get("codec", "h264")
        if c == "h265": factor *= 0.65
        elif c in ("xvid", "divx"): factor *= 1.4
        if info.get("vcodec") in ("hevc", "av1", "vp9") and c == "h264": factor *= 1.5
        if info.get("vcodec") == "h264" and c == "h265": factor *= 1.15
        v = min(base * factor * pix, base * 1.3 * pix)
        v = max(v, 150_000.0)
    mode = st.get("audio_mode", "")
    if mode == "strip": a = 0.0
    elif mode == "copy": a = (info.get("abr") or 160_000.0) * max(1, info.get("atracks", 1))
    else:
        try: a = float(re.sub(r"\D", "", st.get("audio_br", "192k")) or 192) * 1000
        except ValueError: a = 192_000.0
    return (v + a) / 8.0 * dur


class DropList(QListWidget):
    """QListWidget s podporou drag & drop."""
    files_dropped = pyqtSignal(list)

    def __init__(self, exts=None, kind="video"):
        super().__init__()
        self.exts = exts or set()
        self.kind = kind
        self.infos = {}
        self._workers = []
        use_cards(self, kind)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        # POZOR: setDragDropMode(NoDragDrop) vypíná přijímání dropů, proto až PO něm
        self.setDragDropMode(QAbstractItemView.DragDropMode.NoDragDrop)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.placeholder = "Přetáhni soubory sem nebo klikni na Přidat…"

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.count() == 0 and self.placeholder:
            p = QPainter(self.viewport())
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            r = QRectF(self.viewport().rect()).adjusted(10, 10, -10, -10)
            pen = QPen(QColor(C["border2"]), 1.5, Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.setBrush(QColor(C["accent_dim"]))
            p.drawRoundedRect(r, 12, 12)
            p.setPen(QColor(C["muted"]))
            f = QFont(self.font()); f.setPixelSize(14); p.setFont(f)
            p.drawText(r, int(Qt.AlignmentFlag.AlignCenter), self.placeholder)
            p.end()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls(): e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls(): e.acceptProposedAction()

    def dropEvent(self, e):
        self.ingest(expand_paths([u.toLocalFile() for u in e.mimeData().urls()]))
        e.acceptProposedAction()

    info_ready = pyqtSignal(str)

    def request_info(self, paths):
        """Na pozadí načte informace a miniatury; karty se překreslí samy."""
        todo = [p for p in paths if p not in self.infos]
        if not todo: return
        w = MediaInfoWorker(todo, self.kind)
        w.info_ready.connect(self._on_info)
        w.finished.connect(lambda w=w: self._workers.remove(w) if w in self._workers else None)
        self._workers.append(w); w.start()

    def _on_info(self, path, info, thumb):
        self.infos[path] = info
        pix = QPixmap(thumb) if thumb else None
        for i in range(self.count()):
            it = self.item(i)
            if it.toolTip() == path:
                it.setData(INFO_ROLE, {"info": info, "pix": pix}); break
        self.viewport().update()
        self.info_ready.emit(path)

    def ingest(self, paths):
        """Vyfiltruje podle přípon a vyšle files_dropped."""
        ok = [p for p in paths if not self.exts or Path(p).suffix.lower() in self.exts]
        if ok:
            self.files_dropped.emit(ok)


def expand_paths(raw):
    """Soubory zůstanou, složky se rozbalí rekurzivně na soubory."""
    out = []
    for p in raw:
        if os.path.isfile(p):
            out.append(p)
        elif os.path.isdir(p):
            out.extend(str(f) for f in sorted(Path(p).rglob("*")) if f.is_file())
    return out


def make_outdir_row(parent, key=None):
    """Vrátí (widget, getter) pro výběr výstupní složky."""
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lbl = QLabel("Výstup: stejná složka jako zdroj")
    lbl.setObjectName("muted")
    lbl.setWordWrap(True)
    btn = QPushButton("📁 Změnit…")
    btn.setMaximumWidth(100)
    reset_btn = QPushButton("↩")
    reset_btn.setMaximumWidth(36)
    reset_btn.setToolTip("Vrátit na zdrojovou složku")
    lay.addWidget(lbl, 1)
    lay.addWidget(btn)
    lay.addWidget(reset_btn)

    state = {"dir": ""}

    def pick():
        d = _pick_dir(parent, "Výstupní složka", state["dir"] or (load_outdir(key) if key else ""))
        if d:
            state["dir"] = d
            lbl.setText(f"Výstup: {d}")
            if key: save_outdir(key, d)

    def reset():
        state["dir"] = ""
        lbl.setText("Výstup: stejná složka jako zdroj")
        if key: save_outdir(key, "")

    def set_dir(d):
        """Nastav výstupní složku programově (pro načtení profilu)."""
        if d:
            state["dir"] = d
            lbl.setText(f"Výstup: {d}")
        else:
            reset()

    btn.clicked.connect(pick)
    reset_btn.clicked.connect(reset)
    if key:                                   # obnov naposledy použitou složku
        d0 = load_outdir(key)
        if d0:
            state["dir"] = d0
            lbl.setText(f"Výstup: {d0}")
    # Vrátí (widget, getter, setter)
    return w, lambda: state["dir"], set_dir




_EMOJI_PREFIX = re.compile(
    "^[\\s⌀-⏿☀-➿⬀-⯿️‍\U0001f000-\U0001faff]+")


def strip_emoji(text):
    """Odstraní úvodní emoji (ponechá ▶, ↩ a podobné funkční znaky)."""
    return _EMOJI_PREFIX.sub("", text)


def crf_with_slider(spin):
    """Posuvník synchronizovaný s číselným polem CRF (hodnota zůstává v QSpinBoxu)."""
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(12)
    sl = QSlider(Qt.Orientation.Horizontal)
    sl.setRange(spin.minimum(), spin.maximum())
    sl.setValue(spin.value())
    spin.setFixedWidth(84)
    lay.addWidget(sl, 1)
    lay.addWidget(spin)
    sl.valueChanged.connect(spin.setValue)
    spin.valueChanged.connect(lambda v: sl.setValue(v) if sl.value() != v else None)
    return w


def polish_ui(root):
    """Sjednocení vzhledu: ikony v tlačítkách/kartách nahrazuje čistý text,
    názvy karet jsou VELKÝMI písmeny. Funkce ani signály se nemění."""
    for b in root.findChildren(QPushButton):
        t = b.text()
        if t and not t.startswith("⬤"):          # ⬤ = barevný puntík
            new = strip_emoji(t)
            if new and new != t:
                b.setText(new)
    for g in root.findChildren(QGroupBox):
        g.setTitle(strip_emoji(g.title()).upper())


def page_header(title, subtitle=""):
    """Hlavička stránky: barevná dlaždice modulu + velký nadpis + podtitulek."""
    idx = next((i for i, m in enumerate(MODULES) if title.lstrip().startswith(m[0])), None)
    w = QWidget()
    w.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
    row = QHBoxLayout(w)
    row.setContentsMargins(36, 26, 36, 14)
    row.setSpacing(16)
    if idx is not None:
        ic = QLabel()
        ic.setPixmap(nav_tile_pixmap(idx, 46))
        ic.setFixedSize(46, 46)
        row.addWidget(ic, 0, Qt.AlignmentFlag.AlignVCenter)
    col = QVBoxLayout()
    col.setSpacing(2)
    t = QLabel(strip_emoji(title))
    t.setObjectName("title")
    col.addWidget(t)
    if subtitle:
        sub = QLabel(subtitle.strip(" •"))
        sub.setObjectName("subtitle")
        col.addWidget(sub)
    row.addLayout(col, 1)
    return w


# ══════════════════════════════════════════════════════════════════════════════
#  MODUL 1 – VIDEO CONVERTER
# ══════════════════════════════════════════════════════════════════════════════

VIDEO_EXTS = {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".m4v", ".flv", ".ts", ".webm", ".3gp"}

# ── Video profily ─────────────────────────────────────────────────────────────
# Každý profil: (popis, codec, kontejner, crf, bitrate, preset, rozlišení)
VIDEO_PROFILES = {
    "— Vlastní nastavení —": None,
    "📱 Mobil / Web  (H264, 720p, rychlý)": {
        "codec": "h264", "container": "mp4", "crf": 28, "bitrate": 0,
        "preset": "fast", "resolution": "720p (1280×720)",
    },
    "⚖ Vyvážená kvalita  (H264, 1080p)": {
        "codec": "h264", "container": "mp4", "crf": 23, "bitrate": 0,
        "preset": "medium", "resolution": "1080p (1920×1080)",
    },
    "🎯 Vysoká kvalita  (H264, 1080p, pomalý)": {
        "codec": "h264", "container": "mp4", "crf": 18, "bitrate": 0,
        "preset": "slow", "resolution": "1080p (1920×1080)",
    },
    "🗜 Malý soubor  (H265, 720p)": {
        "codec": "h265", "container": "mkv", "crf": 28, "bitrate": 0,
        "preset": "medium", "resolution": "720p (1280×720)",
    },
    "🗄 Archivace  (H265, original, CRF 20)": {
        "codec": "h265", "container": "mkv", "crf": 20, "bitrate": 0,
        "preset": "slow", "resolution": "Original",
    },
    "📺 4K HDR archiv  (H265, 4K, CRF 18)": {
        "codec": "h265", "container": "mkv", "crf": 18, "bitrate": 0,
        "preset": "slow", "resolution": "4K (3840×2160)",
    },
    "⚡ Rychlá komprese  (H264, original)": {
        "codec": "h264", "container": "mp4", "crf": 26, "bitrate": 0,
        "preset": "veryfast", "resolution": "Original",
    },
    "🎬 YouTube upload  (H264, 1080p, 8Mbps)": {
        "codec": "h264", "container": "mp4", "crf": 0, "bitrate": 8000,
        "preset": "slow", "resolution": "1080p (1920×1080)",
    },
    "📡 Streaming  (H264, 720p, 3Mbps)": {
        "codec": "h264", "container": "mp4", "crf": 0, "bitrate": 3000,
        "preset": "fast", "resolution": "720p (1280×720)",
    },
    "📼 XviD kompatibilita  (AVI, 1500kbps)": {
        "codec": "xvid", "container": "avi", "crf": 4, "bitrate": 1500,
        "preset": "medium", "resolution": "Original",
    },
    "📼 DivX / přehrávač  (AVI, 720p)": {
        "codec": "divx", "container": "avi", "crf": 4, "bitrate": 1200,
        "preset": "medium", "resolution": "720p (1280×720)",
    },
}


# ── Audio stopy po souborech (preferuje češtinu) ──────────────────────────────
_CZ_LANGS = {"cs","cze","ces","cz","czech","česky","cesky"}

def probe_audio_streams(path):
    """Vrátí seznam audio stop souboru: [{index,codec,lang,title,ch,sr,br,default}]."""
    if not FFPROBE: return []
    try:
        r = subprocess.run([FFPROBE,"-v","quiet","-print_format","json","-show_streams",
                            "-select_streams","a",path],
                           capture_output=True, text=True, timeout=20)
        data = json.loads(r.stdout or "{}")
    except Exception:
        return []
    out = []
    for st in data.get("streams", []):
        if st.get("codec_type") != "audio": continue
        tg = {k.lower(): v for k, v in (st.get("tags") or {}).items()}
        out.append({"index": st.get("index"), "codec": st.get("codec_name","?"),
                    "lang": (tg.get("language") or "und").lower(),
                    "title": tg.get("title",""), "ch": st.get("channels","?"),
                    "sr": st.get("sample_rate","?"), "br": st.get("bit_rate",""),
                    "default": bool((st.get("disposition") or {}).get("default"))})
    return out

def is_czech_stream(st):
    if st["lang"] in _CZ_LANGS: return True
    t = (st.get("title") or "").lower()
    return bool(re.search(r"\b(czech|česk|cesk|cz|cs)\b|dabing cz|český dabing", t))

def auto_audio_pick(streams):
    """Indexy stop k zachování: jen české (pokud existují), jinak všechny."""
    cz = [st["index"] for st in streams if is_czech_stream(st)]
    return cz if cz else [st["index"] for st in streams]

class AudioProbeThread(QThread):
    probed = pyqtSignal(str, list)
    def __init__(self, paths):
        super().__init__(); self.paths = list(paths)
    def run(self):
        for p in self.paths:
            self.probed.emit(p, probe_audio_streams(p))


class AudioSelMixin:
    """Výběr audio stop po souborech (preferuje češtinu). Stránka dodá:
    self._as_list (QListWidget), _as_chk (QCheckBox), _as_lbl (QLabel),
    _as_paths() → seznam videí, _as_current() → vybrané video nebo None."""
    def _as_init(self):
        self._a_streams = {}; self._a_sel = {}; self._a_manual = set(); self._a_threads = []
        self._as_list.itemChanged.connect(self._as_item_changed)
        self._as_chk.toggled.connect(self._as_cz_toggled)

    def _as_default(self, streams):
        if not streams: return []
        return auto_audio_pick(streams) if self._as_chk.isChecked() else [st["index"] for st in streams]

    def _as_probe(self, paths):
        paths = [p for p in paths if p not in self._a_streams]
        if not paths: return
        t = AudioProbeThread(paths); t.probed.connect(self._as_probed)
        t.finished.connect(lambda t=t: self._a_threads.remove(t) if t in self._a_threads else None)
        self._a_threads.append(t); t.start()

    def _as_probed(self, path, streams):
        if path not in self._as_paths(): return
        self._a_streams[path] = streams
        if path not in self._a_manual: self._a_sel[path] = self._as_default(streams)
        if self._as_current() == path: self._as_show(path)
        self._as_badge(path)

    def _as_badge(self, path):
        st = self._a_streams.get(path) or []
        sel = set(self._a_sel.get(path, []))
        txt = ",".join(x["lang"] for x in st if x["index"] in sel)
        for r, (v, _s) in enumerate(self.video_files):
            if v == path and self.pair_table.item(r, 0):
                base = Path(v).name
                self.pair_table.item(r, 0).setText(f"{base}  🔊 {txt}" if txt else base)

    def _as_selected(self):
        path = self._as_current()
        if not path:
            self._as_list.clear(); self._as_lbl.setText("Klikni na řádek v tabulce – zobrazí se stopy jeho videa."); return
        if path in self._a_streams: self._as_show(path)
        else:
            self._as_lbl.setText(f"{Path(path).name}: načítám stopy…"); self._as_list.clear(); self._as_probe([path])

    def _as_show(self, path):
        streams = self._a_streams.get(path, []); sel = set(self._a_sel.get(path, []))
        self._as_list.blockSignals(True); self._as_list.clear()
        self._as_lbl.setText(f"{Path(path).name}: " + (f"{len(streams)} stop" if streams else "žádné audio stopy"))
        for st in streams:
            br = f", {int(st['br'])//1000}kbps" if str(st["br"]).isdigit() else ""
            lbl = f"{'🇨🇿 ' if is_czech_stream(st) else ''}Stopa {st['index']}: {st['codec'].upper()} [{st['lang']}] {st['ch']}ch/{st['sr']}Hz{br}"
            if st["title"]: lbl += f"  – {st['title']}"
            it = QListWidgetItem(lbl)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if st["index"] in sel else Qt.CheckState.Unchecked)
            it.setData(Qt.ItemDataRole.UserRole, st["index"]); self._as_list.addItem(it)
        self._as_list.blockSignals(False)

    def _as_item_changed(self, _it):
        path = self._as_current()
        if not path: return
        self._a_sel[path] = [self._as_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self._as_list.count())
                             if self._as_list.item(i).checkState() == Qt.CheckState.Checked]
        self._a_manual.add(path); self._as_badge(path)

    def _as_set_current(self, how):
        path = self._as_current()
        if not path:
            QMessageBox.information(self, "Vyber soubor", "Nejdřív klikni na řádek v tabulce."); return
        streams = self._a_streams.get(path)
        if streams is None: self._as_probe([path]); return
        self._a_sel[path] = auto_audio_pick(streams) if how == "cz" else [x["index"] for x in streams]
        self._a_manual.add(path); self._as_show(path); self._as_badge(path)

    def _as_cz_all(self):
        self._a_manual.clear()
        for p, st in self._a_streams.items():
            self._a_sel[p] = auto_audio_pick(st); self._as_badge(p)
        self._as_probe(self._as_paths())
        path = self._as_current()
        if path in self._a_streams: self._as_show(path)

    def _as_cz_toggled(self, on):
        for p, st in self._a_streams.items():
            if p in self._a_manual: continue
            self._a_sel[p] = self._as_default(st); self._as_badge(p)
        path = self._as_current()
        if path in self._a_streams: self._as_show(path)

    def _as_maps_for(self, path):
        streams = self._a_streams.get(path)
        if streams is None:
            streams = probe_audio_streams(path); self._a_streams[path] = streams
            if path not in self._a_sel: self._a_sel[path] = self._as_default(streams)
        sel = self._a_sel.get(path)
        if not streams or not sel or len(sel) == len(streams): return ["-map", "0:a?"]
        maps = []
        for idx in sel: maps += ["-map", f"0:{idx}"]
        for n in range(len(sel)): maps += [f"-disposition:a:{n}", "default" if n == 0 else "0"]
        return maps

    def _as_maps_by_file(self):
        return {p: self._as_maps_for(p) for p in self._as_paths()}


class VideoWorker(QThread):
    progress    = pyqtSignal(float, float, float)   # pct, fps, eta
    log         = pyqtSignal(str)
    file_done   = pyqtSignal(int, bool, str)
    all_done    = pyqtSignal()

    def __init__(self, files, settings, ffmpeg):
        super().__init__()
        self.files = files; self.settings = settings; self.ffmpeg = ffmpeg
        self._stop = False; self._proc = None

    def stop(self):
        self._stop = True
        if self._proc:
            try: self._proc.terminate()
            except: pass

    def _get_duration(self, path):
        ffprobe = self.ffmpeg.replace("ffmpeg", "ffprobe")
        try:
            r = subprocess.run([ffprobe, "-v", "quiet", "-print_format", "json",
                                "-show_format", path], capture_output=True, text=True, timeout=10)
            d = json.loads(r.stdout)
            return float(d.get("format", {}).get("duration", 0))
        except: return 0

    def _build_cmd(self, src, dst):
        """
        Sestaví ffmpeg příkaz. VAAPI (AMD/Intel) na Linuxu vyžaduje specifické pořadí:

        H264 VAAPI (funkční na Fedora/AMD):
          ffmpeg -y -vaapi_device /dev/dri/renderD128 \
            -i input.mp4 \
            -vf 'format=nv12,hwupload'       (bez scale: jen format+hwupload)
            -c:v h264_vaapi -b:v 1200k \
            -c:a copy -map 0:v:0 -map 0:a? output.mp4

        S změnou rozlišení (scale musí být PŘED hwupload, jako CPU filtr):
          -vf 'scale=1280:720:force_original_aspect_ratio=decrease,format=nv12,hwupload'

        Klíčové chyby které toto opravuje:
          - "invalid VASurfaceID" → chyběl format=nv12 před hwupload
          - "scale_vaapi" selhal → scale_vaapi vyžaduje hw frame, scale CPU je bezpečnější
          - "-qp" konflikt s "-b:v" → nelze kombinovat, použij jen jedno
        """
        s = self.settings
        codec   = s["codec"]
        gpu     = s["gpu"]
        vaapi_dev = s.get("vaapi_dev", VAAPI_DEV)

        is_win = platform.system() == "Windows"
        enc_map = {
            # NVIDIA NVENC – obě platformy
            ("h264","nvidia"): "h264_nvenc",
            ("h265","nvidia"): "hevc_nvenc",
            # AMD: Windows = AMF, Linux = VAAPI
            ("h264","amd"):    "h264_amf"  if is_win else "h264_vaapi",
            ("h265","amd"):    "hevc_amf"  if is_win else "hevc_vaapi",
            # Intel: Windows = QSV, Linux = VAAPI
            ("h264","intel"):  "h264_qsv"  if is_win else "h264_vaapi",
            ("h265","intel"):  "hevc_qsv"  if is_win else "hevc_vaapi",
            # CPU
            ("h264","cpu"):    "libx264",
            ("h265","cpu"):    "libx265",
            # XviD/DivX – vždy CPU
            ("xvid","nvidia"): "libxvid", ("xvid","amd"): "libxvid",
            ("xvid","intel"):  "libxvid", ("xvid","cpu"): "libxvid",
            ("divx","nvidia"): "libxvid", ("divx","amd"): "libxvid",
            ("divx","intel"):  "libxvid", ("divx","cpu"): "libxvid",
        }
        encoder   = enc_map.get((codec, gpu), "libx264")
        use_vaapi = encoder in ("h264_vaapi", "hevc_vaapi")
        use_amf   = encoder in ("h264_amf",   "hevc_amf")
        use_qsv   = encoder in ("h264_qsv",   "hevc_qsv")

        res_map = {
            "4K (3840×2160)":    "3840:2160",
            "1080p (1920×1080)": "1920:1080",
            "720p (1280×720)":   "1280:720",
            "480p (854×480)":    "854:480",
            "Original":          "",
        }
        scale = res_map.get(s.get("resolution", "Original"), "")

        # ── Sestavení příkazu ─────────────────────────────────────────────────

        if use_vaapi:
            hdr_active = s.get("hdr_sdr", False)
            if hdr_active:
                # HDR→SDR: VAAPI nemůže dekódovat HDR pixel formát (invalid VASurfaceID)
                # Řešení: SW dekódování (-i bez hwaccel) + CPU tonemapping + HW enkódování
                # Inicializace VAAPI přes -init_hw_device místo -vaapi_device před -i
                cmd = [self.ffmpeg, "-y",
                       "-init_hw_device", f"vaapi=va:{vaapi_dev}",
                       "-filter_hw_device", "va",
                       "-i", src]
            else:
                # Standardní VAAPI: HW dekódování i enkódování
                cmd = [self.ffmpeg, "-y", "-vaapi_device", vaapi_dev, "-i", src]

            vf_parts = []
            if scale:
                vf_parts.append(f"scale={scale}:force_original_aspect_ratio=decrease")
            if hdr_active:
                # CPU tonemapping – konvertuje HDR→SDR, výstup je yuv420p
                vf_parts += ["zscale=t=linear:npl=100","format=gbrpf32le",
                             "zscale=p=bt709","tonemap=hable:desat=0",
                             "zscale=t=bt709:m=bt709:r=tv","format=yuv420p"]
                # hwupload nahraje yuv420p frame na GPU pro enkódování
                vf_parts.append("hwupload")
            else:
                # Standardní cesta: format=nv12 pak hwupload
                vf_parts.append("format=nv12")
                vf_parts.append("hwupload")
            cmd += ["-vf", ",".join(vf_parts)]

            cmd += ["-c:v", encoder]

            # Kvalita: VAAPI nepodporuje CRF.
            # Možnosti: -b:v (bitrate) nebo -global_quality (0–51, nižší = lepší)
            # NIKDY nekombinuj -b:v a -global_quality/-qp zároveň
            if s.get("bitrate", 0) > 0:
                cmd += ["-b:v", f"{s['bitrate']}k"]
            else:
                # global_quality 23 = dobrá kvalita, kompatibilní s h264_vaapi i hevc_vaapi
                cmd += ["-global_quality", str(s.get("crf", 23))]

        elif gpu == "nvidia":
            cmd = [self.ffmpeg, "-y", "-hwaccel", "cuda", "-i", src]
            cmd += ["-c:v", encoder]
            cpu_vf2 = []
            if scale: cpu_vf2.append(f"scale={scale}:force_original_aspect_ratio=decrease")
            if s.get("hdr_sdr", False):
                cpu_vf2 += ["zscale=t=linear:npl=100","format=gbrpf32le",
                            "zscale=p=bt709","tonemap=hable:desat=0",
                            "zscale=t=bt709:m=bt709:r=tv","format=yuv420p"]
            if cpu_vf2: cmd += ["-vf", ",".join(cpu_vf2)]
            if s.get("bitrate", 0) > 0:
                cmd += ["-b:v", f"{s['bitrate']}k"]
            elif encoder in ("h264_nvenc", "hevc_nvenc"):
                cmd += ["-cq", str(s.get("crf", 23))]

        elif use_amf:
            # Windows AMD AMF
            cmd = [self.ffmpeg, "-y", "-i", src, "-c:v", encoder]
            cpu_vf2 = []
            if scale: cpu_vf2.append(f"scale={scale}:force_original_aspect_ratio=decrease")
            if s.get("hdr_sdr", False):
                cpu_vf2 += ["zscale=t=linear:npl=100","format=gbrpf32le",
                            "zscale=p=bt709","tonemap=hable:desat=0",
                            "zscale=t=bt709:m=bt709:r=tv","format=yuv420p"]
            if cpu_vf2: cmd += ["-vf", ",".join(cpu_vf2)]
            if s.get("bitrate", 0) > 0:
                cmd += ["-b:v", f"{s['bitrate']}k"]
            else:
                cmd += ["-qp_i", str(s.get("crf", 23)),
                        "-qp_p", str(s.get("crf", 23))]

        elif use_qsv:
            # Windows Intel QSV
            cmd = [self.ffmpeg, "-y", "-hwaccel", "qsv", "-i", src, "-c:v", encoder]
            cpu_vf2 = []
            if scale: cpu_vf2.append(f"scale={scale}:force_original_aspect_ratio=decrease")
            if s.get("hdr_sdr", False):
                cpu_vf2 += ["zscale=t=linear:npl=100","format=gbrpf32le",
                            "zscale=p=bt709","tonemap=hable:desat=0",
                            "zscale=t=bt709:m=bt709:r=tv","format=yuv420p"]
            if cpu_vf2: cmd += ["-vf", ",".join(cpu_vf2)]
            if s.get("bitrate", 0) > 0:
                cmd += ["-b:v", f"{s['bitrate']}k"]
            else:
                cmd += ["-global_quality", str(s.get("crf", 23))]

        else:
            # CPU: libx264 / libx265 / libxvid (XviD/DivX)
            cmd = [self.ffmpeg, "-y", "-i", src]
            cmd += ["-c:v", encoder]
            cpu_vf2 = []
            if scale: cpu_vf2.append(f"scale={scale}:force_original_aspect_ratio=decrease")
            if s.get("hdr_sdr", False):
                cpu_vf2 += ["zscale=t=linear:npl=100","format=gbrpf32le",
                            "zscale=p=bt709","tonemap=hable:desat=0",
                            "zscale=t=bt709:m=bt709:r=tv","format=yuv420p"]
            if cpu_vf2: cmd += ["-vf", ",".join(cpu_vf2)]
            if s.get("bitrate", 0) > 0:
                cmd += ["-b:v", f"{s['bitrate']}k"]
            elif encoder in ("libx264", "libx265"):
                cmd += ["-crf", str(s.get("crf", 23))]
            elif encoder == "libxvid":
                # XviD používá qscale místo CRF (2=vysoká kvalita, 5=průměr, 10=nízká)
                crf = s.get("crf", 4)
                qscale = max(1, min(10, int(crf / 5) + 2))  # převod CRF→qscale
                cmd += ["-q:v", str(qscale)]

        # Poměr stran – setdar filtr (jen CPU/NVENC, VAAPI přidá do vf)
        aspect = s.get("aspect", "Automaticky")
        if aspect and aspect != "Automaticky":
            # Normalizuj – "16:9" → "16/9" pro setdar
            dar = aspect.split(" ")[0].replace(":", "/")
            if use_vaapi:
                # Pro VAAPI přidej setdar do vf řetězce
                # vf byl už použit výše – přidej jako samostatný -vf jen pokud není v cmd
                pass  # VAAPI setdar: řeší se přes -aspect flag
            cmd += ["-aspect", aspect.split(" ")[0]]

        # FPS (všechny cesty)
        if s.get("fps", 0) > 0:
            cmd += ["-r", str(s["fps"])]

        # Audio (všechny cesty)
        audio_mode = s.get("audio_mode", "copy")
        audio_maps = (s.get("audio_maps_by") or {}).get(src) or s.get("audio_maps", ["-map", "0:a?"])
        if audio_mode == "strip":
            cmd += ["-an", "-map", "0:v:0"]
        elif audio_mode == "copy":
            cmd += ["-c:a", "copy", "-map", "0:v:0"] + audio_maps
        else:
            # Překóduj audio
            aenc_map = {
                "aac":    ("aac",        s.get("audio_br", "192k")),
                "mp3":    ("libmp3lame", s.get("audio_br", "192k")),
                "opus":   ("libopus",    s.get("audio_br", "128k")),
                "vorbis": ("libvorbis",  s.get("audio_br", "192k")),
                "flac":   ("flac",       None),
                "ac3":    ("ac3",        s.get("audio_br", "192k")),
                "eac3":   ("eac3",       s.get("audio_br", "192k")),
                "mp2":    ("mp2",        s.get("audio_br", "192k")),
                "pcm":    ("pcm_s16le",  None),
            }
            aenc, abr = aenc_map.get(audio_mode, ("aac", "192k"))
            cmd += ["-c:a", aenc]
            if abr:
                cmd += ["-b:a", abr]
            if audio_mode == "mp3":
                cmd += ["-id3v2_version", "3"]
            ar = s.get("audio_sr", "")
            if ar:
                cmd += ["-ar", ar]
            # Kanály: pokud uživatel zvolil konkrétní počet, použij ho
            # Jinak pro AAC/MP3/Opus/Vorbis vždy downmixuj 5.1 na stereo
            # (tyto enkodéry nepodporují multichannel bez explicitního -ac)
            ach = s.get("audio_ch", "")
            lossy = aenc in ("aac","libmp3lame","libvorbis","libopus")
            if ach and ach not in ("", "Původní"):
                cmd += ["-ac", ach]
            elif lossy:
                cmd += ["-ac", "2"]
            cmd += ["-map", "0:v:0"] + audio_maps

        # Preset – jen pro CPU H264/H265 a NVENC; VAAPI a XviD nemají preset
        if encoder in ("libx264", "libx265"):
            cmd += ["-preset", s.get("preset", "medium")]
        elif encoder in ("h264_nvenc", "hevc_nvenc"):
            cmd += ["-preset", "p4"]
        # libxvid: bez preset – používá qscale výše

        cmd.append(dst)
        return cmd

    def _run_cmd(self, cmd, duration):
        """Spustí ffmpeg příkaz, streamuje stderr, vrátí returncode."""
        self._proc = subprocess.Popen(cmd, stderr=subprocess.PIPE,
            universal_newlines=True, encoding="utf-8", errors="replace")
        start = time.time()
        stderr_lines = []
        for line in self._proc.stderr:
            if self._stop:
                self._proc.terminate()
                break
            stderr_lines.append(line.rstrip())
            tm = re.search(r"time=(\d+):(\d+):(\d+\.\d+)", line)
            fp = re.search(r"fps=\s*([\d.]+)", line)
            sp = re.search(r"speed=\s*([\d.]+)x", line)
            if tm and duration > 0:
                h, m, s2 = tm.groups()
                cur = int(h)*3600 + int(m)*60 + float(s2)
                pct = min(cur / duration * 100, 100)
                fps = float(fp.group(1)) if fp else 0
                eta = 0
                if sp:
                    speed = float(sp.group(1))
                    if speed > 0:
                        eta = (duration - cur) / speed
                self.progress.emit(pct, fps, eta)
            self.log.emit(line.rstrip())
        self._proc.wait()
        return self._proc.returncode, stderr_lines

    def run(self):
        for idx, f in enumerate(self.files):
            if self._stop: break
            self.log.emit(f"▶ {Path(f).name}")
            duration = self._get_duration(f)
            out_dir = self.settings.get("out_dir") or str(Path(f).parent)
            os.makedirs(out_dir, exist_ok=True)
            dst = os.path.join(out_dir, Path(f).stem + "_converted." + self.settings["container"])

            cmd = self._build_cmd(f, dst)
            self.log.emit("  CMD: " + " ".join(cmd))

            gpu = self.settings.get("gpu", "cpu")
            use_vaapi = gpu in ("amd", "intel")

            try:
                rc, stderr_lines = self._run_cmd(cmd, duration)
                ok = rc == 0 and not self._stop

                # ── VAAPI fallback na CPU ─────────────────────────────────────
                if not ok and use_vaapi and not self._stop:
                    vaapi_err = any(
                        kw in " ".join(stderr_lines)
                        for kw in ("VASurfaceID", "Invalid VASurface",
                                   "Encode failed", "hevc_vaapi", "h264_vaapi",
                                   "not supported", "invalid data")
                    )
                    if vaapi_err:
                        self.log.emit("")
                        self.log.emit("⚠  VAAPI selhalo – zkouším CPU fallback (libx264/libx265)…")
                        # Sestav CPU variantu settings
                        cpu_settings = dict(self.settings)
                        cpu_settings["gpu"] = "cpu"
                        cpu_cmd = self._build_cmd_with_settings(f, dst, cpu_settings)
                        self.log.emit("  CMD: " + " ".join(cpu_cmd))
                        rc2, _ = self._run_cmd(cpu_cmd, duration)
                        ok = rc2 == 0 and not self._stop
                        if ok:
                            self.log.emit("✅ CPU fallback úspěšný")
                        else:
                            self.log.emit("❌ CPU fallback také selhal")

                self.file_done.emit(idx, ok, "OK" if ok else "Chyba")
            except Exception as e:
                self.file_done.emit(idx, False, str(e))
        self.all_done.emit()

    def _build_cmd_with_settings(self, src, dst, settings):
        """Sestaví příkaz s explicitně zadanými settings (pro fallback)."""
        orig = self.settings
        try:
            self.settings = settings
            cmd = self._build_cmd(src, dst)
        finally:
            self.settings = orig
        return cmd


class VideoPage(QWidget):
    def __init__(self):
        super().__init__()
        self.files = []
        self.worker = None
        self._setup()

    def _setup(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        gpu_str = "  •  GPU: " + " / ".join(
            {"cpu":"CPU","nvidia":"NVIDIA (NVENC)","amd":"AMD (VAAPI)","intel":"Intel (VAAPI)"}.get(g,g)
            for g in ["nvidia","amd","intel"] if g in AVAIL_GPUS
        ) if AVAIL_GPUS - {"cpu"} else "  •  GPU: jen CPU"
        lay.addWidget(page_header("🎬 Video Konverze", f"H264 / H265{gpu_str}"))

        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setContentsMargins(32, 4, 32, 28)
        cl.setSpacing(0)

        # Splitter – levý panel (soubory) + pravý panel (nastavení)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(14)

        left_w = QWidget()
        left = QVBoxLayout(left_w)
        left.setContentsMargins(8, 10, 12, 8)
        left.setSpacing(14)

        # Drop list
        self.file_list = DropList(VIDEO_EXTS, 'video')
        self.file_list.setMinimumHeight(200)
        self.file_list.files_dropped.connect(self._add_files)
        self.file_list.currentItemChanged.connect(lambda cur, prev: self._on_file_selected(cur, prev))
        self.file_list.setToolTip("Přetáhni video soubory sem")
        self.file_list.placeholder = "Přetáhni video soubory sem nebo klikni na Přidat…"

        hint = QLabel("🎬  Přetáhni video soubory nebo klikni na Přidat…")
        hint.setObjectName("muted")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint_lbl = hint

        file_btns = QHBoxLayout()
        btn_add = QPushButton("➕ Přidat soubory")
        btn_add.clicked.connect(self._browse)
        btn_clr = QPushButton("🗑 Vymazat")
        btn_clr.clicked.connect(self._clear)
        file_btns.addWidget(btn_add); file_btns.addWidget(btn_clr); file_btns.addStretch()
        self.count_lbl = QLabel("0 souborů")
        self.count_lbl.setObjectName("muted")
        file_btns.addWidget(self.count_lbl)

        left.addLayout(file_btns)
        left.addWidget(self.file_list)

        self.outdir_widget, self._get_outdir, self._set_outdir = make_outdir_row(self, "video")
        left.addWidget(self.outdir_widget)

        # Progress
        self.prog = QProgressBar()
        self.prog.setValue(0)
        self.prog_lbl = QLabel("Připraveno")
        self.prog_lbl.setObjectName("muted")
        left.addWidget(self.prog)
        left.addWidget(self.prog_lbl)

        # Odhad velikosti výstupu
        self.est_lbl = QLabel(""); self.est_lbl.setObjectName("badge")
        self.est_lbl.setWordWrap(True); self.est_lbl.setVisible(False)
        left.addWidget(self.est_lbl)

        # Buttons
        btn_row = QHBoxLayout()
        self.btn_start = QPushButton("▶  Spustit konverzi")
        self.btn_start.setObjectName("primary")
        self.btn_start.clicked.connect(self._start)
        self.btn_stop = QPushButton("⏹ Zastavit")
        self.btn_stop.setObjectName("danger")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._stop_conv)
        btn_row.addWidget(self.btn_start, 3); btn_row.addWidget(self.btn_stop, 1)
        left.addLayout(btn_row)

        # Log
        self.log_box = QTextEdit(); self.log_box.setReadOnly(True)
        self.log_box.setMaximumHeight(130)
        left.addWidget(QLabel("Log:"))
        left.addWidget(self.log_box)

        # Pravý panel – nastavení
        right = QVBoxLayout()
        right.setSpacing(14)
        right.setAlignment(Qt.AlignmentFlag.AlignTop)

        # ── Profily ──────────────────────────────────────────────────────────
        grp_prof = QGroupBox("Profil")
        pl = QVBoxLayout(grp_prof)
        pl.setContentsMargins(8, 8, 8, 8)
        pl.setSpacing(6)

        self.combo_profile = QComboBox()
        self.combo_profile.setToolTip("Výběr profilu automaticky nastaví všechny parametry níže")
        self._custom_profiles = load_custom_profiles()
        self._refresh_profile_combo()
        pl.addWidget(self.combo_profile)

        prof_btns = QHBoxLayout()
        prof_btns.setSpacing(4)
        btn_save_prof = QPushButton("💾 Uložit jako…")
        btn_save_prof.setToolTip("Uloží aktuální nastavení jako nový vlastní profil")
        btn_save_prof.clicked.connect(self._save_profile)
        btn_del_prof  = QPushButton("🗑 Smazat")
        btn_del_prof.setToolTip("Smaže vybraný vlastní profil (vestavěné nelze smazat)")
        btn_del_prof.clicked.connect(self._delete_profile)
        prof_btns.addWidget(btn_save_prof, 3)
        prof_btns.addWidget(btn_del_prof,  1)
        pl.addLayout(prof_btns)
        right.addWidget(grp_prof)

        # ── Nastavení ────────────────────────────────────────────────────────
        grp = QGroupBox("Nastavení konverze")
        gl = QGridLayout(grp)
        gl.setSpacing(12)
        gl.setContentsMargins(6, 4, 6, 6)

        gl.setColumnStretch(1, 1)
        gl.setColumnMinimumWidth(0, 130)
        def row(label, widget, r):
            lbl = QLabel(label)
            lbl.setWordWrap(True)
            gl.addWidget(lbl, r, 0)
            gl.addWidget(widget, r, 1)

        self.combo_codec = QComboBox()
        self.combo_codec.addItems(["h264","h265","xvid","divx"])
        self.combo_codec.setItemData(0, "H.264 – nejlepší kompatibilita", Qt.ItemDataRole.ToolTipRole)
        self.combo_codec.setItemData(1, "H.265 – menší soubory, pomalejší", Qt.ItemDataRole.ToolTipRole)
        self.combo_codec.setItemData(2, "XviD – MPEG-4 ASP, starší přehrávače", Qt.ItemDataRole.ToolTipRole)
        self.combo_codec.setItemData(3, "DivX – MPEG-4 ASP, kompatibilní s XviD", Qt.ItemDataRole.ToolTipRole)

        # GPU – zobraz jen detekované možnosti
        self.combo_gpu = QComboBox()
        gpu_labels = {"cpu": "CPU (x264/x265/XviD)"}
        _is_win_vp = platform.system() == "Windows"
        if "nvidia" in AVAIL_GPUS: gpu_labels["nvidia"] = "NVIDIA (NVENC)"
        if "amd"    in AVAIL_GPUS: gpu_labels["amd"]    = "AMD (AMF)"   if _is_win_vp else "AMD (VAAPI)"
        if "intel"  in AVAIL_GPUS: gpu_labels["intel"]  = "Intel (QSV)" if _is_win_vp else "Intel (VAAPI)"
        for key, label in gpu_labels.items():
            self.combo_gpu.addItem(label, key)   # userData = klíč "cpu"/"amd"/…
        # AMD default pokud dostupné, jinak CPU
        if "amd" in AVAIL_GPUS:
            self.combo_gpu.setCurrentIndex(list(gpu_labels).index("amd"))

        self.combo_cont  = QComboBox()
        self.combo_cont.addItems(["mp4","mkv","avi","mov","wmv"])
        # Při výběru XviD/DivX automaticky přepni na AVI
        def _on_codec_change():
            codec = self.combo_codec.currentText()
            if codec in ("xvid","divx"):
                self.combo_cont.setCurrentText("avi")
        self.combo_codec.currentIndexChanged.connect(lambda _: _on_codec_change())
        self.combo_res   = QComboBox()
        self.combo_res.addItems(["Original","4K (3840×2160)","1080p (1920×1080)","720p (1280×720)","480p (854×480)"])
        self.combo_fps   = QComboBox(); self.combo_fps.addItems(["Original (0)","23.976","24","25","29.97","30","50","60"])
        self.spin_br     = QSpinBox(); self.spin_br.setRange(0, 50000); self.spin_br.setValue(0)
        self.spin_br.setToolTip("0 = auto (CRF/global_quality)")
        self.spin_crf    = QSpinBox(); self.spin_crf.setRange(0, 51); self.spin_crf.setValue(23)
        self.spin_crf.setToolTip("CRF 23 = výchozí (CPU)  /  global_quality 23 (VAAPI)")
        self.combo_preset= QComboBox(); self.combo_preset.addItems(["ultrafast","veryfast","faster","fast","medium","slow","veryslow"])
        self.combo_preset.setCurrentText("medium")
        self.combo_preset.setToolTip("Preset platí jen pro CPU (libx264/libx265) a NVENC")
        self.vaapi_edit  = QLineEdit(VAAPI_DEV)
        self.vaapi_edit.setToolTip("VAAPI render zařízení (AMD / Intel)")
        # Audio mode – nahrazuje jednoduchý checkbox
        self.combo_audio_mode = QComboBox()
        self.combo_audio_mode.addItems([
            "copy – zkopírovat beze změny",
            "aac – AAC (výchozí pro MP4)",
            "mp3 – MP3 (nejlepší kompatibilita)",
            "opus – Opus (nejlepší kvalita/velikost)",
            "vorbis – Vorbis (OGG)",
            "flac – FLAC (bezztrátový)",
            "ac3 – Dolby AC-3",
            "eac3 – Dolby E-AC-3",
            "mp2 – MPEG-2 Audio",
            "pcm – PCM (nekomprimovaný)",
            "strip – odebrat audio",
        ])
        self.combo_audio_mode.setToolTip("Výběr audio kodeku nebo akce s audio stopami")

        self.combo_audio_br = QComboBox()
        self.combo_audio_br.addItems(["64k","96k","128k","160k","192k","256k","320k","510k"])
        self.combo_audio_br.setCurrentText("192k")
        self.combo_audio_br.setToolTip("Platí pro ztrátové kodeky (AAC, MP3, Opus…)")

        self.combo_audio_sr = QComboBox()
        self.combo_audio_sr.addItems(["Původní","22050","44100","48000","96000"])
        self.combo_audio_sr.setToolTip("Sample rate výstupního audia")

        self.combo_audio_ch = QComboBox()
        self.combo_audio_ch.addItems(["Původní","Mono (1)","Stereo (2)","5.1 (6)","7.1 (8)"])
        self.combo_audio_ch.setToolTip("Počet audio kanálů výstupu")

        # Skryj br/sr/ch pro copy, strip, flac, pcm
        def _update_audio_opts():
            mode = self.combo_audio_mode.currentText().split(" – ")[0]
            no_br = mode in ("copy","strip","flac","pcm")
            no_sr_ch = mode in ("copy","strip")
            self.combo_audio_br.setEnabled(not no_br)
            self.combo_audio_sr.setEnabled(not no_sr_ch)
            self.combo_audio_ch.setEnabled(not no_sr_ch)
        self.combo_audio_mode.currentIndexChanged.connect(lambda _: _update_audio_opts())

        # XviD/DivX nepodporuje GPU akceleraci – zamkni na CPU
        def _update_codec_gpu():
            codec = self.combo_codec.currentText()
            is_legacy = codec in ("xvid", "divx")
            self.combo_gpu.setEnabled(not is_legacy)
            if is_legacy:
                # Najdi CPU položku a vyber ji
                for i in range(self.combo_gpu.count()):
                    if self.combo_gpu.itemData(i) == "cpu":
                        self.combo_gpu.setCurrentIndex(i); break
            _update_vaapi_visibility()
        self.combo_codec.currentIndexChanged.connect(lambda _: _update_codec_gpu())

        # Skryj VAAPI řádek pokud GPU nemá VAAPI
        def _update_vaapi_visibility():
            key = self.combo_gpu.currentData() or "cpu"
            is_vaapi = key in ("amd","intel") and platform.system() != "Windows"
            self.vaapi_edit.setVisible(is_vaapi)
            lbl9 = gl.itemAtPosition(9, 0)
            if lbl9: lbl9.widget().setVisible(is_vaapi)
        self.combo_gpu.currentIndexChanged.connect(_update_vaapi_visibility)

        # Aplikace profilu na widgety
        def _apply_profile(index):
            text = self.combo_profile.currentText()
            prof = VIDEO_PROFILES.get(text)
            if prof is None and text.startswith("⭐ "):
                prof = self._custom_profiles.get(text[2:].strip())
            if prof is None:
                return
            # Video
            self.combo_codec.setCurrentText(prof.get("codec","h264"))
            self.combo_cont.setCurrentText(prof.get("container","mp4"))
            self.combo_res.setCurrentText(prof.get("resolution","Original"))
            self.combo_aspect.setCurrentText(prof.get("aspect","Automaticky"))
            self.combo_fps.setCurrentText(prof.get("fps","Original (0)"))
            self.spin_crf.setValue(prof.get("crf", 23))
            self.spin_br.setValue(prof.get("bitrate", 0))
            self.combo_preset.setCurrentText(prof.get("preset","medium"))
            # GPU
            gpu = prof.get("gpu","")
            if gpu:
                for i in range(self.combo_gpu.count()):
                    if self.combo_gpu.itemData(i) == gpu:
                        self.combo_gpu.setCurrentIndex(i); break
            # VAAPI
            if prof.get("vaapi_dev"):
                self.vaapi_edit.setText(prof["vaapi_dev"])
            # Audio – obnov všechna audio nastavení
            if prof.get("audio_mode_full"):
                idx = self.combo_audio_mode.findText(prof["audio_mode_full"])
                if idx >= 0: self.combo_audio_mode.setCurrentIndex(idx)
            elif prof.get("audio_mode"):
                for i in range(self.combo_audio_mode.count()):
                    if self.combo_audio_mode.itemText(i).startswith(prof["audio_mode"]):
                        self.combo_audio_mode.setCurrentIndex(i); break
            if prof.get("audio_br"):
                self.combo_audio_br.setCurrentText(prof["audio_br"])
            if prof.get("audio_sr"):
                self.combo_audio_sr.setCurrentText(prof["audio_sr"])
            if prof.get("audio_ch"):
                self.combo_audio_ch.setCurrentText(prof["audio_ch"])
            # Výstup
            out_dir = prof.get("out_dir","")
            if hasattr(self, "_set_outdir"):
                self._set_outdir(out_dir)
            if prof.get("bitrate", 0) > 0:
                self.spin_br.setToolTip(f"Profil nastavil {prof['bitrate']} kbps")
            else:
                self.spin_br.setToolTip("0 = auto (CRF/global_quality)")

        self.combo_profile.currentIndexChanged.connect(_apply_profile)

        self.combo_aspect = QComboBox()
        self.combo_aspect.addItems([
            "Automaticky", "16:9", "4:3", "21:9", "1:1",
            "2.35:1", "9:16 (portrait)"
        ])
        self.combo_aspect.setToolTip( "Automaticky = zachová původní poměr stran\n" "Jiné hodnoty přidají do ffmpeg -aspect a setdar filtr" )

        row("Kodek:", self.combo_codec, 0)
        row("GPU:", self.combo_gpu, 1)
        row("Kontejner:", self.combo_cont, 2)
        row("Rozlišení:", self.combo_res, 3)
        row("Poměr stran:", self.combo_aspect, 4)
        row("FPS:", self.combo_fps, 5)
        row("Bitrate (kbps):", self.spin_br, 6)
        row("CRF / Quality:", crf_with_slider(self.spin_crf), 7)
        row("Preset:", self.combo_preset, 8)
        row("VAAPI zařízení:", self.vaapi_edit, 9)
        self.chk_hdr_sdr = QCheckBox("HDR \u2192 SDR tonemapping")
        self.chk_hdr_sdr.setToolTip("Převede HDR10 na SDR pomocí zscale+hable tonemap.\nVyžaduje ffmpeg s libzimg.")
        gl.addWidget(self.chk_hdr_sdr, 10, 0, 1, 2)
        right.addWidget(grp)

        # ── Audio nastavení ──────────────────────────────────────────────────
        grp_a = QGroupBox("Audio")
        ga_lay = QVBoxLayout(grp_a)
        ga_lay.setSpacing(6); ga_lay.setContentsMargins(10,12,10,10)

        # Horní část – kodek/bitrate/sr/ch
        ga = QGridLayout()
        ga.setSpacing(8)
        ga.setColumnStretch(1,1); ga.setColumnMinimumWidth(0,80)
        ga_lay.addLayout(ga)

        def arow(label, widget, r):
            la = QLabel(label); la.setWordWrap(True)
            ga.addWidget(la, r, 0); ga.addWidget(widget, r, 1)

        arow("Kodek:",       self.combo_audio_mode, 0)
        arow("Bitrate:",     self.combo_audio_br,   1)
        arow("Sample rate:", self.combo_audio_sr,   2)
        arow("Kanály:",      self.combo_audio_ch,   3)

        # Oddělovač
        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"background:{C['border']};max-height:1px;")
        ga_lay.addWidget(sep)

        # Výběr audio stop – u každého souboru zvlášť
        tracks_lbl = QLabel("Audio stopy (u každého souboru zvlášť):")
        tracks_lbl.setObjectName("muted")
        ga_lay.addWidget(tracks_lbl)

        self.chk_cz = QCheckBox("🇨🇿 Automaticky nechat jen českou stopu (když existuje)")
        self.chk_cz.setChecked(True)
        self.chk_cz.setToolTip("U každého souboru se vybere česká audio stopa (jazyk cs/cze nebo \"CZ\" v názvu).\n"
                               "Pokud soubor česky nemá, zachovají se všechny stopy.\nVýběr lze u každého souboru ručně změnit.")
        self.chk_cz.toggled.connect(self._on_cz_toggled)
        ga_lay.addWidget(self.chk_cz)

        self.track_file_lbl = QLabel("Klikni na soubor v seznamu – zobrazí se jeho stopy.")
        self.track_file_lbl.setObjectName("muted"); self.track_file_lbl.setWordWrap(True)
        ga_lay.addWidget(self.track_file_lbl)

        self.audio_track_list = QListWidget()
        self.audio_track_list.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.audio_track_list.setMaximumHeight(120)
        self.audio_track_list.setToolTip("Zaškrtni stopy, které chceš u vybraného souboru zachovat.")
        self.audio_track_list.itemChanged.connect(self._on_track_item_changed)
        ga_lay.addWidget(self.audio_track_list)

        tb = QHBoxLayout()
        btn_cz_one = QPushButton("🇨🇿 Jen česky"); btn_cz_one.setToolTip("Vybraný soubor: jen česká stopa")
        btn_all_one = QPushButton("Všechny stopy"); btn_all_one.setToolTip("Vybraný soubor: zachovat všechny stopy")
        btn_cz_all = QPushButton("🇨🇿 Česky u všech"); btn_cz_all.setToolTip("Všechny soubory v seznamu: jen česká stopa")
        btn_cz_one.clicked.connect(lambda: self._set_current_audio("cz"))
        btn_all_one.clicked.connect(lambda: self._set_current_audio("all"))
        btn_cz_all.clicked.connect(self._cz_for_all)
        for b_ in (btn_cz_one, btn_all_one, btn_cz_all): tb.addWidget(b_)
        ga_lay.addLayout(tb)

        right.addWidget(grp_a)
        _update_audio_opts()

        # Spusť inicializaci viditelnosti VAAPI
        _update_vaapi_visibility()

        # Při ruční změně parametru přepni profil na "Vlastní nastavení"
        def _reset_profile():
            self.combo_profile.blockSignals(True)
            self.combo_profile.setCurrentIndex(0)
            self.combo_profile.blockSignals(False)
        for w in (self.combo_codec, self.combo_cont, self.combo_res,
                  self.combo_fps, self.combo_preset):
            w.currentIndexChanged.connect(lambda _: _reset_profile())
        for w in (self.spin_br, self.spin_crf):
            w.valueChanged.connect(lambda _: _reset_profile())

        # Přeskupení do dvou sloupců: video nastavení vlevo, audio vpravo
        # Přeskupení do vertikálního layoutu: Profil → Video → Audio
        right_w = QWidget()
        right_lay = QVBoxLayout(right_w)
        right_lay.setContentsMargins(4, 6, 6, 6)
        right_lay.setSpacing(6)

        vid_grp = None; aud_grp = None; other = []
        while right.count():
            item = right.takeAt(0)
            if item.widget():
                w = item.widget()
                if isinstance(w, QGroupBox) and w.title() == "Nastavení konverze":
                    vid_grp = w
                elif isinstance(w, QGroupBox) and w.title() == "Audio":
                    aud_grp = w
                else:
                    other.append(w)
            # spacer ignorujeme

        for w in other:
            right_lay.addWidget(w)      # Profil nahoře
        if vid_grp: right_lay.addWidget(vid_grp)
        if aud_grp: right_lay.addWidget(aud_grp)

        right_scroll = QScrollArea()
        right_scroll.setWidget(right_w)
        right_scroll.setWidgetResizable(True)
        right_scroll.setMinimumWidth(360)
        right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        right_scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        splitter.addWidget(left_w)
        splitter.addWidget(right_scroll)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([700, 420])
        cl.addWidget(splitter)
        lay.addWidget(content)

        for w_ in (self.combo_codec, self.combo_gpu, self.combo_res, self.combo_audio_mode, self.combo_audio_br):
            w_.currentIndexChanged.connect(lambda *_: self._update_estimate())
        for w_ in (self.spin_br, self.spin_crf):
            w_.valueChanged.connect(lambda *_: self._update_estimate())
        self.file_list.info_ready.connect(lambda _p: self._update_estimate())

    # ── Odhad velikosti a času ───────────────────────────────────────────────
    def _est_settings(self):
        return {"codec": self.combo_codec.currentText(), "resolution": self.combo_res.currentText(),
                "bitrate": self.spin_br.value(), "crf": self.spin_crf.value(),
                "audio_mode": self.combo_audio_mode.currentText().split(" – ")[0],
                "audio_br": self.combo_audio_br.currentText()}

    def _speed_key(self):
        return f"{self.combo_codec.currentText()}-{self.combo_gpu.currentData() or 'cpu'}"

    def _update_estimate(self):
        if not hasattr(self, "est_lbl"): return
        infos = [self.file_list.infos.get(p) for p in self.files]
        known = [i for i in infos if i and i.get("duration")]
        if not self.files or not known:
            self.est_lbl.setVisible(False); return
        st = self._est_settings()
        tot_src = sum(i.get("size") or 0 for i in known)
        tot_out = sum(estimate_video(i, st) or 0 for i in known)
        dur = sum(i["duration"] for i in known)
        txt = f"Odhad výstupu ≈ {fmt_size(tot_out)}"
        if tot_src: txt += f"  (zdroj {fmt_size(tot_src)}, {100*(tot_out-tot_src)/tot_src:+.0f} %)"
        spd = load_speed_stats().get(self._speed_key())
        txt += f"  ·  délka {fmt_dur(dur)}"
        if spd: txt += f"  ·  čas ≈ {fmt_dur(dur/spd)}"
        else:   txt += "  ·  čas se odhadne po prvním převodu"
        if len(known) < len(self.files): txt += "  ·  (zatím nenačteno všechno)"
        self.est_lbl.setText(txt + "   (orientačně, ±30 %)"); self.est_lbl.setVisible(True)

    def _refresh_profile_combo(self):
        """Naplní combo vestavěnými + vlastními profily."""
        self.combo_profile.blockSignals(True)
        cur = self.combo_profile.currentText()
        self.combo_profile.clear()
        # Vestavěné
        for name in VIDEO_PROFILES:
            self.combo_profile.addItem(name)
        # Vlastní – oddělené separátorem
        if self._custom_profiles:
            self.combo_profile.insertSeparator(self.combo_profile.count())
            for name in self._custom_profiles:
                self.combo_profile.addItem(f"⭐ {name}")
        # Obnov výběr
        idx = self.combo_profile.findText(cur)
        self.combo_profile.setCurrentIndex(max(0, idx))
        self.combo_profile.blockSignals(False)

    def _save_profile(self):
        """Uloží aktuální nastavení jako vlastní profil."""
        from PyQt6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(self, "Uložit profil", "Název profilu:")
        if not ok or not name.strip():
            return
        name = name.strip()
        # GPU klíč
        gpu_key = self.combo_gpu.currentData() or "cpu"
        # Audio mode
        audio_mode_full = self.combo_audio_mode.currentText()
        audio_mode = audio_mode_full.split(" – ")[0]
        sr_map = {"Původní":"","22050":"22050","44100":"44100","48000":"48000","96000":"96000"}
        ch_map = {"Původní":"","Mono (1)":"1","Stereo (2)":"2","5.1 (6)":"6","7.1 (8)":"8"}
        # Zpětné mapy pro uložení display hodnot
        sr_rev = {v:k for k,v in sr_map.items()}
        ch_rev = {v:k for k,v in ch_map.items()}
        prof = {
            # Video
            "codec":      self.combo_codec.currentText(),
            "gpu":        gpu_key,
            "container":  self.combo_cont.currentText(),
            "resolution": self.combo_res.currentText(),
            "aspect":     self.combo_aspect.currentText(),
            "fps":        self.combo_fps.currentText(),
            "crf":        self.spin_crf.value(),
            "bitrate":    self.spin_br.value(),
            "preset":     self.combo_preset.currentText(),
            "vaapi_dev":  self.vaapi_edit.text().strip(),
            # Audio – uložíme display text pro snadné obnovení
            "audio_mode":     audio_mode,
            "audio_mode_full": audio_mode_full,
            "audio_br":       self.combo_audio_br.currentText(),
            "audio_sr":       self.combo_audio_sr.currentText(),
            "audio_ch":       self.combo_audio_ch.currentText(),
            # Výstup
            "out_dir":    self._get_outdir(),
        }
        self._custom_profiles[name] = prof
        if save_custom_profiles(self._custom_profiles):
            self._refresh_profile_combo()
            # Vyber nově uložený profil
            idx = self.combo_profile.findText(f"⭐ {name}")
            if idx >= 0:
                self.combo_profile.setCurrentIndex(idx)
            QMessageBox.information(self, "Uloženo", f'Profil \"{name}\" byl uložen.')
        else:
            QMessageBox.warning(self, "Chyba", "Profil se nepodařilo uložit.")

    def _delete_profile(self):
        """Smaže vybraný vlastní profil."""
        text = self.combo_profile.currentText()
        if not text.startswith("⭐ "):
            QMessageBox.information(self, "Nelze smazat",
                "Vestavěné profily nelze smazat.\nVyberte vlastní profil (označen ⭐).")
            return
        name = text[2:].strip()
        r = QMessageBox.question(self, "Smazat profil",
            f'Opravdu smazat profil \"{name}\"?\n',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if r == QMessageBox.StandardButton.Yes:
            self._custom_profiles.pop(name, None)
            save_custom_profiles(self._custom_profiles)
            self._refresh_profile_combo()

    def _add_files(self, paths):
        existing = {self.file_list.item(i).toolTip() for i in range(self.file_list.count())}
        for p in paths:
            if p not in existing:
                self.files.append(p)
                item = QListWidgetItem(Path(p).name)
                item.setToolTip(p)
                self.file_list.addItem(item)
        self.count_lbl.setText(f"{len(self.files)} souborů")
        self.hint_lbl.setVisible(len(self.files) == 0)
        self.file_list.request_info(paths)
        self._probe_audio_async(paths)
        self._update_estimate()

    def _browse(self):
        paths, _ = _pick_open_files(self, "Vybrat video soubory", "",
            "Video soubory (*.mp4 *.mkv *.avi *.mov *.wmv *.m4v *.flv *.ts *.webm);;Vše (*)")
        if paths: self._add_files(paths)

    def _clear(self):
        self.files.clear(); self.file_list.clear()
        self._ensure_audio_state(); self._a_streams.clear(); self._a_sel.clear(); self._a_manual.clear()
        self.count_lbl.setText("0 souborů")

    def _get_fps(self):
        t = self.combo_fps.currentText()
        m = re.search(r"[\d.]+", t)
        return float(m.group()) if m else 0

    def _start(self):
        if not self.files:
            QMessageBox.warning(self, "Žádné soubory", "Nejprve přidej video soubory."); return
        if not FFMPEG:
            QMessageBox.critical(self, "ffmpeg chybí", "ffmpeg nebyl nalezen v PATH."); return
        self.log_box.clear(); self.prog.setValue(0)
        self.btn_start.setEnabled(False); self.btn_stop.setEnabled(True)
        gpu_key = self.combo_gpu.currentData() or "cpu"
        # Audio mode – vyber klíč (část před " – ")
        audio_mode_full = self.combo_audio_mode.currentText()
        audio_mode = audio_mode_full.split(" – ")[0]
        # Sample rate a kanály – převod z textu
        sr_map = {"Původní":"","22050":"22050","44100":"44100","48000":"48000","96000":"96000"}
        ch_map = {"Původní":"","Mono (1)":"1","Stereo (2)":"2","5.1 (6)":"6","7.1 (8)":"8"}
        settings = {
            "codec":      self.combo_codec.currentText(),
            "gpu":        gpu_key,
            "vaapi_dev":  self.vaapi_edit.text().strip() or VAAPI_DEV,
            "container":  self.combo_cont.currentText(),
            "resolution": self.combo_res.currentText(),
            "aspect":     self.combo_aspect.currentText(),
            "fps":        self._get_fps(),
            "bitrate":    self.spin_br.value(),
            "crf":        self.spin_crf.value(),
            "preset":     self.combo_preset.currentText(),
            "audio_mode": audio_mode,
            "audio_br":   self.combo_audio_br.currentText(),
            "audio_sr":   sr_map.get(self.combo_audio_sr.currentText(), ""),
            "audio_ch":   ch_map.get(self.combo_audio_ch.currentText(), ""),
            "audio_maps": self._get_audio_track_maps(),
            "audio_maps_by": self._get_audio_track_maps_by_file(),
            "keep_audio": audio_mode != "strip",
            "hdr_sdr":    self.chk_hdr_sdr.isChecked(),
            "out_dir":    self._get_outdir(),
        }
        self._file_t0 = time.time()
        self.worker = VideoWorker(self.files, settings, FFMPEG)
        self.worker.progress.connect(lambda p,fps,eta: (
            self.prog.setValue(int(p)),
            self.prog_lbl.setText(f"{p:.1f}%  •  {fps:.1f} fps  •  ETA: {int(eta)}s")
        ))
        self.worker.log.connect(lambda m: self.log_box.append(m))
        self.worker.file_done.connect(lambda i,ok,msg: self._on_file_done(i,ok,msg))
        self.worker.all_done.connect(self._on_done)
        self.worker.start()

    def _stop_conv(self):
        if self.worker: self.worker.stop()

    def _on_file_done(self, i, ok, msg):
        now = time.time()
        t0 = getattr(self, "_file_t0", None)
        if ok and t0 and i < len(self.files):
            d = (self.file_list.infos.get(self.files[i]) or {}).get("duration")
            if d and now - t0 > 3:
                record_speed(self._speed_key(), d / (now - t0))
        self._file_t0 = now
        item = self.file_list.item(i)
        if item:
            item.setForeground(QColor(C['success'] if ok else C['error']))
            name = Path(item.toolTip()).name
            item.setText(f"{'✅' if ok else '❌'}  {name}")

    def _on_done(self):
        self.btn_start.setEnabled(True); self.btn_stop.setEnabled(False)
        self.prog.setValue(100); self.prog_lbl.setText("Hotovo!")
        QMessageBox.information(self, "Hotovo", "Konverze dokončena.")

    # ── Audio stopy po souborech ──────────────────────────────────────────────
    def _ensure_audio_state(self):
        if not hasattr(self, "_a_streams"):
            self._a_streams = {}   # cesta → seznam stop
            self._a_sel = {}       # cesta → seznam indexů k zachování
            self._a_manual = set() # soubory, kde uživatel vybíral ručně
            self._a_threads = []

    def _probe_audio_async(self, paths):
        self._ensure_audio_state()
        paths = [p for p in paths if p not in self._a_streams]
        if not paths: return
        t = AudioProbeThread(paths)
        t.probed.connect(self._on_audio_probed)
        t.finished.connect(lambda t=t: self._a_threads.remove(t) if t in self._a_threads else None)
        self._a_threads.append(t); t.start()

    def _on_audio_probed(self, path, streams):
        self._ensure_audio_state()
        if path not in self.files: return
        self._a_streams[path] = streams
        if path not in self._a_manual:
            self._a_sel[path] = auto_audio_pick(streams) if (self.chk_cz.isChecked() and streams) \
                else [st["index"] for st in streams]
        self._mark_audio_badge(path)
        cur = self.file_list.currentItem()
        if cur is not None and cur.toolTip() == path:
            self._show_tracks(path)

    def _audio_badge(self, path):
        streams = self._a_streams.get(path)
        if not streams: return ""
        sel = set(self._a_sel.get(path, []))
        langs = [st["lang"] for st in streams if st["index"] in sel]
        return " 🔊 " + ",".join(langs) if langs else ""

    def _mark_audio_badge(self, path):
        for i in range(self.file_list.count()):
            it = self.file_list.item(i)
            if it.toolTip() == path:
                it.setData(Qt.ItemDataRole.UserRole + 20, self._audio_badge(path))
                self.file_list.viewport().update(); break

    def _on_file_selected(self, cur, _prev=None):
        if cur is None:
            self.audio_track_list.clear(); self.track_file_lbl.setText("Klikni na soubor v seznamu – zobrazí se jeho stopy.")
            return
        path = cur.toolTip()
        self._ensure_audio_state()
        if path in self._a_streams: self._show_tracks(path)
        else:
            self.track_file_lbl.setText(f"{Path(path).name}: načítám stopy…")
            self.audio_track_list.clear()
            self._probe_audio_async([path])

    def _show_tracks(self, path):
        streams = self._a_streams.get(path, [])
        sel = set(self._a_sel.get(path, []))
        self.audio_track_list.blockSignals(True)
        self.audio_track_list.clear()
        if not streams:
            self.track_file_lbl.setText(f"{Path(path).name}: žádné audio stopy.")
        else:
            self.track_file_lbl.setText(f"{Path(path).name}: {len(streams)} stop")
        for st in streams:
            br = f", {int(st['br'])//1000}kbps" if str(st["br"]).isdigit() else ""
            lbl = f"{'🇨🇿 ' if is_czech_stream(st) else ''}Stopa {st['index']}: {st['codec'].upper()} [{st['lang']}] {st['ch']}ch/{st['sr']}Hz{br}"
            if st["title"]: lbl += f"  – {st['title']}"
            it = QListWidgetItem(lbl)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if st["index"] in sel else Qt.CheckState.Unchecked)
            it.setData(Qt.ItemDataRole.UserRole, st["index"])
            self.audio_track_list.addItem(it)
        self.audio_track_list.blockSignals(False)

    def _current_path(self):
        cur = self.file_list.currentItem()
        return cur.toolTip() if cur is not None else None

    def _on_track_item_changed(self, _it):
        path = self._current_path()
        if not path: return
        self._ensure_audio_state()
        sel = [self.audio_track_list.item(i).data(Qt.ItemDataRole.UserRole)
               for i in range(self.audio_track_list.count())
               if self.audio_track_list.item(i).checkState() == Qt.CheckState.Checked]
        self._a_sel[path] = sel; self._a_manual.add(path)
        self._mark_audio_badge(path)

    def _set_current_audio(self, how):
        path = self._current_path()
        if not path:
            QMessageBox.information(self, "Vyber soubor", "Nejdřív klikni na soubor v seznamu."); return
        self._ensure_audio_state()
        streams = self._a_streams.get(path)
        if streams is None:
            self._probe_audio_async([path]); return
        self._a_sel[path] = auto_audio_pick(streams) if how == "cz" else [st["index"] for st in streams]
        self._a_manual.add(path)
        self._show_tracks(path); self._mark_audio_badge(path)

    def _cz_for_all(self):
        self._ensure_audio_state()
        self._a_manual.clear()
        for p in self.files:
            if p in self._a_streams:
                self._a_sel[p] = auto_audio_pick(self._a_streams[p])
                self._mark_audio_badge(p)
        self._probe_audio_async(self.files)
        path = self._current_path()
        if path in self._a_streams: self._show_tracks(path)

    def _on_cz_toggled(self, on):
        self._ensure_audio_state()
        for p, streams in self._a_streams.items():
            if p in self._a_manual: continue
            self._a_sel[p] = auto_audio_pick(streams) if (on and streams) else [st["index"] for st in streams]
            self._mark_audio_badge(p)
        path = self._current_path()
        if path in self._a_streams: self._show_tracks(path)

    def _audio_maps_for(self, path):
        """-map argumenty pro soubor (+ správné výchozí stopy)."""
        self._ensure_audio_state()
        streams = self._a_streams.get(path)
        if streams is None:
            streams = probe_audio_streams(path)
            self._a_streams[path] = streams
            if path not in self._a_sel:
                self._a_sel[path] = auto_audio_pick(streams) if (self.chk_cz.isChecked() and streams) \
                    else [st["index"] for st in streams]
        sel = self._a_sel.get(path)
        if not streams or not sel or len(sel) == len(streams):
            return ["-map", "0:a?"]
        maps = []
        for n, idx in enumerate(sel):
            maps += ["-map", f"0:{idx}"]
        for n in range(len(sel)):
            maps += [f"-disposition:a:{n}", "default" if n == 0 else "0"]
        return maps

    def _get_audio_track_maps_by_file(self):
        return {p: self._audio_maps_for(p) for p in self.files}

    def _get_audio_track_maps(self):
        return ["-map", "0:a?"]


# ══════════════════════════════════════════════════════════════════════════════
#  MODUL 2 – AUDIO CONVERTER
# ══════════════════════════════════════════════════════════════════════════════

AUDIO_EXTS = {".mp3",".wav",".flac",".ogg",".aac",".m4a",".opus",".wma",".aiff"}
AUDIO_FMTS = ["MP3","WAV","FLAC","OGG","AAC","M4A","OPUS","WMA"]
AUDIO_BR   = ["64k","96k","128k","160k","192k","256k","320k"]
AUDIO_SR   = ["22050","44100","48000"]
AUDIO_EXT  = {"MP3":".mp3","WAV":".wav","FLAC":".flac","OGG":".ogg",
              "AAC":".aac","M4A":".m4a","OPUS":".opus","WMA":".wma"}


# ── Audio profily ─────────────────────────────────────────────────────────────
AUDIO_PROFILES = {
    "— Vlastní nastavení —": None,
    "📱 Mobil / úsporný  (MP3 128k)": {
        "fmt": "MP3", "br": "128k", "sr": "44100", "ch": "Stereo", "vbr": False, "vbr_q": 4},
    "🎧 Standard  (MP3 192k)": {
        "fmt": "MP3", "br": "192k", "sr": "44100", "ch": "Stereo", "vbr": False, "vbr_q": 4},
    "💿 Vysoká kvalita  (MP3 320k)": {
        "fmt": "MP3", "br": "320k", "sr": "44100", "ch": "Stereo", "vbr": False, "vbr_q": 4},
    "🎚 MP3 VBR V0  (nejlepší proměnný)": {
        "fmt": "MP3", "br": "320k", "sr": "44100", "ch": "Stereo", "vbr": True, "vbr_q": 0},
    "🗄 Archiv bez ztrát  (FLAC)": {
        "fmt": "FLAC", "br": "192k", "sr": "44100", "ch": "Stereo", "vbr": False, "vbr_q": 4},
    "🎼 Studio  (WAV 48 kHz)": {
        "fmt": "WAV", "br": "192k", "sr": "48000", "ch": "Stereo", "vbr": False, "vbr_q": 4},
    "🚗 Auto / Apple  (M4A AAC 256k)": {
        "fmt": "M4A", "br": "256k", "sr": "44100", "ch": "Stereo", "vbr": False, "vbr_q": 4},
    "🎙 Podcast / řeč  (OPUS 64k mono)": {
        "fmt": "OPUS", "br": "64k", "sr": "48000", "ch": "Mono", "vbr": False, "vbr_q": 4},
    "📻 Open formát  (OGG Vorbis 160k)": {
        "fmt": "OGG", "br": "160k", "sr": "44100", "ch": "Stereo", "vbr": False, "vbr_q": 4},
}


class AudioWorker(QThread):
    progress  = pyqtSignal(int, int)
    file_done = pyqtSignal(str, bool)
    all_done  = pyqtSignal(int, int)

    def __init__(self, files, out_dir, fmt, bitrate, sr, ch, ffmpeg, vbr=False, vbr_q=4,
                 rel_root=None, overwrite=True, copy_other=False):
        super().__init__()
        self.rel_root=rel_root; self.overwrite=overwrite; self.copy_other=copy_other
        self.files=files; self.out_dir=out_dir; self.fmt=fmt
        self.bitrate=bitrate; self.sr=sr; self.ch=ch
        self.ffmpeg=ffmpeg; self._cancel=False
        self.vbr=vbr; self.vbr_q=vbr_q
        self.errors=[]; self.outputs=[]

    def cancel(self): self._cancel=True

    def run(self):
        ok=failed=0; total=len(self.files); ext=AUDIO_EXT[self.fmt]
        for i,src in enumerate(self.files):
            if self._cancel: break
            self.progress.emit(i+1, total)
            out_dir = self.out_dir or str(Path(src).parent)
            if self.rel_root:      # celá složka: zachovat strukturu podsložek
                rel = Path(src).relative_to(self.rel_root)
                out_dir = str(Path(out_dir) / rel.parent)
            os.makedirs(out_dir, exist_ok=True)
            dst = os.path.join(out_dir, Path(src).stem + ext)
            if self.rel_root and os.path.exists(dst) and not self.overwrite and os.path.abspath(dst) != os.path.abspath(src):
                ok += 1; self.file_done.emit(Path(src).name, True); continue
            if os.path.abspath(dst) == os.path.abspath(src):
                # Stejný formát do stejné složky (např. MP3→MP3): ffmpeg nesmí zapisovat
                # do vstupního souboru, a originál nechceme přepsat → přípona _converted
                dst = os.path.join(out_dir, Path(src).stem + "_converted" + ext)
            f = self.fmt
            sr = self.sr
            if f == "OPUS" and str(sr) not in ("48000", "24000", "16000", "12000", "8000"):
                sr = "48000"   # libopus nepodporuje např. 44100 Hz
            if FFPROBE:
                try:
                    pr = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "a",
                                         "-show_entries", "stream=index", "-of", "csv=p=0", src],
                                        capture_output=True, text=True, timeout=30)
                    if pr.returncode == 0 and not pr.stdout.strip():
                        failed += 1
                        self.errors.append(f"{Path(src).name}: soubor neobsahuje zvukovou stopu")
                        self.file_done.emit(Path(src).name, False)
                        continue
                except Exception:
                    pass   # ffprobe selhal → necháme rozhodnout ffmpeg
            cmd = [self.ffmpeg, "-y", "-i", src]
            if Path(src).suffix.lower() in VIDEO_EXTS:
                cmd += ["-vn"]   # ze zdrojového videa jen zvuk; u audia zůstává obálka alba
            cmd += ["-map_metadata","0","-ar",str(sr),"-ac",str(self.ch)]
            if f=="WAV":
                cmd+=["-map","0:a","-c:a","pcm_s16le"]
            elif f=="FLAC":
                cmd+=["-c:a","flac"]
            elif f=="MP3":
                cmd+=["-c:a","libmp3lame","-id3v2_version","3"]
                if self.vbr:
                    cmd+=["-q:a",str(self.vbr_q)]  # VBR 0=nejlepsi, 9=nejhorsi
                else:
                    cmd+=["-b:a",self.bitrate]      # CBR
            elif f in ("AAC","M4A"):
                cmd+=["-c:a","aac","-b:a",self.bitrate]
            elif f=="OGG":
                cmd+=["-map","0:a","-c:a","libvorbis"]
                if self.vbr:
                    cmd+=["-q:a",str(self.vbr_q)]  # VBR -1..10
                else:
                    cmd+=["-b:a",self.bitrate]
            elif f=="OPUS":
                cmd+=["-map","0:a","-c:a","libopus"]
                if self.vbr:
                    cmd+=["-vbr","on","-compression_level","10"]
                else:
                    cmd+=["-b:a",self.bitrate,"-vbr","off"]
            elif f=="WMA":
                cmd+=["-c:a","wmav2","-b:a",self.bitrate]
            else:
                cmd+=["-c:a","libmp3lame","-b:a",self.bitrate]
            cmd.append(dst)
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
                if r.returncode == 0: ok+=1; self.outputs.append(dst); self.file_done.emit(Path(src).name, True)
                else:
                    failed+=1
                    lines = [l for l in (r.stderr or "").strip().splitlines() if l.strip()]
                    self.errors.append(f"{Path(src).name}: {lines[-1] if lines else 'ffmpeg chyba ' + str(r.returncode)}")
                    self.file_done.emit(Path(src).name, False)
            except Exception as ex:
                failed+=1; self.errors.append(f"{Path(src).name}: {ex}")
                self.file_done.emit(Path(src).name, False)
        if self.rel_root and self.copy_other and not self._cancel and self.out_dir \
                and os.path.abspath(self.out_dir) != os.path.abspath(self.rel_root):
            for f in Path(self.rel_root).rglob("*"):         # obálky, playlisty, texty…
                if f.is_file() and f.suffix.lower() not in AUDIO_EXTS:
                    d2 = Path(self.out_dir) / f.relative_to(self.rel_root)
                    d2.parent.mkdir(parents=True, exist_ok=True)
                    if self.overwrite or not d2.exists(): shutil.copy2(f, d2)
        self.all_done.emit(ok, failed)



class ID3LookupWorker(QThread):
    """Doplní tagy (interpret, název, album, rok) z MusicBrainz nebo Last.fm.
    Údaje bere z existujících tagů, jinak z názvu souboru ve tvaru „Interpret - Název“."""
    result   = pyqtSignal(str, str, str)   # název souboru, "ok"/"fail", popis
    finished = pyqtSignal(int, int)        # tagováno, nenalezeno

    UA = "MediaForge/%s ( https://github.com/krovak1/mediaforge )" % APP_VERSION

    def __init__(self, files, source, lastfm_key=""):
        super().__init__()
        self.files = list(files); self.source = source
        self.lastfm_key = lastfm_key; self._cancel = False

    def cancel(self): self._cancel = True

    @staticmethod
    def guess(path):
        """(interpret, název) z tagů nebo z názvu souboru."""
        artist = title = ""
        try:
            import mutagen
            t = mutagen.File(path, easy=True)
            if t:
                artist = (t.get("artist") or [""])[0]
                title  = (t.get("title") or [""])[0]
        except Exception:
            pass
        if not title:
            stem = re.sub(r"^\s*\d{1,3}\s*[-._)]\s*", "", Path(path).stem)   # „01 - “
            if " - " in stem:
                a, t2 = stem.split(" - ", 1)
                artist = artist or a.strip(); title = t2.strip()
            else:
                title = stem.strip()
        return artist.strip(), title.strip()

    def _get_json(self, url):
        import urllib.request
        req = urllib.request.Request(url, headers={"User-Agent": self.UA})
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read().decode("utf-8"))

    def _musicbrainz(self, artist, title):
        import urllib.parse
        q = f'recording:"{title}"' + (f' AND artist:"{artist}"' if artist else "")
        d = self._get_json("https://musicbrainz.org/ws/2/recording?" +
                           urllib.parse.urlencode({"query": q, "fmt": "json", "limit": 1}))
        recs = d.get("recordings") or []
        if not recs:
            return None
        r = recs[0]
        rel = (r.get("releases") or [{}])[0]
        return {"title": r.get("title", title),
                "artist": ((r.get("artist-credit") or [{}])[0]).get("name", artist),
                "album": rel.get("title", ""),
                "date": (rel.get("date") or "")[:4]}

    def _lastfm(self, artist, title):
        import urllib.parse
        base = "https://ws.audioscrobbler.com/2.0/?"
        d = self._get_json(base + urllib.parse.urlencode({
            "method": "track.search", "track": title, "artist": artist,
            "api_key": self.lastfm_key, "format": "json", "limit": 1}))
        m = (((d.get("results") or {}).get("trackmatches") or {}).get("track")) or []
        if not m:
            return None
        a, t = m[0].get("artist", artist), m[0].get("name", title)
        info = {"title": t, "artist": a, "album": "", "date": ""}
        try:
            i = self._get_json(base + urllib.parse.urlencode({
                "method": "track.getInfo", "track": t, "artist": a,
                "api_key": self.lastfm_key, "format": "json"}))
            info["album"] = ((i.get("track") or {}).get("album") or {}).get("title", "")
        except Exception:
            pass
        return info

    def run(self):
        ok = fail = 0
        for path in self.files:
            if self._cancel: break
            name = Path(path).name
            try:
                artist, title = self.guess(path)
                if not title:
                    raise ValueError("nelze určit název skladby")
                info = (self._lastfm if self.source == "Last.fm" else self._musicbrainz)(artist, title)
                if not info:
                    fail += 1; self.result.emit(name, "fail", "nenalezeno"); continue
                import mutagen
                t = mutagen.File(path, easy=True)
                if t is None:
                    raise ValueError("formát nepodporuje tagy")
                if t.tags is None:
                    t.add_tags()
                for k in ("artist", "title", "album", "date"):
                    if info.get(k):
                        t[k] = info[k]
                t.save()
                ok += 1
                self.result.emit(name, "ok", " – ".join(x for x in (info["artist"], info["title"], info["album"]) if x))
            except Exception as ex:
                fail += 1; self.result.emit(name, "fail", str(ex)[:120])
            if self.source != "Last.fm":
                time.sleep(1.1)    # MusicBrainz: max. 1 dotaz za sekundu
        self.finished.emit(ok, fail)


# ══════════════════════════════════════════════════════════════════════════════
#  MODUL – VYPÁLENÍ TITULKŮ DO OBRAZU
# ══════════════════════════════════════════════════════════════════════════════

class SubtitleBurnWorker(QThread):
    """Vypálí titulky do videa pomocí ffmpeg subtitles/ass filtru."""
    progress  = pyqtSignal(float, float, float)   # pct, fps, eta
    log       = pyqtSignal(str)
    file_done = pyqtSignal(int, bool, str)
    all_done  = pyqtSignal()

    def __init__(self, tasks, style, ffmpeg):
        super().__init__()
        # tasks = list of (video_path, subtitle_path, out_path)
        self.tasks  = tasks
        self.style  = style
        self.ffmpeg = ffmpeg
        self._stop  = False
        self._proc  = None

    def stop(self):
        self._stop = True
        if self._proc:
            try: self._proc.terminate()
            except: pass

    def _get_duration(self, path):
        ffprobe = self.ffmpeg.replace("ffmpeg", "ffprobe")
        try:
            r = subprocess.run([ffprobe, "-v","quiet","-print_format","json",
                "-show_format", path], capture_output=True, text=True, timeout=10)
            return float(json.loads(r.stdout).get("format",{}).get("duration",0))
        except: return 0

    def _qt_to_ass(self, hex_color):
        """Převod Qt barvy (#RRGGBB) na ASS formát (&H00BBGGRR&)."""
        h = hex_color.lstrip("#")
        if len(h) == 6:
            r, g, b = h[0:2], h[2:4], h[4:6]
            return f"&H00{b}{g}{r}&"
        return "&H00FFFFFF&"

    def _make_ass_file(self, srt_path):
        """
        Vygeneruje dočasný ASS soubor z SRT s aplikovanými styly z UI.
        Toto je spolehlivější než force_style – máme plnou kontrolu nad styly.
        """
        import tempfile, re as _re, os
        s = self.style

        align_map = {"Dole (střed)": 2, "Dole (vlevo)": 1, "Dole (vpravo)": 3,
                     "Nahoře (střed)": 8, "Uprostřed": 5}
        alignment = align_map.get(s.get("alignment", "Dole (střed)"), 2)
        bold      = -1 if s.get("bold",   False) else 0
        italic    = -1 if s.get("italic", False) else 0
        fontsize  = s.get("fontsize", 24)
        margin_v  = s.get("margin_v", 20)

        # ASS hlavička s naším stylem
        ass_header = (
            "[Script Info]\n"
            "ScriptType: v4.00+\n"
            "PlayResX: 1920\n"
            "PlayResY: 1080\n"
            "ScaledBorderAndShadow: yes\n"
            "\n"
            "[V4+ Styles]\n"
            "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,"
            "OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,"
            "ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,"
            "Alignment,MarginL,MarginR,MarginV,Encoding\n"
            f"Style: Default,{s.get('font','Arial')},{fontsize},"
            f"{self._qt_to_ass(s.get('color','#ffffff'))},"
            f"{self._qt_to_ass(s.get('color','#ffffff'))},"
            f"{self._qt_to_ass(s.get('outline_color','#000000'))},"
            f"{self._qt_to_ass(s.get('back_color','#000000'))},"
            f"{bold},{italic},0,0,100,100,0,0,1,"
            f"{s.get('outline',2)},{s.get('shadow',1)},"
            f"{alignment},10,10,{margin_v},1\n"
            "\n"
            "[Events]\n"
            "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n"
        )

        # Parsuj SRT a převeď na ASS dialogue řádky
        try:
            with open(srt_path, encoding="utf-8", errors="replace") as f:
                raw = f.read()
        except Exception:
            return srt_path  # fallback na originál

        def srt2ass_time(t):
            """00:01:23,456 → 0:01:23.46"""
            try:
                t = t.strip().replace(",",".")
                h, m, rest = t.split(":")
                s2, ms = rest.split(".")
                return f"{int(h)}:{int(m):02d}:{int(s2):02d}.{ms[:2]}"
            except Exception:
                return "0:00:00.00"

        dialogues = []
        # SRT blok: cislo, cas --> cas, text...




        blocks = _re.split(r"\n\s*\n", raw.strip())
        for block in blocks:
            lines2 = block.strip().splitlines()
            if len(lines2) < 3: continue
            # Druhý řádek je čas
            time_line = lines2[1]
            if "-->" not in time_line: continue
            start_s, end_s = time_line.split("-->")
            text_lines = lines2[2:]
            # Odstraň HTML tagy (<i>, <b> atd.)
            text = "\\N".join(
                _re.sub(r"<[^>]+>", "", l) for l in text_lines
            )
            dialogues.append(
                f"Dialogue: 0,{srt2ass_time(start_s)},{srt2ass_time(end_s)},"
                f"Default,,0,0,0,,{text}"
            )

        ass_content = ass_header + "\n".join(dialogues)

        # Ulož do /tmp
        tmp = os.path.join(tempfile.gettempdir(),
                           f"mf_styled_{os.getpid()}.ass")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(ass_content)
        return tmp

    def _build_style_str(self):
        """Sestaví force_style string – záloha pokud _make_ass_file selže."""
        s = self.style
        align_map = {"Dole (střed)":"2","Dole (vlevo)":"1","Dole (vpravo)":"3",
                     "Nahoře (střed)":"8","Uprostřed":"5"}
        bold   = 1 if s.get("bold",   False) else 0
        italic = 1 if s.get("italic", False) else 0
        parts = [
            f"FontName={s.get('font','Arial')}",
            f"FontSize={s.get('fontsize', 24)}",
            f"PrimaryColour={self._qt_to_ass(s.get('color','#ffffff'))}",
            f"OutlineColour={self._qt_to_ass(s.get('outline_color','#000000'))}",
            f"BackColour={self._qt_to_ass(s.get('back_color','#000000'))}",
            f"Outline={s.get('outline',2)}",
            f"Shadow={s.get('shadow',1)}",
            f"Bold={bold}", f"Italic={italic}",
            f"Alignment={align_map.get(s.get('alignment','Dole (střed)'),'2')}",
            f"MarginV={s.get('margin_v', 20)}",
        ]
        return ",".join(parts)

    def _escape_sub_path(self, subtitle):
        """Escapuje cestu k titulkům pro ffmpeg subtitles filtr."""
        p = str(Path(subtitle).resolve())
        p = p.replace("\\", "\\\\")  # backslash → \\
        p = p.replace("'", "\\'")         # apostrof → \'
        p = p.replace(":", "\\:")         # dvojtečka → \:
        return p

    def _safe_sub_path(self, subtitle):
        """Zkopíruje subtitle do /tmp pokud cesta obsahuje problematické znaky."""
        import tempfile as _tf, shutil as _sh
        p = str(Path(subtitle).resolve())
        bad_chars = set(":'[]{}|\\")
        if any(c in p for c in bad_chars):
            ext = Path(subtitle).suffix
            tmp = os.path.join(_tf.gettempdir(), f"mf_sub_{os.getpid()}{ext}")
            _sh.copy2(subtitle, tmp)
            self._tmp_sub = tmp
            return tmp
        self._tmp_sub = None
        return p

    def _build_cmd(self, video, subtitle, out):
        s         = self.style
        gpu       = s.get("gpu", "cpu")
        vcodec    = s.get("vcodec", "h264")
        crf       = s.get("crf", 18)
        preset    = s.get("preset", "medium")
        bitrate   = s.get("bitrate", 0)
        vaapi_dev = s.get("vaapi_dev", VAAPI_DEV)

        _is_win = platform.system() == "Windows"
        enc_map = {
            ("h264","nvidia"): "h264_nvenc",
            ("h265","nvidia"): "hevc_nvenc",
            ("h264","amd"):    "h264_amf"  if _is_win else "h264_vaapi",
            ("h265","amd"):    "hevc_amf"  if _is_win else "hevc_vaapi",
            ("h264","intel"):  "h264_qsv"  if _is_win else "h264_vaapi",
            ("h265","intel"):  "hevc_qsv"  if _is_win else "hevc_vaapi",
            ("h264","cpu"):    "libx264",
            ("h265","cpu"):    "libx265",
            ("xvid","cpu"):    "libxvid",
        }
        encoder   = enc_map.get((vcodec, gpu), "libx264")
        use_vaapi = encoder in ("h264_vaapi", "hevc_vaapi")
        use_nvenc = encoder in ("h264_nvenc", "hevc_nvenc")
        use_amf   = encoder in ("h264_amf",   "hevc_amf")
        use_qsv   = encoder in ("h264_qsv",   "hevc_qsv")

        # Video filtr řetězec (CPU část – scale + subtitles + aspect)
        vf_parts = []

        # 1) Scale (CPU, musí být před hwupload)
        res_map = {
            "4K (3840×2160)":    "3840:2160",
            "1080p (1920×1080)": "1920:1080",
            "720p (1280×720)":   "1280:720",
            "480p (854×480)":    "854:480",
        }
        scale = res_map.get(s.get("resolution","Original"), "")
        if scale:
            vf_parts.append(f"scale={scale}:force_original_aspect_ratio=decrease")

        # 2) HDR→SDR tonemapping (CPU, PŘED subtitles a hwupload)
        hdr_active = s.get("hdr_sdr", False)
        if hdr_active:
            vf_parts += ["zscale=t=linear:npl=100", "format=gbrpf32le",
                         "zscale=p=bt709", "tonemap=hable:desat=0",
                         "zscale=t=bt709:m=bt709:r=tv", "format=yuv420p"]

        # 3) Subtitles filtr
        safe_sub = self._safe_sub_path(subtitle)
        sub_ext  = Path(safe_sub).suffix.lower()
        if sub_ext == '.srt':
            ass_path = self._make_ass_file(safe_sub)
            ass_esc  = self._escape_sub_path(ass_path)
            vf_parts.append("ass='" + ass_esc + "'")
        else:
            sub_esc   = self._escape_sub_path(safe_sub)
            style_str = self._build_style_str()
            vf_parts.append("subtitles=filename='" + sub_esc + "':force_style='" + style_str + "'")

        # 4) Poměr stran
        aspect = s.get("aspect", "")
        if aspect and aspect not in ("", "Automaticky"):
            dar = aspect.split()[0].replace(":", "/")
            vf_parts.append(f"setdar={dar}")

        vf_cpu = ",".join(vf_parts)

        # Sestav příkaz
        cmd = [self.ffmpeg, "-y"]

        if use_vaapi:
            if hdr_active:
                # HDR→SDR: SW dekódování, HW enkódování
                cmd += ["-init_hw_device", f"vaapi=va:{vaapi_dev}",
                        "-filter_hw_device", "va",
                        "-i", video]
                vaapi_suffix = "hwupload"
            else:
                cmd += ["-vaapi_device", vaapi_dev, "-i", video]
                vaapi_suffix = "format=nv12,hwupload"
            cmd += ["-vf", vf_cpu + "," + vaapi_suffix]
            cmd += ["-c:v", encoder]
            cmd += ["-b:v", f"{bitrate}k"] if bitrate > 0 else ["-global_quality", str(crf)]
        elif use_nvenc:
            cmd += ["-hwaccel", "cuda", "-i", video]
            cmd += ["-vf", vf_cpu, "-c:v", encoder]
            cmd += ["-b:v", f"{bitrate}k"] if bitrate > 0 else ["-cq", str(crf)]
            cmd += ["-preset", "p4"]
        elif use_amf:
            cmd += ["-i", video, "-vf", vf_cpu, "-c:v", encoder]
            cmd += ["-b:v", f"{bitrate}k"] if bitrate > 0 else ["-qp_i", str(crf), "-qp_p", str(crf)]
        elif use_qsv:
            cmd += ["-hwaccel", "qsv", "-i", video, "-vf", vf_cpu, "-c:v", encoder]
            cmd += ["-b:v", f"{bitrate}k"] if bitrate > 0 else ["-global_quality", str(crf)]
        else:
            cmd += ["-i", video, "-vf", vf_cpu, "-c:v", encoder]
            if bitrate > 0:
                cmd += ["-b:v", f"{bitrate}k"]
            elif encoder in ("libx264", "libx265"):
                cmd += ["-crf", str(crf), "-preset", preset]
            elif encoder == "libxvid":
                cmd += ["-q:v", str(max(1, min(10, int(crf/5)+2)))]

        # FPS
        fps = s.get("fps", 0)
        if fps and float(fps) > 0:
            cmd += ["-r", str(fps)]

        # Audio výstup
        audio_mode = s.get("audio_mode", "copy")
        audio_maps = (s.get("audio_maps_by") or {}).get(video) or s.get("audio_maps", ["-map", "0:a?"])
        if audio_mode == "strip":
            cmd += ["-an", "-map", "0:v:0"]
        elif audio_mode == "copy":
            cmd += ["-c:a", "copy", "-map", "0:v:0"] + audio_maps
        else:
            aenc_map = {
                "aac":    "aac",  "mp3":    "libmp3lame",
                "opus":   "libopus", "vorbis": "libvorbis",
                "flac":   "flac", "ac3":    "ac3",
                "eac3":   "eac3", "pcm":    "pcm_s16le",
            }
            aenc = aenc_map.get(audio_mode, "aac")
            cmd += ["-c:a", aenc]
            abr = s.get("audio_br", "192k")
            if audio_mode not in ("flac","pcm") and abr:
                cmd += ["-b:a", abr]
            asr = s.get("audio_sr", "")
            if asr: cmd += ["-ar", asr]
            ach_map = {"Mono":"1","Stereo":"2","5.1":"6","7.1":"8"}
            ach = ach_map.get(s.get("audio_ch",""), "")
            if ach: cmd += ["-ac", ach]
            cmd += ["-map", "0:v:0"] + audio_maps
        cmd.append(out)
        return cmd
    def run(self):
        for idx, (video, subtitle, out) in enumerate(self.tasks):
            if self._stop: break
            self.log.emit(f"▶ {Path(video).name}  +  {Path(subtitle).name}")
            duration = self._get_duration(video)
            os.makedirs(Path(out).parent, exist_ok=True)
            cmd = self._build_cmd(video, subtitle, out)
            self.log.emit("  CMD: " + " ".join(f"\"{a}\"" if " " in a else a for a in cmd))
            try:
                self._proc = subprocess.Popen(cmd, stderr=subprocess.PIPE,
                    universal_newlines=True, encoding="utf-8", errors="replace")
                for line in self._proc.stderr:
                    if self._stop: self._proc.terminate(); break
                    tm = re.search(r"time=(\d+):(\d+):(\d+\.\d+)", line)
                    fp = re.search(r"fps=\s*([\d.]+)", line)
                    sp = re.search(r"speed=\s*([\d.]+)x", line)
                    if tm and duration > 0:
                        h,m,s2 = tm.groups()
                        cur = int(h)*3600+int(m)*60+float(s2)
                        pct = min(cur/duration*100, 100)
                        fps = float(fp.group(1)) if fp else 0
                        eta = (duration-cur)/float(sp.group(1)) if sp and float(sp.group(1))>0 else 0
                        self.progress.emit(pct, fps, eta)
                    self.log.emit(line.rstrip())
                self._proc.wait()
                ok = self._proc.returncode == 0 and not self._stop
                self.file_done.emit(idx, ok, "OK" if ok else "Chyba")
            except Exception as e:
                self.file_done.emit(idx, False, str(e))
        self.all_done.emit()


class ThreadSafeUI(QWidget):
    """Základ stránky, která spouští práci ve vlákně: self._ui(funkce, argumenty…) provede
    volání bezpečně v GUI vlákně (Qt widgety se z jiných vláken měnit nesmí)."""
    ui_call = pyqtSignal(object)

    def __init__(self):
        super().__init__()
        self.ui_call.connect(self._ui_exec)

    def _ui(self, fn, *args):
        self.ui_call.emit(functools.partial(fn, *args))

    def _ui_exec(self, call):
        try:
            call()
        except RuntimeError:     # widget mezitím zanikl (zavřené okno)
            pass


class FrameGrabWorker(QThread):
    """Vytáhne jeden snímek z videa na pozadí náhledu titulků."""
    done = pyqtSignal(str)

    def __init__(self, video, ffmpeg):
        super().__init__()
        self.video, self.ffmpeg = video, ffmpeg

    def run(self):
        import tempfile
        out = os.path.join(tempfile.gettempdir(), f"mf_frame_{os.getpid()}.png")
        for ss in ("20", "3", "0"):
            try:
                if os.path.exists(out):
                    os.remove(out)
                subprocess.run([self.ffmpeg, "-y", "-ss", ss, "-i", self.video, "-frames:v", "1",
                                "-vf", "scale=960:-2", out],
                               capture_output=True, timeout=25)
                if os.path.exists(out) and os.path.getsize(out) > 0:
                    self.done.emit(out); return
            except Exception:
                pass
        self.done.emit("")


class SubtitlePreview(QWidget):
    """Náhled titulků na snímku 16:9. Velikost písma, obrys, stín i okraje se počítají
    v jednotkách 1080p (stejně jako ASS soubor, který se vypaluje), takže náhled
    odpovídá výsledku na videu 720p, 1080p i 4K."""
    RES = {"720p": 720, "1080p": 1080, "4K": 2160}

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(190)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.style_d = {}
        self.text = "Ukázkový titulek\nna dvou řádcích"
        self.res = "1080p"
        self.bg = None

    def sizeHint(self):
        return QSize(420, 240)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return int(w * 9 / 16)

    def set_style(self, d):
        self.style_d = d; self.update()

    def set_res(self, r):
        self.res = r; self.update()

    def set_frame(self, path):
        self.bg = QPixmap(path) if path else None
        self.update()

    def set_text(self, t):
        self.text = t or "Ukázkový titulek\nna dvou řádcích"; self.update()

    def _backdrop(self, p, r):
        if self.bg is not None and not self.bg.isNull():
            pm = self.bg.scaled(int(r.width()), int(r.height()), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap(int(r.x()), int(r.y()), pm, int((pm.width() - r.width()) / 2),
                         int((pm.height() - r.height()) / 2), int(r.width()), int(r.height()))
            return
        g = QLinearGradient(r.topLeft(), r.bottomLeft())      # zástupná „scéna“
        g.setColorAt(0, QColor("#3b6a9c")); g.setColorAt(.62, QColor("#9ec1d9")); g.setColorAt(.621, QColor("#3d5a3a"))
        g.setColorAt(1, QColor("#1f2f1d"))
        p.fillRect(r, QBrush(g))
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(255, 255, 255, 60))
        p.drawEllipse(QPointF(r.x() + r.width() * .72, r.y() + r.height() * .2), r.width() * .07, r.width() * .07)
        path = QPainterPath(); path.moveTo(r.x(), r.y() + r.height() * .66)
        path.cubicTo(r.x() + r.width() * .25, r.y() + r.height() * .5, r.x() + r.width() * .5, r.y() + r.height() * .7,
                     r.right(), r.y() + r.height() * .55)
        path.lineTo(r.right(), r.bottom()); path.lineTo(r.x(), r.bottom()); path.closeSubpath()
        p.setBrush(QColor("#2d4a2b")); p.drawPath(path)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        w = self.width(); h = min(self.height(), int(w * 9 / 16)); w = int(h * 16 / 9)
        r = QRectF((self.width() - w) / 2, 0, w, h)
        clip = QPainterPath(); clip.addRoundedRect(r, 12, 12)
        p.setClipPath(clip)
        self._backdrop(p, r)
        s = self.style_d
        k = r.height() / 1080.0                      # 1 jednotka ASS (1080p) → pixely náhledu
        size = max(1.0, float(s.get("fontsize", 54))) * k
        f = QFont(s.get("font", "Arial"))
        f.setPixelSize(max(1, int(round(size))))
        f.setBold(bool(s.get("bold"))); f.setItalic(bool(s.get("italic")))
        fm = QFontMetricsF(f)
        lines = [l for l in self.text.split("\n") if l.strip()][:3] or [" "]
        lh = fm.lineSpacing()
        total = lh * len(lines)
        align = s.get("alignment", "Dole (střed)")
        mv = float(s.get("margin_v", 20)) * k
        if align.startswith("Nahoře"):
            top = r.top() + mv
        elif align == "Uprostřed":
            top = r.center().y() - total / 2
        else:
            top = r.bottom() - mv - total
        outline = float(s.get("outline", 2)) * k
        shadow = float(s.get("shadow", 1)) * k
        col = QColor(s.get("color", "#ffffff")); ocol = QColor(s.get("outline_color", "#000000"))
        side = 10 / 1920.0 * r.width()
        for i, line in enumerate(lines):
            tw = fm.horizontalAdvance(line)
            if "vlevo" in align:
                x = r.left() + side
            elif "vpravo" in align:
                x = r.right() - side - tw
            else:
                x = r.center().x() - tw / 2
            y = top + i * lh + fm.ascent()
            path = QPainterPath(); path.addText(QPointF(x, y), f, line)
            if shadow > 0:
                p.save(); p.translate(shadow, shadow); p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(0, 0, 0, 150)); p.drawPath(path); p.restore()
            if outline > 0:
                pen = QPen(ocol, outline * 2); pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(path)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(col); p.drawPath(path)
        # popisek rozlišení
        p.setClipping(False)
        px = int(round(float(s.get("fontsize", 54)) / 1080.0 * self.RES.get(self.res, 1080)))
        tag = f"{self.res}  ·  písmo {px} px"
        tf = QFont(self.font()); tf.setPixelSize(11); tf.setWeight(QFont.Weight.DemiBold); p.setFont(tf)
        tw = QFontMetricsF(tf).horizontalAdvance(tag) + 16
        badge = QRectF(r.right() - tw - 8, r.top() + 8, tw, 20)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(0, 0, 0, 150)); p.drawRoundedRect(badge, 10, 10)
        p.setPen(QColor("#ffffff")); p.drawText(badge, int(Qt.AlignmentFlag.AlignCenter), tag)
        p.setPen(QPen(QColor(C["border"]), 1)); p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r.adjusted(.5, .5, -.5, -.5), 12, 12)
        p.end()


class SubtitleBurnPage(AudioSelMixin, ThreadSafeUI):
    def __init__(self):
        super().__init__()
        self.video_files = []   # [(video_path, subtitle_path)]
        self.worker = None
        self._setup()

    def _setup(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0,0,0,0)
        lay.setSpacing(0)
        lay.addWidget(page_header("🔤 Vypálení titulků",
            "Hardcode titulků přímo do obrazu  •  SRT / ASS / VTT  •  nastavení stylu"))

        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setContentsMargins(8,8,8,8)
        cl.setSpacing(0)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(14)

        left_sw = QWidget()
        cl_left = QVBoxLayout(left_sw)
        cl_left.setContentsMargins(8,8,4,8)
        cl_left.setSpacing(8)

        # ── LEVÝ PANEL – soubory ─────────────────────────────────────────────
        left = cl_left
        left.setSpacing(8)

        # Tabulka párů video+titulky
        pair_lbl = QLabel("Páry video + titulky:")
        pair_lbl.setObjectName("muted")
        left.addWidget(pair_lbl)

        self.pair_table = QTableWidget(0, 3)
        self.pair_table.setHorizontalHeaderLabels(["Video soubor", "Titulky", "Výstup"])
        self.pair_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.pair_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.pair_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.pair_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.pair_table.setMinimumHeight(180)
        left.addWidget(self.pair_table)

        # Tlačítka přidání
        add_row = QHBoxLayout(); add_row.setSpacing(6)
        btn_add_pair = QPushButton("➕ Přidat pár…")
        btn_add_pair.setToolTip("Vyber video soubor a k němu titulky")
        btn_add_pair.clicked.connect(self._add_pair)

        btn_add_dir = QPushButton("📂 Ze složky")
        btn_add_dir.setToolTip("Automaticky spáruje video+titulky se stejným názvem ve složce")
        btn_add_dir.clicked.connect(self._add_from_dir)

        btn_clr = QPushButton("🗑 Vymazat")
        btn_clr.clicked.connect(self._clear)

        add_row.addWidget(btn_add_pair)
        add_row.addWidget(btn_add_dir)
        add_row.addWidget(btn_clr)
        add_row.addStretch()
        self.count_lbl = QLabel("0 párů")
        self.count_lbl.setObjectName("muted")
        add_row.addWidget(self.count_lbl)
        left.addLayout(add_row)

        # ── Embedded titulky z MKV ───────────────────────────────────────────
        mkv_row = QHBoxLayout(); mkv_row.setSpacing(6)
        btn_mkv = QPushButton("📼 Titulky z MKV")
        btn_mkv.setToolTip("Načte seznam titulkových stop z MKV souboru a nechá tě vybrat kterou vypálit")
        btn_mkv.clicked.connect(self._add_from_mkv)
        mkv_row.addWidget(btn_mkv)

        # ── OpenSubtitles ────────────────────────────────────────────────────
        btn_osub = QPushButton("🌐 Stáhnout titulky")
        btn_osub.setToolTip("Vyhledá a stáhne titulky z OpenSubtitles.com\nVyžaduje připojení k internetu")
        btn_osub.clicked.connect(self._download_subtitles)
        mkv_row.addWidget(btn_osub)
        left.addLayout(mkv_row)

        # Výstupní složka
        self.outdir_widget, self._get_outdir, self._set_outdir = make_outdir_row(self, "burn")
        left.addWidget(self.outdir_widget)

        # Suffix výstupního souboru
        suf_row = QHBoxLayout()
        suf_row.addWidget(QLabel("Suffix výstupu:"))
        self.suffix_edit = QLineEdit("_sub")
        self.suffix_edit.setMaximumWidth(100)
        self.suffix_edit.setToolTip("Přidá se za název: film.mp4 → film_sub.mp4")
        suf_row.addWidget(self.suffix_edit)
        suf_row.addStretch()
        left.addLayout(suf_row)

        # Progress
        self.prog = QProgressBar(); self.prog.setValue(0)
        self.prog_lbl = QLabel("Připraveno"); self.prog_lbl.setObjectName("muted")
        left.addWidget(self.prog)
        left.addWidget(self.prog_lbl)

        # Tlačítka start/stop
        btn_row = QHBoxLayout()
        self.btn_start = QPushButton("▶  Vypálit titulky")
        self.btn_start.setObjectName("primary")
        self.btn_start.clicked.connect(self._start)
        self.btn_stop = QPushButton("⏹ Zastavit")
        self.btn_stop.setObjectName("danger")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._stop)
        btn_row.addWidget(self.btn_start, 3); btn_row.addWidget(self.btn_stop, 1)
        left.addLayout(btn_row)

        # Log
        self.log_box = QTextEdit(); self.log_box.setReadOnly(True)
        self.log_box.setMaximumHeight(120)
        left.addWidget(QLabel("Log:")); left.addWidget(self.log_box)

        # ── PRAVÝ PANEL – nastavení stylu ───────────────────────────────────
        right = QVBoxLayout()
        right.setSpacing(14)
        right.setAlignment(Qt.AlignmentFlag.AlignTop)

        # Náhled titulků na snímku 720p / 1080p / 4K
        grp_prev = QGroupBox("Náhled")
        gv = QVBoxLayout(grp_prev); gv.setContentsMargins(10, 12, 10, 10); gv.setSpacing(8)
        self.preview = SubtitlePreview()
        gv.addWidget(self.preview)
        res_row = QHBoxLayout(); res_row.setSpacing(6)
        self._res_btns = {}
        for rname in ("720p", "1080p", "4K"):
            rb = QPushButton(rname); rb.setObjectName("pill"); rb.setCheckable(False)
            rb.clicked.connect(lambda _=False, r=rname: self._set_preview_res(r))
            res_row.addWidget(rb); self._res_btns[rname] = rb
        res_row.addStretch()
        self.btn_frame = QPushButton("Snímek z videa")
        self.btn_frame.setObjectName("pill")
        self.btn_frame.setToolTip("Použije jako pozadí náhledu snímek z vybraného videa v seznamu")
        self.btn_frame.clicked.connect(self._grab_preview_frame)
        res_row.addWidget(self.btn_frame)
        gv.addLayout(res_row)
        right.addWidget(grp_prev)

        # Styl písma
        grp_font = QGroupBox("Styl písma")
        gf = QGridLayout(grp_font)
        gf.setSpacing(8); gf.setContentsMargins(10,12,10,10)
        gf.setColumnStretch(1,1); gf.setColumnMinimumWidth(0,100)

        def frow(label, widget, r):
            la = QLabel(label); la.setWordWrap(True)
            gf.addWidget(la, r, 0); gf.addWidget(widget, r, 1)

        # Font
        from PyQt6.QtGui import QFontDatabase
        self.combo_font = QComboBox()
        common_fonts = ["Arial","Verdana","Helvetica","Times New Roman",
                        "Courier New","Georgia","Trebuchet MS","Impact",
                        "Comic Sans MS","Tahoma","Calibri","Segoe UI"]
        self.combo_font.addItems(common_fonts)
        self.combo_font.setEditable(True)
        self.combo_font.setToolTip("Název fontu – musí být nainstalován v systému")

        # Velikost
        self.spin_size = QSpinBox()
        self.spin_size.setRange(8, 120); self.spin_size.setValue(54)
        self.spin_size.setToolTip("Velikost písma v jednotkách 1080p (54 ≈ 5 % výšky obrazu)")
        self.spin_size.setVisible(False)         # zdroj hodnoty; uživatel ovládá posuvník / předvolby

        # Barva textu
        self.btn_color = QPushButton("⬤  Bílá")
        self.btn_color.setStyleSheet("color:black;background:#ffffff;border:1px solid #888;")
        self._font_color = "#ffffff"
        self.btn_color.clicked.connect(lambda: self._pick_color("font"))

        # Barva obrysu
        self.btn_outline_color = QPushButton("⬤  Černá")
        self.btn_outline_color.setStyleSheet("color:white;background:#000000;border:1px solid #888;")
        self._outline_color = "#000000"
        self.btn_outline_color.clicked.connect(lambda: self._pick_color("outline"))

        # Tloušťka obrysu
        self.spin_outline = QSpinBox()
        self.spin_outline.setRange(0, 8); self.spin_outline.setValue(2)

        # Stín
        self.spin_shadow = QSpinBox()
        self.spin_shadow.setRange(0, 8); self.spin_shadow.setValue(1)

        # Styl
        self.chk_bold   = QCheckBox("Tučné");   self.chk_bold.setChecked(False)
        self.chk_italic = QCheckBox("Kurzíva"); self.chk_italic.setChecked(False)

        bold_row = QHBoxLayout()
        bold_row.addWidget(self.chk_bold); bold_row.addWidget(self.chk_italic)
        bold_row.addStretch()
        bold_w = QWidget(); bold_w.setLayout(bold_row)

        frow("Font:", self.combo_font, 0)
        # Velikost: předvolby + posuvník v % výšky obrazu (bez zadávání čísel jako 60+)
        size_box = QWidget(); sb = QVBoxLayout(size_box); sb.setContentsMargins(0,0,0,0); sb.setSpacing(6)
        pre_row = QHBoxLayout(); pre_row.setSpacing(6)
        for label, pct in (("Malé", 4), ("Střední", 5), ("Velké", 6), ("Velmi velké", 8)):
            b = QPushButton(label); b.setObjectName("pill")
            b.clicked.connect(lambda _=False, v=round(pct * 10.8): self.spin_size.setValue(v))
            pre_row.addWidget(b)
        pre_row.addStretch()
        sb.addLayout(pre_row)
        self.size_slider = QSlider(Qt.Orientation.Horizontal)
        self.size_slider.setRange(20, 120); self.size_slider.setValue(self.spin_size.value())
        self.size_info = QLabel(); self.size_info.setObjectName("muted"); self.size_info.setWordWrap(True)
        self.size_slider.valueChanged.connect(self.spin_size.setValue)
        self.spin_size.valueChanged.connect(self._on_size_changed)
        sb.addWidget(self.size_slider); sb.addWidget(self.size_info)
        frow("Velikost:", size_box, 1)
        frow("Barva textu:", self.btn_color, 2)
        frow("Barva obrysu:", self.btn_outline_color, 3)
        frow("Tloušťka obrysu:", self.spin_outline, 4)
        frow("Stín:", self.spin_shadow, 5)
        frow("Styl:", bold_w, 6)
        right.addWidget(grp_font)

        # Pozice
        grp_pos = QGroupBox("Pozice a okraje")
        gp = QGridLayout(grp_pos)
        gp.setSpacing(8); gp.setContentsMargins(10,12,10,10)
        gp.setColumnStretch(1,1); gp.setColumnMinimumWidth(0,100)

        def prow(label, widget, r):
            la = QLabel(label); la.setWordWrap(True)
            gp.addWidget(la, r, 0); gp.addWidget(widget, r, 1)

        self.combo_align = QComboBox()
        self.combo_align.addItems([
            "Dole (střed)","Dole (vlevo)","Dole (vpravo)",
            "Nahoře (střed)","Uprostřed"
        ])

        self.spin_margin_v = QSpinBox()
        self.spin_margin_v.setRange(0,200); self.spin_margin_v.setValue(20)
        self.spin_margin_v.setToolTip("Svislý okraj od okraje obrazu (px)")

        prow("Zarovnání:", self.combo_align, 0)
        prow("Svislý okraj (px @1080p):", self.spin_margin_v, 1)
        right.addWidget(grp_pos)

        # Živý náhled: jakákoli změna stylu se hned promítne
        for sig in (self.combo_font.currentTextChanged, self.spin_size.valueChanged,
                    self.spin_outline.valueChanged, self.spin_shadow.valueChanged,
                    self.chk_bold.toggled, self.chk_italic.toggled,
                    self.combo_align.currentTextChanged, self.spin_margin_v.valueChanged):
            sig.connect(lambda *_: self._refresh_preview())
        self._frame_worker = None
        self.pair_table.currentCellChanged.connect(lambda r, *_: self._on_pair_selected(r))
        self.pair_table.currentCellChanged.connect(lambda *_: self._as_selected())
        self._on_size_changed(self.spin_size.value())
        self._set_preview_res("1080p")

        # ── GPU akcelerace ────────────────────────────────────────────────────
        grp_gpu = QGroupBox("GPU akcelerace")
        gg = QGridLayout(grp_gpu)
        gg.setSpacing(8); gg.setContentsMargins(10,12,10,10)
        gg.setColumnStretch(1,1); gg.setColumnMinimumWidth(0,100)

        def grow(label, widget, r):
            la = QLabel(label); la.setWordWrap(True)
            gg.addWidget(la, r, 0); gg.addWidget(widget, r, 1)

        # GPU combo – stejná logika jako VideoPage
        self.sub_combo_gpu = QComboBox()
        _is_linux_sub = platform.system() == "Linux"
        gpu_labels = {"cpu": "CPU (software)"}
        if "nvidia" in AVAIL_GPUS: gpu_labels["nvidia"] = "NVIDIA (NVENC)"
        if "amd"    in AVAIL_GPUS: gpu_labels["amd"]    = "AMD (VAAPI)"  if _is_linux_sub else "AMD (AMF)"
        if "intel"  in AVAIL_GPUS: gpu_labels["intel"]  = "Intel (VAAPI)" if _is_linux_sub else "Intel (QSV)"
        for key, label in gpu_labels.items():
            self.sub_combo_gpu.addItem(label, key)
        self.sub_combo_gpu.setToolTip("VAAPI/NVENC: rychlejší enkódování po vypálení titulků\nPozor: subtitles filtr vždy pracuje na CPU – dekódování je CPU bez ohledu na GPU")

        # VAAPI zařízení
        self.sub_vaapi_edit = QLineEdit(VAAPI_DEV)
        self.sub_vaapi_edit.setToolTip("VAAPI render zařízení")

        def _sub_update_vaapi():
            key = self.sub_combo_gpu.currentData() or "cpu"
            is_vaapi_gpu = key in ("amd","intel") and platform.system() != "Windows"
            self.sub_vaapi_edit.setVisible(is_vaapi_gpu)
            lbl_item = gg.itemAtPosition(1,0)
            if lbl_item: lbl_item.widget().setVisible(is_vaapi_gpu)
        self.sub_combo_gpu.currentIndexChanged.connect(lambda _: _sub_update_vaapi())

        grow("GPU:", self.sub_combo_gpu, 0)
        grow("VAAPI zařízení:", self.sub_vaapi_edit, 1)
        right.addWidget(grp_gpu)
        _sub_update_vaapi()

        # ── Video výstup ──────────────────────────────────────────────────────
        self.sub_chk_hdr_sdr = QCheckBox("HDR → SDR tonemapping")
        self.sub_chk_hdr_sdr.setToolTip(
            "Převede HDR10 na SDR pomocí zscale+hable tonemap.\n"
            "Vyžaduje ffmpeg s libzimg (standardní build ho obsahuje).")
        right.addWidget(self.sub_chk_hdr_sdr)

        grp_vid = QGroupBox("Video výstup")
        gv = QGridLayout(grp_vid)
        gv.setSpacing(8); gv.setContentsMargins(10,12,10,10)
        gv.setColumnStretch(1,1); gv.setColumnMinimumWidth(0,105)

        def vrow(label, widget, r):
            la = QLabel(label); la.setWordWrap(True)
            gv.addWidget(la, r, 0); gv.addWidget(widget, r, 1)

        # Kodek
        self.combo_vcodec = QComboBox()
        self.combo_vcodec.addItems(["h264","h265","xvid"])
        self.combo_vcodec.setToolTip("h264 = nejlepší kompatibilita\nh265 = menší soubory\nxvid = jen CPU, AVI")
        def _sub_codec_changed():
            is_xvid = self.combo_vcodec.currentText() == "xvid"
            self.sub_combo_gpu.setEnabled(not is_xvid)
            if is_xvid:
                for i in range(self.sub_combo_gpu.count()):
                    if self.sub_combo_gpu.itemData(i) == "cpu":
                        self.sub_combo_gpu.setCurrentIndex(i); break
            # XviD → AVI
            if is_xvid: self.combo_container.setCurrentText("avi")
        self.combo_vcodec.currentIndexChanged.connect(lambda _: _sub_codec_changed())

        # Kontejner
        self.combo_container = QComboBox()
        self.combo_container.addItems(["mp4","mkv","avi","mov"])

        # Rozlišení
        self.sub_combo_res = QComboBox()
        self.sub_combo_res.addItems([
            "Original","4K (3840×2160)","1080p (1920×1080)",
            "720p (1280×720)","480p (854×480)"
        ])
        self.sub_combo_res.setToolTip("Změna rozlišení výstupního videa")

        # Poměr stran
        self.sub_combo_aspect = QComboBox()
        self.sub_combo_aspect.addItems([
            "Automaticky","16:9","4:3","21:9","1:1","2.35:1","9:16 (portrait)"
        ])

        # FPS
        self.sub_combo_fps = QComboBox()
        self.sub_combo_fps.addItems(["Original (0)","23.976","24","25","29.97","30","50","60"])

        # Bitrate
        self.sub_spin_br = QSpinBox()
        self.sub_spin_br.setRange(0,50000); self.sub_spin_br.setValue(0)
        self.sub_spin_br.setToolTip("0 = automaticky (řídí CRF/global_quality)")

        # CRF
        self.spin_crf = QSpinBox()
        self.spin_crf.setRange(0,51); self.spin_crf.setValue(18)
        self.spin_crf.setToolTip("CRF 0=bezztrátový  18=vizuálně bezztrátový  23=výchozí")

        # Preset
        self.combo_preset = QComboBox()
        self.combo_preset.addItems(["ultrafast","veryfast","faster","fast","medium","slow","veryslow"])
        self.combo_preset.setCurrentText("medium")
        self.combo_preset.setToolTip("Platí pro CPU (libx264/libx265)")

        vrow("Kodek:",         self.combo_vcodec,     0)
        vrow("Kontejner:",     self.combo_container,  1)
        vrow("Rozlišení:",     self.sub_combo_res,    2)
        vrow("Poměr stran:",   self.sub_combo_aspect, 3)
        vrow("FPS:",           self.sub_combo_fps,    4)
        vrow("Bitrate (kbps):",self.sub_spin_br,      5)
        vrow("CRF / Quality:", crf_with_slider(self.spin_crf), 6)
        vrow("Preset:",        self.combo_preset,     7)

        # Tlačítko – načíst vše z Video sekce
        btn_from_video = QPushButton("📋 Načíst z Video profilu")
        btn_from_video.setToolTip("Zkopíruje všechna video+audio nastavení z karty Video")
        btn_from_video.clicked.connect(self._load_from_video_settings)
        gv.addWidget(btn_from_video, 8, 0, 1, 2)
        right.addWidget(grp_vid)

        # ── Audio výstup ──────────────────────────────────────────────────────
        grp_aud = QGroupBox("Audio")
        gav = QGridLayout(grp_aud)
        gav.setSpacing(8); gav.setContentsMargins(10,12,10,10)
        gav.setColumnStretch(1,1); gav.setColumnMinimumWidth(0,90)

        def avrow(label, widget, r):
            la = QLabel(label); la.setWordWrap(True)
            gav.addWidget(la, r, 0); gav.addWidget(widget, r, 1)

        self.sub_combo_audio = QComboBox()
        self.sub_combo_audio.addItems([
            "copy – beze změny",
            "aac – AAC",
            "mp3 – MP3",
            "opus – Opus",
            "vorbis – Vorbis",
            "flac – FLAC",
            "ac3 – AC-3",
            "eac3 – E-AC-3",
            "pcm – PCM",
            "strip – odebrat",
        ])
        self.sub_combo_audio_br = QComboBox()
        self.sub_combo_audio_br.addItems(["64k","96k","128k","160k","192k","256k","320k"])
        self.sub_combo_audio_br.setCurrentText("192k")

        self.sub_combo_audio_sr = QComboBox()
        self.sub_combo_audio_sr.addItems(["Původní","22050","44100","48000","96000"])

        self.sub_combo_audio_ch = QComboBox()
        self.sub_combo_audio_ch.addItems(["Původní","Mono","Stereo","5.1","7.1"])

        def _sub_update_audio():
            mode = self.sub_combo_audio.currentText().split(" – ")[0]
            no_br = mode in ("copy","strip","flac","pcm")
            no_sr_ch = mode in ("copy","strip")
            self.sub_combo_audio_br.setEnabled(not no_br)
            self.sub_combo_audio_sr.setEnabled(not no_sr_ch)
            self.sub_combo_audio_ch.setEnabled(not no_sr_ch)
        self.sub_combo_audio.currentIndexChanged.connect(lambda _: _sub_update_audio())

        avrow("Kodek:",    self.sub_combo_audio,    0)
        avrow("Bitrate:",  self.sub_combo_audio_br, 1)
        avrow("Sample r.", self.sub_combo_audio_sr, 2)
        avrow("Kanály:",   self.sub_combo_audio_ch, 3)

        # Oddělovač + výběr audio stop
        sep_aud = QFrame(); sep_aud.setFrameShape(QFrame.Shape.HLine)
        sep_aud.setStyleSheet(f"background:{C['border']};max-height:1px;")
        gav.addWidget(sep_aud, 4, 0, 1, 2)

        tracks_lbl = QLabel("Audio stopy (u každého videa zvlášť):")
        tracks_lbl.setObjectName("muted")
        gav.addWidget(tracks_lbl, 5, 0, 1, 2)

        self.sub_chk_cz = QCheckBox("🇨🇿 Automaticky nechat jen českou stopu (když existuje)")
        self.sub_chk_cz.setChecked(True)
        self.sub_chk_cz.setToolTip("U každého videa se vybere česká audio stopa; pokud ji nemá, zachovají se všechny.\nVýběr lze u každého videa ručně změnit.")
        gav.addWidget(self.sub_chk_cz, 6, 0, 1, 2)

        self.sub_track_lbl = QLabel("Klikni na řádek v tabulce – zobrazí se stopy jeho videa.")
        self.sub_track_lbl.setObjectName("muted"); self.sub_track_lbl.setWordWrap(True)
        gav.addWidget(self.sub_track_lbl, 7, 0, 1, 2)

        self.sub_audio_track_list = QListWidget()
        self.sub_audio_track_list.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.sub_audio_track_list.setMaximumHeight(110)
        self.sub_audio_track_list.setToolTip("Zaškrtni stopy, které chceš u vybraného videa zachovat.")
        gav.addWidget(self.sub_audio_track_list, 8, 0, 1, 2)

        _tb = QHBoxLayout()
        _b1 = QPushButton("🇨🇿 Jen česky"); _b2 = QPushButton("Všechny stopy"); _b3 = QPushButton("🇨🇿 Česky u všech")
        _b1.clicked.connect(lambda: self._as_set_current("cz"))
        _b2.clicked.connect(lambda: self._as_set_current("all"))
        _b3.clicked.connect(self._as_cz_all)
        for _b in (_b1, _b2, _b3): _tb.addWidget(_b)
        gav.addLayout(_tb, 9, 0, 1, 2)

        self._as_list = self.sub_audio_track_list; self._as_chk = self.sub_chk_cz; self._as_lbl = self.sub_track_lbl
        self._as_init()

        right.addWidget(grp_aud)
        _sub_update_audio()

        # ── Profily ───────────────────────────────────────────────────────────
        grp_sprof = QGroupBox("Profil")
        sp_lay = QVBoxLayout(grp_sprof)
        sp_lay.setContentsMargins(8,8,8,8); sp_lay.setSpacing(4)

        self.sub_combo_profile = QComboBox()
        self._sub_custom_profiles = load_custom_profiles_sub()
        self._sub_refresh_profile_combo()
        self.sub_combo_profile.currentIndexChanged.connect(self._sub_apply_profile)
        sp_lay.addWidget(self.sub_combo_profile)

        sp_btns = QHBoxLayout(); sp_btns.setSpacing(4)
        btn_sp_save = QPushButton("💾 Uložit")
        btn_sp_save.clicked.connect(self._sub_save_profile)
        btn_sp_del  = QPushButton("🗑")
        btn_sp_del.setMaximumWidth(36)
        btn_sp_del.clicked.connect(self._sub_delete_profile)
        sp_btns.addWidget(btn_sp_save, 1); sp_btns.addWidget(btn_sp_del)
        sp_lay.addLayout(sp_btns)
        right.insertWidget(0, grp_sprof)
        right.addStretch()

        right_sw = QWidget()
        right_slay = QVBoxLayout(right_sw)
        right_slay.setContentsMargins(4,8,8,8)
        right_slay.setSpacing(8)
        for i in range(right.count()):
            item = right.takeAt(0)
            if item.widget():   right_slay.addWidget(item.widget())
            elif item.spacerItem(): right_slay.addStretch()

        right_sscroll = QScrollArea()
        right_sscroll.setWidget(right_sw)
        right_sscroll.setWidgetResizable(True)
        right_sscroll.setMinimumWidth(340)
        right_sscroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        right_sscroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        splitter.addWidget(left_sw)
        splitter.addWidget(right_sscroll)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([700, 420])
        cl.addWidget(splitter)
        lay.addWidget(content)

    # ── Subtitle profily ─────────────────────────────────────────────────────
    def _sub_refresh_profile_combo(self):
        self.sub_combo_profile.blockSignals(True)
        self.sub_combo_profile.clear()
        self.sub_combo_profile.addItem("— Vlastní nastavení —")
        if self._sub_custom_profiles:
            self.sub_combo_profile.insertSeparator(self.sub_combo_profile.count())
            for name in self._sub_custom_profiles:
                self.sub_combo_profile.addItem(f"⭐ {name}")
        self.sub_combo_profile.blockSignals(False)

    def _sub_save_profile(self):
        from PyQt6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(self, "Uložit profil titulků", "Název profilu:")
        if not ok or not name.strip(): return
        name = name.strip()
        prof = {
            "font": self.combo_font.currentText(), "fontsize": self.spin_size.value(),
            "color": self._font_color, "outline_color": self._outline_color,
            "outline": self.spin_outline.value(), "shadow": self.spin_shadow.value(),
            "bold": self.chk_bold.isChecked(), "italic": self.chk_italic.isChecked(),
            "alignment": self.combo_align.currentText(), "margin_v": self.spin_margin_v.value(),
            "gpu": self.sub_combo_gpu.currentData() or "cpu",
            "vaapi_dev": self.sub_vaapi_edit.text().strip(),
            "vcodec": self.combo_vcodec.currentText(),
            "container": self.combo_container.currentText(),
            "resolution": self.sub_combo_res.currentText(),
            "aspect": self.sub_combo_aspect.currentText(),
            "fps": self.sub_combo_fps.currentText(),
            "bitrate": self.sub_spin_br.value(),
            "crf": self.spin_crf.value(), "preset": self.combo_preset.currentText(),
            "audio_mode_full": self.sub_combo_audio.currentText(),
            "audio_br": self.sub_combo_audio_br.currentText(),
            "audio_sr": self.sub_combo_audio_sr.currentText(),
            "audio_ch": self.sub_combo_audio_ch.currentText(),
        }
        self._sub_custom_profiles[name] = prof
        if save_custom_profiles_sub(self._sub_custom_profiles):
            self._sub_refresh_profile_combo()
            idx = self.sub_combo_profile.findText(f"⭐ {name}")
            if idx >= 0: self.sub_combo_profile.setCurrentIndex(idx)
            QMessageBox.information(self, "Uloženo", f'Profil "{name}" uložen.')

    def _sub_delete_profile(self):
        text = self.sub_combo_profile.currentText()
        if not text.startswith("⭐ "):
            QMessageBox.information(self, "Nelze", "Vyberte vlastní profil (⭐)."); return
        name = text[2:].strip()
        if QMessageBox.question(self, "Smazat?", f'Smazat profil "{name}"?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            self._sub_custom_profiles.pop(name, None)
            save_custom_profiles_sub(self._sub_custom_profiles)
            self._sub_refresh_profile_combo()

    def _sub_apply_profile(self, index):
        text = self.sub_combo_profile.currentText()
        if text.startswith("⭐ "):
            prof = self._sub_custom_profiles.get(text[2:].strip())
        else:
            return
        if not prof: return
        if prof.get("font"):      self.combo_font.setCurrentText(prof["font"])
        if prof.get("fontsize"):  self.spin_size.setValue(prof["fontsize"])
        if prof.get("color"):
            self._font_color = prof["color"]
            self.btn_color.setText(f"⬤  {prof['color'].upper()}")
            self.btn_color.setStyleSheet(f"color:white;background:{prof['color']};border:1px solid #555;")
        if prof.get("outline_color"):
            self._outline_color = prof["outline_color"]
            self.btn_outline_color.setText(f"⬤  {prof['outline_color'].upper()}")
            self.btn_outline_color.setStyleSheet(f"color:white;background:{prof['outline_color']};border:1px solid #555;")
        if prof.get("outline") is not None: self.spin_outline.setValue(prof["outline"])
        if prof.get("shadow")  is not None: self.spin_shadow.setValue(prof["shadow"])
        if prof.get("bold")    is not None: self.chk_bold.setChecked(prof["bold"])
        if prof.get("italic")  is not None: self.chk_italic.setChecked(prof["italic"])
        if prof.get("alignment"):   self.combo_align.setCurrentText(prof["alignment"])
        if prof.get("margin_v") is not None: self.spin_margin_v.setValue(prof["margin_v"])
        if prof.get("vcodec"):      self.combo_vcodec.setCurrentText(prof["vcodec"])
        if prof.get("container"):   self.combo_container.setCurrentText(prof["container"])
        if prof.get("resolution"):  self.sub_combo_res.setCurrentText(prof["resolution"])
        if prof.get("aspect"):      self.sub_combo_aspect.setCurrentText(prof["aspect"])
        if prof.get("fps"):         self.sub_combo_fps.setCurrentText(prof["fps"])
        if prof.get("bitrate") is not None: self.sub_spin_br.setValue(prof["bitrate"])
        if prof.get("crf") is not None:     self.spin_crf.setValue(prof["crf"])
        if prof.get("preset"):      self.combo_preset.setCurrentText(prof["preset"])
        if prof.get("audio_mode_full"):
            idx = self.sub_combo_audio.findText(prof["audio_mode_full"])
            if idx >= 0: self.sub_combo_audio.setCurrentIndex(idx)
        if prof.get("audio_br"): self.sub_combo_audio_br.setCurrentText(prof["audio_br"])
        if prof.get("audio_sr"): self.sub_combo_audio_sr.setCurrentText(prof["audio_sr"])
        if prof.get("audio_ch"): self.sub_combo_audio_ch.setCurrentText(prof["audio_ch"])
        gpu = prof.get("gpu","")
        if gpu:
            for i in range(self.sub_combo_gpu.count()):
                if self.sub_combo_gpu.itemData(i) == gpu:
                    self.sub_combo_gpu.setCurrentIndex(i); break

    # ── Výběr barvy ──────────────────────────────────────────────────────────
    # ── Náhled titulků ───────────────────────────────────────────────────
    def _on_size_changed(self, v):
        if self.size_slider.value() != v:
            self.size_slider.blockSignals(True); self.size_slider.setValue(v); self.size_slider.blockSignals(False)
        pct = v / 10.8
        self.size_info.setText(f"{pct:.1f} % výšky obrazu  ·  720p: {round(v / 1080 * 720)} px  ·  "
                               f"1080p: {v} px  ·  4K: {round(v * 2)} px")
        self._refresh_preview()

    def _preview_style(self):
        return {"font": self.combo_font.currentText(), "fontsize": self.spin_size.value(),
                "color": self._font_color, "outline_color": self._outline_color,
                "outline": self.spin_outline.value(), "shadow": self.spin_shadow.value(),
                "bold": self.chk_bold.isChecked(), "italic": self.chk_italic.isChecked(),
                "alignment": self.combo_align.currentText(), "margin_v": self.spin_margin_v.value()}

    def _refresh_preview(self):
        if hasattr(self, "preview"):
            self.preview.set_style(self._preview_style())

    def _set_preview_res(self, r):
        self.preview.set_res(r)
        for name, b in self._res_btns.items():
            b.setObjectName("pill_active" if name == r else "pill")
            b.style().unpolish(b); b.style().polish(b)

    def _on_pair_selected(self, row):
        if 0 <= row < len(self.video_files):
            video, sub = self.video_files[row]
            self.preview.set_text(self._sample_text(sub))
            self._grab_preview_frame()

    @staticmethod
    def _sample_text(sub_path):
        """Ukázka: první delší řádek titulků ze souboru (jinak výchozí text)."""
        try:
            with open(sub_path, encoding="utf-8", errors="replace") as f:
                blocks = re.split(r"\r?\n\r?\n", f.read().strip())
            for b in blocks[2:] + blocks[:2]:
                ls = [l.strip() for l in b.splitlines() if l.strip() and "-->" not in l and not l.strip().isdigit()]
                ls = [re.sub(r"<[^>]+>|\{[^}]*\}", "", l) for l in ls]
                if ls and len(" ".join(ls)) > 8:
                    return "\n".join(ls[:2])
        except Exception:
            pass
        return ""

    def _grab_preview_frame(self):
        row = self.pair_table.currentRow()
        if row < 0 and self.video_files:
            row = 0
        if not (0 <= row < len(self.video_files)) or not FFMPEG:
            return
        if self._frame_worker is not None and self._frame_worker.isRunning():
            return
        self._frame_worker = FrameGrabWorker(self.video_files[row][0], FFMPEG)
        self._frame_worker.done.connect(self.preview.set_frame)
        self._frame_worker.start()

    def _pick_color(self, target):
        from PyQt6.QtWidgets import QColorDialog
        from PyQt6.QtGui import QColor
        init = QColor(self._font_color if target=="font" else self._outline_color)
        col = QColorDialog.getColor(init, self, "Vybrat barvu")
        if not col.isValid(): return
        hex_c = col.name()
        if target == "font":
            self._font_color = hex_c
            self.btn_color.setText(f"⬤  {hex_c.upper()}")
            lum = 0.299*col.red() + 0.587*col.green() + 0.114*col.blue()
            fg = "black" if lum > 128 else "white"
            self.btn_color.setStyleSheet(
                f"color:{fg};background:{hex_c};border:1px solid #555;")
        else:
            self._outline_color = hex_c
            self.btn_outline_color.setText(f"⬤  {hex_c.upper()}")
            lum = 0.299*col.red() + 0.587*col.green() + 0.114*col.blue()
            fg = "black" if lum > 128 else "white"
            self.btn_outline_color.setStyleSheet(
                f"color:{fg};background:{hex_c};border:1px solid #555;")
        self._refresh_preview()

    def _load_from_video_settings(self):
        """Načte veškerá video nastavení z VideoPage."""
        from PyQt6.QtWidgets import QApplication
        main = QApplication.activeWindow()
        if not main or not hasattr(main, "pages"):
            return
        vp = main.pages[0]  # VideoPage je vždy první
        try:
            # GPU
            gpu_key = vp.combo_gpu.currentData() or "cpu"
            for i in range(self.sub_combo_gpu.count()):
                if self.sub_combo_gpu.itemData(i) == gpu_key:
                    self.sub_combo_gpu.setCurrentIndex(i); break
            # Kodek
            vc = vp.combo_codec.currentText()
            self.combo_vcodec.setCurrentText(
                "h264" if vc in ("h264","divx") else
                "h265" if vc == "h265" else
                "xvid" if vc == "xvid" else "h264"
            )
            # Kontejner
            self.combo_container.setCurrentText(vp.combo_cont.currentText())
            # Rozlišení
            self.sub_combo_res.setCurrentText(vp.combo_res.currentText())
            # Poměr stran
            self.sub_combo_aspect.setCurrentText(vp.combo_aspect.currentText())
            # FPS
            self.sub_combo_fps.setCurrentText(vp.combo_fps.currentText())
            # Bitrate
            self.sub_spin_br.setValue(vp.spin_br.value())
            # CRF a preset
            self.spin_crf.setValue(vp.spin_crf.value())
            self.combo_preset.setCurrentText(vp.combo_preset.currentText())
            # VAAPI zařízení
            self.sub_vaapi_edit.setText(vp.vaapi_edit.text())
        except Exception as e:
            pass

    # ── Přidání páru video+titulky ────────────────────────────────────────────
    def _as_paths(self):
        return [v for v, _s in self.video_files]

    def _as_current(self):
        r = self.pair_table.currentRow()
        return self.video_files[r][0] if 0 <= r < len(self.video_files) else None

    def _get_audio_track_maps_sub(self):
        return ["-map", "0:a?"]

    def _add_pair(self):
        video, _ = _pick_open_file(self, "Vybrat video soubor", "",
            "Video (*.mp4 *.mkv *.avi *.mov *.wmv *.m4v *.ts *.flv);;Vše (*)")
        if not video: return
        sub, _ = _pick_open_file(self, "Vybrat titulky k tomuto videu", "",
            "Titulky (*.srt *.ass *.ssa *.vtt *.sub);;Vše (*)")
        if not sub: return
        self._append_pair(video, sub)

    def _add_from_dir(self):
        """
        Načte složku a rozdělí videa do 3 skupin:
        1) Mají externí titulky (SRT/ASS/SSA...) – páruje rovnou
        2) Mají embedded titulky (MKV) – nabídne výběr stopy
        3) Nemají titulky vůbec – nabídne stažení z OpenSubtitles
        """
        d = _pick_dir(self, "Složka s videi")
        if not d: return

        video_exts = {".mp4",".mkv",".avi",".mov",".wmv",".m4v",".ts",".flv"}
        sub_exts   = {".srt",".ass",".ssa",".vtt",".sub"}

        all_files  = list(Path(d).iterdir())
        videos     = {f.stem: str(f) for f in all_files if f.suffix.lower() in video_exts}
        subs       = {f.stem: str(f) for f in all_files if f.suffix.lower() in sub_exts}

        # Také zkontroluj varianty s jazykovým sufixem: film.cze.srt, film.cs.srt
        for f in all_files:
            if f.suffix.lower() in sub_exts:
                # film.cze → stem = film
                parts = f.stem.rsplit(".", 1)
                if len(parts) == 2 and len(parts[1]) <= 4:
                    subs.setdefault(parts[0], str(f))

        group_external = []   # (video_path, sub_path)
        group_embedded = []   # video_path  – MKV s embedded sub
        group_nosub    = []   # video_path  – žádné titulky

        for stem, vpath in sorted(videos.items()):
            if stem in subs:
                group_external.append((vpath, subs[stem]))
            else:
                # Zkontroluj embedded titulky přes ffprobe
                has_embedded = False
                if FFPROBE and Path(vpath).suffix.lower() in (".mkv",".mp4",".ts"):
                    try:
                        import json as _json
                        r = subprocess.run(
                            [FFPROBE,"-v","quiet","-print_format","json",
                             "-show_streams", vpath],
                            capture_output=True, text=True, timeout=10)
                        streams = _json.loads(r.stdout).get("streams",[])
                        has_embedded = any(s.get("codec_type")=="subtitle"
                                           for s in streams)
                    except Exception:
                        pass
                if has_embedded:
                    group_embedded.append(vpath)
                else:
                    group_nosub.append(vpath)

        added = 0

        # 1) Externí titulky – přidej rovnou
        for vpath, spath in group_external:
            self._append_pair(vpath, spath)
            added += 1

        # 2) Embedded titulky – pro každé video extrahuj první subtitle stopu
        for vpath in group_embedded:
            try:
                import json as _json, tempfile as _tf
                r = subprocess.run(
                    [FFPROBE,"-v","quiet","-print_format","json",
                     "-show_streams", vpath],
                    capture_output=True, text=True, timeout=10)
                streams = _json.loads(r.stdout).get("streams",[])
                sub_streams = [s for s in streams if s.get("codec_type")=="subtitle"]
                if not sub_streams: continue
                # Preferuj českou stopu
                pref = next((s for s in sub_streams
                             if s.get("tags",{}).get("language","") in ("cze","ces","cs")),
                            sub_streams[0])
                idx = pref.get("index", 0)
                codec = pref.get("codec_name","subrip")
                ext_map = {"subrip":"srt","ass":"ass","ssa":"ssa","mov_text":"srt"}
                ext = ext_map.get(codec, "srt")
                tmp = os.path.join(_tf.gettempdir(),
                    f"mf_emb_{os.getpid()}_{Path(vpath).stem}.{ext}")
                subprocess.run(
                    [FFMPEG,"-y","-i",vpath,"-map",f"0:{idx}",tmp],
                    capture_output=True, timeout=60)
                if os.path.exists(tmp) and os.path.getsize(tmp) > 0:
                    self._append_pair(vpath, tmp)
                    added += 1
            except Exception:
                group_nosub.append(vpath)  # přesun do skupiny bez titulků

        # 3) Videa bez titulků – nabídni stažení z OpenSubtitles
        if group_nosub:
            from PyQt6.QtWidgets import QDialog, QListWidget, QDialogButtonBox, QComboBox
            msg = QMessageBox(self)
            msg.setWindowTitle("Videa bez titulků")
            names = "\n".join(Path(v).name for v in group_nosub[:8])
            more  = "\n…" if len(group_nosub) > 8 else ""
            msg.setText(
                f"Nalezeno {len(group_nosub)} videí bez titulků:\n\n"
                + names + more
                + "\n\nChceš stáhnout titulky z OpenSubtitles?"
            )
            msg.addButton("⬇️ Stáhnout", QMessageBox.ButtonRole.AcceptRole)
            msg.addButton("Přeskočit",   QMessageBox.ButtonRole.RejectRole)
            if msg.exec() == 0:
                # Dialog s výběrem jazyka
                dlg = QDialog(self)
                dlg.setWindowTitle("Jazyk titulků")
                dlg_lay = QVBoxLayout(dlg)
                dlg_lay.addWidget(QLabel("Jazyk titulků:"))
                lang_combo = QComboBox()
                lang_combo.addItems(["Czech (cs)","Slovak (sk)","English (en)",
                                     "German (de)","French (fr)","Polish (pl)"])
                lang_combo.setCurrentText("Czech (cs)")
                dlg_lay.addWidget(lang_combo)
                btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                        QDialogButtonBox.StandardButton.Cancel)
                btns.accepted.connect(dlg.accept)
                btns.rejected.connect(dlg.reject)
                dlg_lay.addWidget(btns)
                if dlg.exec() == QDialog.DialogCode.Accepted:
                    lang = lang_combo.currentText().split("(")[1].rstrip(")")
                    # Spusť stahování na pozadí
                    self._download_for_videos(group_nosub, lang)

        if added == 0 and not group_nosub:
            QMessageBox.information(self, "Prázdná složka",
                "Ve složce nebyla nalezena žádná videa.")
        elif added > 0:
            self.log_box.append(
                f"Ze složky načteno: {len(group_external)} externích, "
                f"{len(group_embedded)} embedded, "
                f"{len(group_nosub)} bez titulků")

    def handle_drop(self, paths):
        """Přetažení do okna: video + titulky se spárují podle názvu (stejný stem,
        v přetažené sadě nebo vedle videa)."""
        sub_exts = {".srt", ".ass", ".ssa", ".vtt", ".sub"}
        vid_exts = {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".m4v", ".ts", ".flv"}
        subs = {}
        for p in paths:
            if Path(p).suffix.lower() in sub_exts:
                subs.setdefault(Path(p).stem.lower(), p)
        added = 0
        for p in paths:
            if Path(p).suffix.lower() not in vid_exts:
                continue
            sub = subs.get(Path(p).stem.lower())
            if not sub:
                for ext in sub_exts:
                    cand = Path(p).with_suffix(ext)
                    if cand.exists():
                        sub = str(cand); break
            if sub:
                self._append_pair(p, sub); added += 1
            else:
                self.log_box.append(f"Bez titulků přeskočeno: {Path(p).name}")
        if not added:
            self.log_box.append("Přetáhni video spolu s titulky (stejný název) nebo video s titulky vedle.")

    def _append_pair(self, video, sub):
        suffix = self.suffix_edit.text() or "_sub"
        out_dir = self._get_outdir() or str(Path(video).parent)
        cont = self.combo_container.currentText()
        out = str(Path(out_dir) / (Path(video).stem + suffix + "." + cont))
        r = self.pair_table.rowCount()
        self.pair_table.insertRow(r)
        self.pair_table.setItem(r, 0, QTableWidgetItem(Path(video).name))
        self.pair_table.setItem(r, 1, QTableWidgetItem(Path(sub).name))
        self.pair_table.setItem(r, 2, QTableWidgetItem(Path(out).name))
        self.pair_table.item(r, 0).setToolTip(video)
        self.pair_table.item(r, 1).setToolTip(sub)
        self.pair_table.item(r, 2).setToolTip(out)
        self.video_files.append((video, sub))
        self.count_lbl.setText(f"{len(self.video_files)} párů")
        self._as_probe([video])

    def _add_from_mkv(self):
        """Načte embedded titulkové stopy z MKV souboru a nabídne výběr."""
        video, _ = _pick_open_file(self, "Vyber MKV soubor", "",
            "MKV soubory (*.mkv);;Vše (*)")
        if not video: return

        if not FFPROBE:
            QMessageBox.warning(self,"ffprobe chybí","ffprobe nebyl nalezen."); return

        try:
            r = subprocess.run([FFPROBE,"-v","quiet","-print_format","json",
                "-show_streams", video], capture_output=True, text=True, timeout=15)
            data = json.loads(r.stdout)
        except Exception as e:
            QMessageBox.warning(self,"Chyba",f"ffprobe selhal:\n{e}"); return

        sub_streams = [s for s in data.get("streams",[])
                       if s.get("codec_type")=="subtitle"]
        if not sub_streams:
            QMessageBox.information(self,"Žádné titulky",
                "MKV soubor neobsahuje žádné embedded titulky."); return

        # Dialog pro výběr stopy
        from PyQt6.QtWidgets import QDialog, QListWidget, QDialogButtonBox
        dlg = QDialog(self)
        dlg.setWindowTitle("Vybrat titulkovou stopu")
        dlg.setMinimumWidth(420)
        dlg_lay = QVBoxLayout(dlg)
        dlg_lay.addWidget(QLabel("Vyber titulkovou stopu pro vypálení:"))

        lst = QListWidget()
        for s in sub_streams:
            idx   = s.get("index","?")
            codec = s.get("codec_name","?")
            tags  = s.get("tags",{})
            lang  = tags.get("language", tags.get("LANGUAGE","und"))
            title = tags.get("title", tags.get("TITLE",""))
            label = f"Stopa {idx}: {codec.upper()} [{lang}]"
            if title: label += f" – {title}"
            lst.addItem(label)
            lst.item(lst.count()-1).setData(Qt.ItemDataRole.UserRole, idx)
        lst.setCurrentRow(0)
        dlg_lay.addWidget(lst)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(dlg.accept)
        btns.rejected.connect(dlg.reject)
        dlg_lay.addWidget(btns)

        if dlg.exec() != QDialog.DialogCode.Accepted: return
        if not lst.currentItem(): return

        stream_idx = lst.currentItem().data(Qt.ItemDataRole.UserRole)

        # Extrahuj stopu do /tmp jako SRT/ASS
        import tempfile, os
        ext_map = {
            "subrip":"srt","ass":"ass","ssa":"ssa",
            "mov_text":"srt","dvd_subtitle":"srt","hdmv_pgs_subtitle":"srt"
        }
        codec = sub_streams[lst.currentRow()].get("codec_name","subrip")
        ext   = ext_map.get(codec, "srt")
        tmp_sub = os.path.join(tempfile.gettempdir(),
            f"mf_embedded_{os.getpid()}_{stream_idx}.{ext}")

        try:
            subprocess.run([FFMPEG, "-y", "-i", video,
                "-map", f"0:{stream_idx}", tmp_sub],
                check=True, timeout=60, capture_output=True)
        except Exception as e:
            QMessageBox.warning(self,"Extrakce selhala",
                f"Nepodařilo se extrahovat titulky:\n{e}"); return

        self._append_pair(video, tmp_sub)

    def _download_subtitles(self):
        """Stáhne titulky z OpenSubtitles.com pro vybraná videa."""
        if not self.video_files and not self.pair_table.rowCount():
            # Nabídni výběr videa
            video, _ = _pick_open_file(self, "Vybrat video pro stažení titulků","",
                "Video (*.mp4 *.mkv *.avi *.mov *.m4v);;Vše (*)")
            if not video: return
            videos = [video]
        else:
            videos = [v for v,s in self.video_files]

        # Dialog s nastavením jazyka
        from PyQt6.QtWidgets import QDialog, QComboBox, QDialogButtonBox
        dlg = QDialog(self)
        dlg.setWindowTitle("Stáhnout titulky – OpenSubtitles")
        dlg.setMinimumWidth(350)
        dlg_lay = QVBoxLayout(dlg)
        dlg_lay.addWidget(QLabel("Jazyk titulků:"))
        lang_combo = QComboBox()
        lang_combo.addItems(["Czech (cs)","Slovak (sk)","English (en)",
                             "German (de)","French (fr)","Polish (pl)",
                             "Hungarian (hu)","Romanian (ro)"])
        lang_combo.setCurrentText("Czech (cs)")
        dlg_lay.addWidget(lang_combo)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(dlg.accept)
        btns.rejected.connect(dlg.reject)
        dlg_lay.addWidget(btns)
        if dlg.exec() != QDialog.DialogCode.Accepted: return

        lang = lang_combo.currentText().split("(")[1].rstrip(")")

        self.log_box.append(f"Hledám titulky ({lang}) pro {len(videos)} souborů…")

        import threading

        def _fetch_subdl(stem, lang_code):
            """Hledá titulky na subdl.com – zdarma bez registrace."""
            import urllib.request, urllib.parse, json as _json, zipfile, io
            # Mapování jazykových kódů pro subdl
            lang_map = {"cs":"cs","sk":"sk","en":"en","de":"de",
                        "fr":"fr","pl":"pl","hu":"hu","ro":"ro"}
            sl = lang_map.get(lang_code, lang_code)
            query = urllib.parse.quote(stem)
            url   = f"https://api.subdl.com/api/v1/subtitles?api_key=free&film_name={query}&languages={sl}&subs_per_page=5"
            req   = urllib.request.Request(url, headers={"User-Agent":"MediaForge/1.0"})
            with urllib.request.urlopen(req, timeout=10) as r:
                data = _json.loads(r.read())
            subs = data.get("subtitles", [])
            if not subs: return None
            # Stáhni první výsledek (ZIP archiv)
            dl_url = "https://dl.subdl.com" + subs[0].get("url","")
            with urllib.request.urlopen(dl_url, timeout=20) as r:
                raw = r.read()
            # Rozbal ZIP a vrať SRT obsah
            z = zipfile.ZipFile(io.BytesIO(raw))
            for name in z.namelist():
                if name.lower().endswith(".srt"):
                    return z.read(name)
            return None

        def _fetch_opensubtitles_xmlrpc(stem, lang_code):
            """Fallback: OpenSubtitles.org XML-RPC API (starší, ale zdarma)."""
            import urllib.request, xmlrpc.client, gzip, base64
            server = xmlrpc.client.ServerProxy("https://api.opensubtitles.org/xml-rpc",
                                               verbose=False)
            # Přihlášení (anonymní)
            login = server.LogIn("","","en","MediaForge v1.0")
            if login.get("status","") != "200 OK": return None
            token = login["token"]
            # Hledání
            results = server.SearchSubtitles(token, [
                {"sublanguageid": lang_code, "query": stem}
            ])
            server.LogOut(token)
            data = results.get("data", [])
            if not data or data is False: return None
            # Stáhni nejlépe hodnocené
            best = sorted(data, key=lambda x: int(x.get("SubDownloadsCnt",0)),
                          reverse=True)[0]
            dl_url = best.get("SubDownloadLink","")
            if not dl_url: return None
            with urllib.request.urlopen(dl_url, timeout=20) as r:
                raw = r.read()
            try: return gzip.decompress(raw)
            except Exception: return raw

        def _search_and_download():
            import os
            from pathlib import Path as _Path

            for video in videos:
                stem  = _Path(video).stem
                fname = _Path(video).name
                self._ui(self.log_box.append, f"  🔍 {fname}")
                dest = str(_Path(video).parent / (stem + f"_{lang}.srt"))
                raw  = None

                # 1. Zkus subdl.com
                try:
                    raw = _fetch_subdl(stem, lang)
                    if raw: self._ui(self.log_box.append, f"    ✅ subdl.com")
                except Exception as e:
                    self._ui(self.log_box.append, f"    ⚠ subdl: {e}")

                # 2. Fallback: OpenSubtitles XML-RPC
                if not raw:
                    try:
                        # OpenSubtitles používá 3-písmenné kódy
                        lang3 = {"cs":"cze","sk":"slo","en":"eng","de":"ger",
                                 "fr":"fre","pl":"pol","hu":"hun","ro":"rum"}.get(lang, lang)
                        raw = _fetch_opensubtitles_xmlrpc(stem, lang3)
                        if raw: self._ui(self.log_box.append, f"    ✅ OpenSubtitles")
                    except Exception as e:
                        self._ui(self.log_box.append, f"    ⚠ OpenSubtitles: {e}")

                if raw:
                    with open(dest,"wb") as f: f.write(raw)
                    self._ui(self._append_pair, video, dest)
                else:
                    self._ui(self.log_box.append, f"    ❌ Nenalezeno na žádném zdroji")

        t = threading.Thread(target=_search_and_download, daemon=True)
        t.start()

    def _download_for_videos(self, videos, lang):
        """Stáhne titulky z subdl.com nebo OpenSubtitles pro seznam videí na pozadí."""
        import threading

        def _fetch_subdl(stem, lang_code):
            import urllib.request, urllib.parse, json as _json, zipfile, io
            lang_map = {"cs":"cs","sk":"sk","en":"en","de":"de",
                        "fr":"fr","pl":"pl","hu":"hu","ro":"ro"}
            sl    = lang_map.get(lang_code, lang_code)
            query = urllib.parse.quote(stem)
            url   = f"https://api.subdl.com/api/v1/subtitles?api_key=free&film_name={query}&languages={sl}&subs_per_page=5"
            req   = urllib.request.Request(url, headers={"User-Agent":"MediaForge/1.0"})
            with urllib.request.urlopen(req, timeout=10) as r:
                data = _json.loads(r.read())
            subs = data.get("subtitles", [])
            if not subs: return None
            dl_url = "https://dl.subdl.com" + subs[0].get("url","")
            with urllib.request.urlopen(dl_url, timeout=20) as r:
                raw = r.read()
            z = zipfile.ZipFile(io.BytesIO(raw))
            for name in z.namelist():
                if name.lower().endswith(".srt"):
                    return z.read(name)
            return None

        def _fetch_os_xmlrpc(stem, lang_code):
            import xmlrpc.client, gzip
            lang3 = {"cs":"cze","sk":"slo","en":"eng","de":"ger",
                     "fr":"fre","pl":"pol","hu":"hun","ro":"rum"}.get(lang_code, lang_code)
            server = xmlrpc.client.ServerProxy("https://api.opensubtitles.org/xml-rpc")
            login  = server.LogIn("","","en","MediaForge v1.0")
            if login.get("status","") != "200 OK": return None
            token = login["token"]
            res   = server.SearchSubtitles(token,[{"sublanguageid":lang3,"query":stem}])
            server.LogOut(token)
            data = res.get("data",[])
            if not data or data is False: return None
            best = sorted(data,key=lambda x:int(x.get("SubDownloadsCnt",0)),reverse=True)[0]
            dl_url = best.get("SubDownloadLink","")
            if not dl_url: return None
            import urllib.request
            with urllib.request.urlopen(dl_url, timeout=20) as r:
                raw = r.read()
            try: return gzip.decompress(raw)
            except Exception: return raw

        def _run():
            self._ui(self.log_box.append, f"Stahuji titulky ({lang}) pro {len(videos)} videí…")
            for vpath in videos:
                stem = Path(vpath).stem
                self._ui(self.log_box.append, f"  🔍 {Path(vpath).name}")
                dest = str(Path(vpath).parent / (stem + f"_{lang}.srt"))
                raw  = None
                try:
                    raw = _fetch_subdl(stem, lang)
                    if raw: self._ui(self.log_box.append, "    ✅ subdl.com")
                except Exception as e:
                    self._ui(self.log_box.append, f"    ⚠ subdl: {e}")
                if not raw:
                    try:
                        raw = _fetch_os_xmlrpc(stem, lang)
                        if raw: self._ui(self.log_box.append, "    ✅ OpenSubtitles")
                    except Exception as e:
                        self._ui(self.log_box.append, f"    ⚠ OpenSubtitles: {e}")
                if raw:
                    with open(dest,"wb") as f: f.write(raw)
                    self._ui(self._append_pair, vpath, dest)
                else:
                    self._ui(self.log_box.append, "    ❌ Nenalezeno")
        threading.Thread(target=_run, daemon=True).start()

    def _clear(self):
        self.video_files.clear()
        self._a_streams.clear(); self._a_sel.clear(); self._a_manual.clear(); self._as_list.clear()
        self.pair_table.setRowCount(0)
        self.count_lbl.setText("0 párů")

    def _collect_tasks(self):
        tasks = []
        suffix = self.suffix_edit.text() or "_sub"
        cont = self.combo_container.currentText()
        out_dir_base = self._get_outdir()
        for r, (video, sub) in enumerate(self.video_files):
            out_dir = out_dir_base or str(Path(video).parent)
            out = str(Path(out_dir) / (Path(video).stem + suffix + "." + cont))
            # Aktualizuj výstupní cestu v tabulce
            if self.pair_table.item(r, 2):
                self.pair_table.item(r, 2).setToolTip(out)
            tasks.append((video, sub, out))
        return tasks

    def _get_fps_sub(self):
        t = self.sub_combo_fps.currentText()
        import re as _re
        m = _re.search(r"[\d.]+", t)
        return float(m.group()) if m else 0

    def _get_style(self):
        gpu_key = self.sub_combo_gpu.currentData() or "cpu"
        aspect  = self.sub_combo_aspect.currentText()
        return {
            # Styl titulků
            "font":          self.combo_font.currentText(),
            "fontsize":      self.spin_size.value(),
            "color":         self._font_color,
            "outline_color": self._outline_color,
            "back_color":    "#000000",
            "outline":       self.spin_outline.value(),
            "shadow":        self.spin_shadow.value(),
            "bold":          self.chk_bold.isChecked(),
            "italic":        self.chk_italic.isChecked(),
            "alignment":     self.combo_align.currentText(),
            "margin_v":      self.spin_margin_v.value(),
            # Video výstup
            "gpu":           gpu_key,
            "vaapi_dev":     self.sub_vaapi_edit.text().strip() or VAAPI_DEV,
            "vcodec":        self.combo_vcodec.currentText(),
            "container":     self.combo_container.currentText(),
            "resolution":    self.sub_combo_res.currentText(),
            "aspect":        aspect if aspect != "Automaticky" else "",
            "fps":           self._get_fps_sub(),
            "bitrate":       self.sub_spin_br.value(),
            "crf":           self.spin_crf.value(),
            "preset":        self.combo_preset.currentText(),
            # Audio
            "audio_mode":    self.sub_combo_audio.currentText().split(" – ")[0],
            "audio_br":      self.sub_combo_audio_br.currentText(),
            "audio_sr":      self.sub_combo_audio_sr.currentText() if self.sub_combo_audio_sr.currentText() != "Původní" else "",
            "audio_ch":      self.sub_combo_audio_ch.currentText(),
            "hdr_sdr":       self.sub_chk_hdr_sdr.isChecked(),
            "audio_maps":    self._get_audio_track_maps_sub(),
            "audio_maps_by": self._as_maps_by_file(),
        }

    def _start(self):
        if not self.video_files:
            QMessageBox.warning(self, "Žádné páry", "Přidej alespoň jeden pár video+titulky."); return
        if not FFMPEG:
            QMessageBox.critical(self, "ffmpeg chybí", "ffmpeg nebyl nalezen v PATH."); return

        tasks = self._collect_tasks()
        self.log_box.clear(); self.prog.setValue(0)
        self.btn_start.setEnabled(False); self.btn_stop.setEnabled(True)

        self.worker = SubtitleBurnWorker(tasks, self._get_style(), FFMPEG)
        self.worker.progress.connect(lambda p,fps,eta: (
            self.prog.setValue(int(p)),
            self.prog_lbl.setText(f"{p:.1f}%  •  {fps:.1f} fps  •  ETA: {int(eta)}s")
        ))
        self.worker.log.connect(self.log_box.append)
        self.worker.file_done.connect(self._on_file_done)
        self.worker.all_done.connect(self._on_done)
        self.worker.start()

    def _stop(self):
        if self.worker: self.worker.stop()
        self.btn_stop.setEnabled(False)

    def _on_file_done(self, idx, ok, msg):
        item = self.pair_table.item(idx, 0)
        if item:
            item.setForeground(QColor(C["success"] if ok else C["error"]))

    def _on_done(self):
        self.btn_start.setEnabled(True); self.btn_stop.setEnabled(False)
        self.prog.setValue(100); self.prog_lbl.setText("Hotovo!")
        QMessageBox.information(self, "Hotovo", "Vypálení titulků dokončeno.")


class AudioPage(QWidget):
    def __init__(self):
        super().__init__()
        self.files=[]; self.worker=None
        self._setup()
        self._init_mode()

    def _setup(self):
        lay = QVBoxLayout(self); lay.setContentsMargins(0,0,0,0); lay.setSpacing(0)
        lay.addWidget(page_header("🎵 Audio Konverze", "Soubory i celé složky  •  MP3 / FLAC / WAV / OGG / AAC / M4A / OPUS  •  profily"))

        content=QWidget(); cl=QVBoxLayout(content)
        cl.setContentsMargins(24,6,24,22); cl.setSpacing(0)

        left=QVBoxLayout(); left.setSpacing(8)
        self.file_list=DropList(AUDIO_EXTS, 'audio')
        self.file_list.setMinimumHeight(220)
        self.file_list.files_dropped.connect(self._add_files)

        # Režim: jednotlivé soubory × celá složka (nahrazuje dřívější MP3 Batch)
        mrow=QHBoxLayout(); mrow.setSpacing(8)
        self.btn_mode_files=QPushButton("🎵  Soubory"); self.btn_mode_dir=QPushButton("📁  Celá složka")
        for i_,b_ in enumerate((self.btn_mode_files,self.btn_mode_dir)):
            b_.setCheckable(True); b_.clicked.connect(lambda _c,i=i_: self._set_mode(i)); mrow.addWidget(b_)
        mrow.addStretch(); left.addLayout(mrow)
        self.dir_box=QGroupBox("Zdrojová složka")
        db=QGridLayout(self.dir_box); db.setHorizontalSpacing(10); db.setVerticalSpacing(10)
        self.src_dir_edit=QLineEdit(); self.src_dir_edit.setPlaceholderText("Složka s hudbou (včetně podsložek)…")
        self.src_dir_edit.editingFinished.connect(lambda: self._scan_dir(self.src_dir_edit.text().strip()))
        bsrc=QPushButton("📂 Procházet…"); bsrc.clicked.connect(self._pick_src_dir)
        self.combo_only=QComboBox(); self.combo_only.addItems(["Všechny audio soubory","Jen MP3"])
        self.combo_only.currentIndexChanged.connect(lambda _i: self._scan_dir(self.src_dir_edit.text().strip()))
        self.chk_ow=QCheckBox("Přepsat existující"); self.chk_ow.setChecked(True)
        self.chk_cp=QCheckBox("Kopírovat ostatní soubory (obálky, playlisty…)"); self.chk_cp.setChecked(True)
        db.addWidget(self.src_dir_edit,0,0); db.addWidget(bsrc,0,1)
        db.addWidget(self.combo_only,1,0,1,2); db.addWidget(self.chk_ow,2,0,1,2); db.addWidget(self.chk_cp,3,0,1,2)
        db.setColumnStretch(0,1)
        left.addWidget(self.dir_box)
        self.dir_hint=QLabel("Cílová složka se volí níže. Struktura podsložek se zachová."); self.dir_hint.setObjectName("muted")
        left.addWidget(self.dir_hint)
        fb=QHBoxLayout()
        ba=QPushButton("➕ Přidat soubory"); ba.clicked.connect(self._browse_files)
        bd=QPushButton("📂 Složka"); bd.clicked.connect(self._browse_dir)
        bc=QPushButton("🗑 Vymazat"); bc.clicked.connect(self._clear)
        self.count_lbl=QLabel("0 souborů"); self.count_lbl.setObjectName("muted")
        self._file_btns=[ba,bd]
        for w in [ba,bd,bc]: fb.addWidget(w)
        fb.addStretch(); fb.addWidget(self.count_lbl)
        left.addLayout(fb); left.addWidget(self.file_list)

        self.outdir_w, self._get_outdir, self._set_outdir = make_outdir_row(self, "audio")
        left.addWidget(self.outdir_w)

        self.prog=QProgressBar(); self.prog.setValue(0)
        self.prog_lbl=QLabel("Připraveno"); self.prog_lbl.setObjectName("muted")
        left.addWidget(self.prog); left.addWidget(self.prog_lbl)

        brow=QHBoxLayout()
        self.btn_start=QPushButton("▶  Konvertovat"); self.btn_start.setObjectName("primary")
        self.btn_start.clicked.connect(self._start)
        self.btn_cancel=QPushButton("⏹ Zrušit"); self.btn_cancel.setObjectName("danger")
        self.btn_cancel.setEnabled(False); self.btn_cancel.clicked.connect(self._cancel)
        brow.addWidget(self.btn_start,3); brow.addWidget(self.btn_cancel,1)
        left.addLayout(brow)

        # Right – settings
        right=QVBoxLayout(); right.setSpacing(8); right.setAlignment(Qt.AlignmentFlag.AlignTop)

        # ── Profily ──────────────────────────────────────────────────────
        grp_prof = QGroupBox("Profil")
        apl = QVBoxLayout(grp_prof); apl.setContentsMargins(8,8,8,8); apl.setSpacing(6)
        self.combo_profile = QComboBox()
        self.combo_profile.setToolTip("Výběr profilu automaticky nastaví formát, bitrate, vzorkování a kanály")
        self._custom_profiles = load_audio_profiles()
        self._applying_profile = False
        apl.addWidget(self.combo_profile)
        prof_btns = QHBoxLayout(); prof_btns.setSpacing(4)
        btn_save_prof = QPushButton("💾 Uložit jako…")
        btn_save_prof.setToolTip("Uloží aktuální nastavení jako nový vlastní profil")
        btn_save_prof.clicked.connect(self._save_profile)
        btn_del_prof = QPushButton("🗑 Smazat")
        btn_del_prof.setToolTip("Smaže vybraný vlastní profil (vestavěné nelze smazat)")
        btn_del_prof.clicked.connect(self._delete_profile)
        prof_btns.addWidget(btn_save_prof, 3); prof_btns.addWidget(btn_del_prof, 1)
        apl.addLayout(prof_btns)
        right.addWidget(grp_prof)

        # ── Nastavení konverze ───────────────────────────────────────────
        grp=QGroupBox("Nastavení konverze")
        gl=QGridLayout(grp); gl.setSpacing(8)
        gl.setColumnStretch(1,1); gl.setColumnMinimumWidth(0,110)

        self.combo_fmt=QComboBox(); self.combo_fmt.addItems(AUDIO_FMTS)
        self.combo_br =QComboBox(); self.combo_br.addItems(AUDIO_BR); self.combo_br.setCurrentText("192k")
        self.combo_sr =QComboBox(); self.combo_sr.addItems(AUDIO_SR); self.combo_sr.setCurrentText("44100")
        self.combo_ch =QComboBox(); self.combo_ch.addItems(["Stereo","Mono"])

        # VBR
        self.chk_vbr = QCheckBox("VBR (proměnný bitrate)")
        self.chk_vbr.setToolTip("VBR = lepší kvalita na stejné velikosti\nCBR = pevný bitrate, vhodný pro streaming")
        self.spin_vbr_q = QSpinBox()
        self.spin_vbr_q.setRange(0, 9); self.spin_vbr_q.setValue(4)
        self.spin_vbr_q.setToolTip("VBR kvalita: 0 = nejlepší, 9 = nejhorší\n(platí pro MP3 a OGG)")
        self.spin_vbr_q.setEnabled(False)
        self.chk_vbr.toggled.connect(self.spin_vbr_q.setEnabled)
        self.chk_vbr.toggled.connect(lambda v: self.combo_br.setEnabled(not v))

        gl.addWidget(QLabel("Formát:"),0,0);          gl.addWidget(self.combo_fmt,0,1)
        gl.addWidget(QLabel("Bitrate (CBR):"),1,0);   gl.addWidget(self.combo_br,1,1)
        gl.addWidget(QLabel("Sample rate:"),2,0);     gl.addWidget(self.combo_sr,2,1)
        gl.addWidget(QLabel("Kanály:"),3,0);          gl.addWidget(self.combo_ch,3,1)
        gl.addWidget(self.chk_vbr,4,0,1,2)
        gl.addWidget(QLabel("VBR kvalita (0–9):"),5,0); gl.addWidget(self.spin_vbr_q,5,1)
        right.addWidget(grp)

        self._refresh_profile_combo()
        self.combo_profile.currentIndexChanged.connect(self._apply_profile)
        for w in (self.combo_fmt, self.combo_br, self.combo_sr, self.combo_ch):
            w.currentIndexChanged.connect(self._reset_profile)
        self.chk_vbr.toggled.connect(self._reset_profile)
        self.spin_vbr_q.valueChanged.connect(self._reset_profile)

        # ── ID3 tagy z databáze ──────────────────────────────────────────
        grp_id3=QGroupBox("ID3 tagy z databáze")
        id3l=QVBoxLayout(grp_id3); id3l.setSpacing(6)

        id3_info = QLabel("Doplní Artist / Album / Title / Year\nz MusicBrainz podle názvu souboru")
        id3_info.setObjectName("muted")
        id3_info.setWordWrap(True)
        id3l.addWidget(id3_info)

        self.chk_id3_fetch = QCheckBox("Vyhledat ID3 tagy po konverzi")
        self.chk_id3_fetch.setChecked(False)
        id3l.addWidget(self.chk_id3_fetch)

        id3_src_row = QHBoxLayout()
        id3_src_row.addWidget(QLabel("Zdroj:"))
        self.combo_id3_src = QComboBox()
        self.combo_id3_src.addItems(["MusicBrainz", "Last.fm"])
        self.combo_id3_src.setToolTip("MusicBrainz = otevřená databáze, doporučeno\nLast.fm = vyžaduje API klíč")
        id3_src_row.addWidget(self.combo_id3_src, 1)
        id3l.addLayout(id3_src_row)

        self.lastfm_key_edit = QLineEdit()
        self.lastfm_key_edit.setPlaceholderText("Last.fm API klíč (pouze pro Last.fm)")
        self.lastfm_key_edit.setVisible(False)
        self.combo_id3_src.currentTextChanged.connect(
            lambda t: self.lastfm_key_edit.setVisible(t=="Last.fm")
        )
        id3l.addWidget(self.lastfm_key_edit)

        btn_id3_now = QPushButton("🔍 Vyhledat tagy nyní")
        btn_id3_now.setToolTip("Vyhledá a zapíše ID3 tagy pro soubory v seznamu")
        btn_id3_now.clicked.connect(self._fetch_id3_tags)
        id3l.addWidget(btn_id3_now)

        self.id3_log = QTextEdit()
        self.id3_log.setReadOnly(True)
        self.id3_log.setMaximumHeight(80)
        self.id3_log.setPlaceholderText("Výsledky vyhledávání tagů…")
        id3l.addWidget(self.id3_log)

        right.addWidget(grp_id3)
        right.addStretch()

        lw_a=QWidget(); lw_a.setLayout(left)
        rw_a=QWidget(); rw_a.setLayout(right)
        rw_a_scroll=QScrollArea()
        rw_a_scroll.setWidget(rw_a); rw_a_scroll.setWidgetResizable(True)
        rw_a_scroll.setMinimumWidth(280)
        rw_a_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        rw_a_scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        spl_a=QSplitter(Qt.Orientation.Horizontal)
        spl_a.setHandleWidth(14)
        spl_a.addWidget(lw_a); spl_a.addWidget(rw_a_scroll)
        spl_a.setStretchFactor(0,3); spl_a.setStretchFactor(1,2)
        spl_a.setSizes([700,380])
        cl.addWidget(spl_a)
        lay.addWidget(content)

    # ── Profily ──────────────────────────────────────────────────────────
    def _refresh_profile_combo(self):
        cb = self.combo_profile
        cb.blockSignals(True)
        cur = cb.currentText()
        cb.clear()
        for name in AUDIO_PROFILES:
            cb.addItem(name)
        if self._custom_profiles:
            cb.insertSeparator(cb.count())
            for name in self._custom_profiles:
                cb.addItem(f"⭐ {name}")
        cb.setCurrentIndex(max(0, cb.findText(cur)))
        cb.blockSignals(False)

    def _current_profile_data(self):
        return {"fmt": self.combo_fmt.currentText(), "br": self.combo_br.currentText(),
                "sr": self.combo_sr.currentText(), "ch": self.combo_ch.currentText(),
                "vbr": self.chk_vbr.isChecked(), "vbr_q": self.spin_vbr_q.value(),
                "out_dir": self._get_outdir()}

    def _apply_profile(self, _index=None):
        text = self.combo_profile.currentText()
        prof = AUDIO_PROFILES.get(text)
        if prof is None and text.startswith("⭐ "):
            prof = self._custom_profiles.get(text[2:].strip())
        if not prof:
            return
        self._applying_profile = True
        try:
            for combo, key in ((self.combo_fmt, "fmt"), (self.combo_br, "br"),
                               (self.combo_sr, "sr"), (self.combo_ch, "ch")):
                if key in prof:
                    combo.setCurrentText(str(prof[key]))
            self.chk_vbr.setChecked(bool(prof.get("vbr", False)))
            self.spin_vbr_q.setValue(int(prof.get("vbr_q", 4)))
            if prof.get("out_dir"):
                self._set_outdir(prof["out_dir"])
        finally:
            self._applying_profile = False

    def _reset_profile(self, *_):
        """Ruční změna parametru → profil se přepne na „Vlastní nastavení“."""
        if self._applying_profile:
            return
        self.combo_profile.blockSignals(True)
        self.combo_profile.setCurrentIndex(0)
        self.combo_profile.blockSignals(False)

    def _save_profile(self):
        from PyQt6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(self, "Uložit profil", "Název profilu:")
        name = name.strip()
        if not ok or not name:
            return
        self._custom_profiles[name] = self._current_profile_data()
        if save_audio_profiles(self._custom_profiles):
            self._refresh_profile_combo()
            idx = self.combo_profile.findText(f"⭐ {name}")
            if idx >= 0:
                self.combo_profile.blockSignals(True)
                self.combo_profile.setCurrentIndex(idx)
                self.combo_profile.blockSignals(False)
            QMessageBox.information(self, "Uloženo", f'Profil "{name}" byl uložen.')
        else:
            QMessageBox.warning(self, "Chyba", "Profil se nepodařilo uložit.")

    def _delete_profile(self):
        text = self.combo_profile.currentText()
        if not text.startswith("⭐ "):
            QMessageBox.information(self, "Nelze smazat",
                "Vestavěné profily nelze smazat.\nVyberte vlastní profil (označen ⭐).")
            return
        name = text[2:].strip()
        r = QMessageBox.question(self, "Smazat profil", f'Opravdu smazat profil "{name}"?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if r == QMessageBox.StandardButton.Yes:
            self._custom_profiles.pop(name, None)
            save_audio_profiles(self._custom_profiles)
            self._refresh_profile_combo()
            self.combo_profile.setCurrentIndex(0)

    def _add_files(self, paths):
        existing={self.file_list.item(i).toolTip() for i in range(self.file_list.count())}
        for p in paths:
            if p not in existing:
                self.files.append(p)
                item=QListWidgetItem(Path(p).name); item.setToolTip(p)
                self.file_list.addItem(item)
        self.count_lbl.setText(f"{len(self.files)} souborů")
        self.file_list.request_info(paths)

    def _init_mode(self):
        self._dir_mode = False
        self._set_mode(0)

    def _browse_files(self):
        p,_=_pick_open_files(self,"Audio soubory","",
            "Audio (*.mp3 *.wav *.flac *.ogg *.aac *.m4a *.opus *.wma);;Vše (*)")
        if p: self._add_files(p)

    def _browse_dir(self):
        d=_pick_dir(self,"Složka s audio soubory")
        if d:
            self._add_files([str(f) for f in Path(d).rglob("*") if f.suffix.lower() in AUDIO_EXTS])

    def _clear(self):
        self.files.clear(); self.file_list.clear(); self.count_lbl.setText("0 souborů")

    # ── režim „celá složka“ ──────────────────────────────────────────────────
    def _set_mode(self, i):
        self._dir_mode = bool(i)
        self.btn_mode_files.setChecked(i == 0); self.btn_mode_dir.setChecked(i == 1)
        self.dir_box.setVisible(i == 1); self.dir_hint.setVisible(i == 1)
        for b in self._file_btns: b.setVisible(i == 0)
        self.file_list.placeholder = ("Zvol zdrojovou složku – najdu v ní všechnu hudbu" if i
                                      else "Přetáhni audio soubory sem nebo klikni na Přidat…")
        self._clear()
        if i == 1: self._scan_dir(self.src_dir_edit.text().strip())

    def _pick_src_dir(self):
        d=_pick_dir(self,"Zdrojová složka s hudbou")
        if d: self.src_dir_edit.setText(d); self._scan_dir(d)

    def _scan_dir(self, d):
        self._clear()
        if not d or not Path(d).is_dir(): return
        exts = {".mp3"} if self.combo_only.currentIndex() == 1 else AUDIO_EXTS
        found = sorted(str(f) for f in Path(d).rglob("*") if f.is_file() and f.suffix.lower() in exts)
        self._add_files(found)

    def _start(self):
        dir_mode = getattr(self, "_dir_mode", False)
        if not self.files:
            QMessageBox.warning(self,"Žádné soubory","Nejprve přidej audio soubory."); return
        if not FFMPEG:
            QMessageBox.critical(self,"ffmpeg chybí","ffmpeg nebyl nalezen v PATH."); return
        rel_root = None
        if dir_mode:
            rel_root = self.src_dir_edit.text().strip()
            if not self._get_outdir():
                QMessageBox.warning(self,"Cílová složka","V režimu celé složky zvol níže cílovou složku (aby se nepřepsal originál)."); return
        self.prog.setValue(0); self.btn_start.setEnabled(False); self.btn_cancel.setEnabled(True)
        ch=2 if self.combo_ch.currentText()=="Stereo" else 1
        self.worker=AudioWorker(
            self.files, self._get_outdir(), self.combo_fmt.currentText(),
            self.combo_br.currentText(), self.combo_sr.currentText(), ch, FFMPEG,
            vbr=self.chk_vbr.isChecked(), vbr_q=self.spin_vbr_q.value(),
            rel_root=rel_root, overwrite=self.chk_ow.isChecked(), copy_other=self.chk_cp.isChecked()
        )
        self.worker.progress.connect(lambda d,t: (self.prog.setMaximum(t), self.prog.setValue(d),
            self.prog_lbl.setText(f"{d}/{t}")))
        self.worker.file_done.connect(self._on_file_done)
        self.worker.all_done.connect(self._on_done)
        self.worker.start()

    def _cancel(self):
        if self.worker: self.worker.cancel()
        self.btn_cancel.setEnabled(False)

    def _on_file_done(self, name, ok):
        for i in range(self.file_list.count()):
            item=self.file_list.item(i)
            if item and Path(item.toolTip()).name==name:
                item.setText(f"{'✅' if ok else '❌'} {name}")
                item.setForeground(QColor(C['success'] if ok else C['error']))
                break

    def _on_done(self, ok, failed):
        self.btn_start.setEnabled(True); self.btn_cancel.setEnabled(False)
        self.prog.setValue(self.prog.maximum())
        msg=f"Hotovo: {ok} OK, {failed} selhalo"
        self.prog_lbl.setText(msg)
        errs = getattr(self.worker, "errors", [])
        if errs:
            msg += "\n\nDůvod selhání:\n" + "\n".join(errs[:5]) + (f"\n… a dalších {len(errs)-5}" if len(errs) > 5 else "")
        QMessageBox.information(self,"Výsledek",msg)
        # Po konverzi automaticky vyhledej ID3 tagy
        if self.chk_id3_fetch.isChecked() and ok > 0:
            self._fetch_id3_tags(files=list(getattr(self.worker, "outputs", [])))

    def _fetch_id3_tags(self, checked=False, files=None):
        """Vyhledá ID3 tagy přes MusicBrainz nebo Last.fm. Po konverzi taguje výstupní
        soubory, tlačítkem „nyní“ soubory v seznamu."""
        targets = files if files else self.files
        if not targets:
            QMessageBox.warning(self, "Prázdný seznam", "Nejprve přidej audio soubory."); return
        if not MUTAGEN_OK:
            QMessageBox.warning(self, "Chybí mutagen",
                "Nainstaluj mutagen:\n  pip install mutagen --break-system-packages"); return

        src = self.combo_id3_src.currentText()
        lastfm_key = self.lastfm_key_edit.text().strip()
        if src == "Last.fm" and not lastfm_key:
            QMessageBox.warning(self, "Chybí API klíč", "Zadej Last.fm API klíč."); return

        self.id3_log.clear()
        self.id3_log.append(f"Vyhledávám tagy přes {src}…")

        self._id3_worker = ID3LookupWorker(targets, src, lastfm_key)
        self._id3_worker.result.connect(self._on_id3_result)
        self._id3_worker.finished.connect(lambda ok,f:
            self.id3_log.append(f"Hotovo: {ok} tagováno, {f} nenalezeno")
        )
        self._id3_worker.start()

    def _on_id3_result(self, filename, status, info):
        icon = "✅" if status == "ok" else "❌"
        self.id3_log.append(f"{icon} {filename}: {info}")


# ══════════════════════════════════════════════════════════════════════════════
#  MODUL 3 – MP3 BATCH 128kbps
# ══════════════════════════════════════════════════════════════════════════════

# ══════════════════════════════════════════════════════════════════════════════
#  MODUL 4 – MKV TITULKY
# ══════════════════════════════════════════════════════════════════════════════

def get_subtitle_tracks(mkv_path):
    if not FFPROBE: return []
    try:
        r=subprocess.run([FFPROBE,"-v","quiet","-print_format","json","-show_streams",str(mkv_path)],
                         capture_output=True,text=True,check=True)
        data=json.loads(r.stdout)
    except: return []
    tracks=[]; sub_idx=0
    for s in data.get("streams",[]):
        if s.get("codec_type")!="subtitle": continue
        codec=s.get("codec_name","unknown")
        tags=s.get("tags",{})
        lang=tags.get("language",tags.get("LANGUAGE","und"))
        title=tags.get("title",tags.get("TITLE",""))
        image_based=codec in ("dvb_subtitle","hdmv_pgs_subtitle","dvdsub")
        disp=s.get("disposition",{}) or {}
        tracks.append({"sub_index":sub_idx,"codec":codec,"language":lang,
                        "title":title,"image_based":image_based,
                        "default":bool(disp.get("default")),"forced":bool(disp.get("forced")),
                        "sdh":bool(disp.get("hearing_impaired"))})
        sub_idx+=1
    return tracks

def extract_track(mkv_path, track, output_dir, log_fn=None):
    def log(m):
        if log_fn: log_fn(m)
    if track["image_based"]: log(f"⚠ Grafická stopa {track['sub_index']} – přeskakuji."); return False
    lang=f".{track['language']}" if track['language'] not in ("und","") else ""
    out_dir=Path(output_dir) if output_dir else Path(mkv_path).parent
    out=out_dir/(Path(mkv_path).stem+lang+f".{track['sub_index']}.srt")
    cmd=[FFMPEG,"-y","-i",str(mkv_path),"-map",f"0:s:{track['sub_index']}","-c:s","srt",str(out)]
    log(f"→ {out.name}")
    r=subprocess.run(cmd,capture_output=True,text=True)
    if r.returncode!=0:
        if "ass" in track["codec"] or "ssa" in track["codec"]:
            out2=out.with_suffix(".ass")
            cmd2=[FFMPEG,"-y","-i",str(mkv_path),"-map",f"0:s:{track['sub_index']}","-c:s","copy",str(out2)]
            r2=subprocess.run(cmd2,capture_output=True,text=True)
            if r2.returncode==0: track["_out"]=str(out2); log(f"✔ ASS: {out2.name}"); return True
        log(f"✘ Chyba"); return False
    if not out.exists() or out.stat().st_size==0:
        try: out.unlink(missing_ok=True)
        except: pass
        log("⚠ Prázdný soubor"); return False
    track["_out"]=str(out)
    log(f"✔ {out.name} ({out.stat().st_size//1024} kB)"); return True

class MkvWorker(QThread):
    log_sig  = pyqtSignal(str)
    done_sig = pyqtSignal(int, int)
    def __init__(self, tasks, output_dir):
        super().__init__(); self.tasks=tasks; self.output_dir=output_dir
    def run(self):
        ok=0
        for mkv,track in self.tasks:
            self.log_sig.emit(f"\n📁 {Path(mkv).name}")
            if extract_track(mkv,track,self.output_dir,self.log_sig.emit): ok+=1
        self.done_sig.emit(ok,len(self.tasks))

class MkvPage(ThreadSafeUI):
    translate_requested = pyqtSignal(list)

    def __init__(self):
        super().__init__()
        self.mkv_files=[]; self.worker=None; self._setup()

    def _setup(self):
        lay=QVBoxLayout(self); lay.setContentsMargins(0,0,0,0); lay.setSpacing(0)
        lay.addWidget(page_header("📝 MKV Titulky","Extrakce titulků z MKV souborů  →  SRT / ASS"))

        content=QWidget(); cl=QVBoxLayout(content)
        cl.setContentsMargins(16,12,16,12); cl.setSpacing(10)

        top=QSplitter(Qt.Orientation.Horizontal)

        # Soubory
        left_w=QWidget(); lv=QVBoxLayout(left_w); lv.setContentsMargins(0,0,0,0)
        lv.setSpacing(6)
        lv.addWidget(QLabel("MKV soubory:"))
        self.mkv_list=DropList({".mkv"}, "mkv")
        self.mkv_list.files_dropped.connect(self._add_mkvs)
        fb=QHBoxLayout()
        ba=QPushButton("➕ Přidat MKV"); ba.clicked.connect(self._browse)
        bdir=QPushButton("📂 Ze složky"); bdir.clicked.connect(self._browse_dir)
        bdir.setToolTip("Hromadná extrakce – projde celou složku a extrahuje titulky ze všech MKV")
        bc=QPushButton("🗑 Vymazat"); bc.clicked.connect(lambda:(self.mkv_files.clear(),self.mkv_list.clear(),self.track_table.setRowCount(0)))
        fb.addWidget(ba); fb.addWidget(bdir); fb.addWidget(bc); fb.addStretch()
        lv.addLayout(fb); lv.addWidget(self.mkv_list)
        self.mkv_list.currentRowChanged.connect(self._on_mkv_select)

        # Nastavení jazyka pro hromadnou extrakci
        lang_row = QHBoxLayout(); lang_row.setSpacing(6)
        lang_row.addWidget(QLabel("Preferovaný jazyk:"))
        self.combo_lang = QComboBox()
        self.combo_lang.addItems([
            "Vše (všechny stopy)",
            "cze / ces (Čeština)",
            "slo / slk (Slovenština)",
            "eng (Angličtina)",
            "ger / deu (Němčina)",
            "fre / fra (Francouzština)",
            "pol (Polština)",
            "hun (Maďarština)",
        ])
        self.combo_lang.setToolTip(
            "Při hromadné extrakci ze složky:\n"
            "Vše = extrahuje všechny textové stopy\n"
            "Konkrétní jazyk = extrahuje jen stopy daného jazyka,\n"
            "pokud jazyk chybí, extrahuje první dostupnou stopu"
        )
        lang_row.addWidget(self.combo_lang, 1)
        lv.addLayout(lang_row)
        top.addWidget(left_w)

        # Stopy
        right_w=QWidget(); rv=QVBoxLayout(right_w); rv.setContentsMargins(0,0,0,0); rv.setSpacing(6)
        rv.addWidget(QLabel("Titulkové stopy:"))
        self.track_table=QTableWidget(0,5)
        self.track_table.setHorizontalHeaderLabels(["#","Jazyk","Kodek","Titulek","Příznaky"])
        self.track_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.track_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.track_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.track_table.verticalHeader().setVisible(False)
        self.track_table.itemSelectionChanged.connect(self._on_track_select)
        rv.addWidget(self.track_table, 2)
        rv.addWidget(QLabel("Náhled vybrané stopy (prvních pár minut):"))
        self.preview_box=QTextEdit(); self.preview_box.setReadOnly(True); self.preview_box.setMinimumHeight(120)
        self.preview_box.setPlaceholderText("Vyber stopu v tabulce – ukážu, co v ní je.")
        rv.addWidget(self.preview_box, 1)
        trow=QHBoxLayout(); trow.setSpacing(8)
        self.btn_tr=QPushButton("🌍  Extrahovat a přeložit"); self.btn_tr.setToolTip("Vytáhne vybranou stopu do SRT a rovnou ji pošle na stránku Překlad")
        self.btn_tr.clicked.connect(self._extract_and_translate)
        self.btn_mux=QPushButton("➕  Přibalit titulky"); self.btn_mux.setToolTip("Vloží externí .srt/.ass do kopie MKV (originál zůstane)")
        self.btn_mux.clicked.connect(self._mux_subs)
        self.btn_strip=QPushButton("🗑  Odebrat stopy"); self.btn_strip.setToolTip("Vytvoří kopii MKV bez vybraných titulkových stop (bez překódování)")
        self.btn_strip.clicked.connect(self._strip_tracks)
        for b_ in (self.btn_tr,self.btn_mux,self.btn_strip): trow.addWidget(b_)
        rv.addLayout(trow)
        top.addWidget(right_w)
        top.setSizes([420,520])
        cl.addWidget(top)

        # Výstupní složka
        ow,self._get_outdir,self._set_outdir=make_outdir_row(self, "mkv")
        cl.addWidget(ow)

        # Log
        self.log_box=QTextEdit(); self.log_box.setReadOnly(True); self.log_box.setMaximumHeight(120)
        cl.addWidget(self.log_box)

        br=QHBoxLayout()
        self.btn_start=QPushButton("▶  Extrahovat vybrané stopy"); self.btn_start.setObjectName("primary")
        self.btn_start.clicked.connect(self._start)
        self.btn_all=QPushButton("⬇️ Extrahovat vše")
        self.btn_all.clicked.connect(self._start_all)
        br.addWidget(self.btn_start,3); br.addWidget(self.btn_all,1)
        cl.addLayout(br)
        lay.addWidget(content)

    def _add_mkvs(self, paths):
        existing={self.mkv_list.item(i).toolTip() for i in range(self.mkv_list.count())}
        for p in paths:
            if p not in existing:
                self.mkv_files.append(p)
                item=QListWidgetItem(Path(p).name); item.setToolTip(p)
                self.mkv_list.addItem(item)
        self.mkv_list.request_info(paths)

    def _browse(self):
        p,_=_pick_open_files(self,"MKV soubory","","MKV (*.mkv *.MKV);;Vše (*)")
        if p: self._add_mkvs(p)

    def _browse_dir(self):
        """Hromadná extrakce titulků ze složky – přidá všechna MKV a rovnou extrahuje."""
        d = _pick_dir(self, "Vybrat složku s MKV soubory")
        if not d: return

        mkvs = sorted(str(f) for f in Path(d).rglob("*.mkv"))
        if not mkvs:
            QMessageBox.information(self, "Žádné soubory",
                "Ve složce nebyla nalezena žádná MKV souboru."); return

        # Přidej do seznamu
        self._add_mkvs(mkvs)

        # Zjisti preferovaný jazyk
        lang_text = self.combo_lang.currentText()
        if lang_text.startswith("Vše"):
            pref_langs = []  # prázdný = všechny
        else:
            # Extrahuj kódy: "cze / ces (Čeština)" → ["cze","ces"]
            import re
            codes = re.findall(r'\b([a-z]{2,3})\b', lang_text.split("(")[0])
            pref_langs = [c.lower() for c in codes]

        # Spusť hromadnou extrakci
        out_dir = self._get_outdir()
        self._run_batch(mkvs, pref_langs, out_dir)

    def _run_batch(self, mkvs, pref_langs, out_dir):
        """Hromadná extrakce titulků z více MKV souborů na pozadí."""
        import threading

        def _run():
            self._ui(self.btn_start.setEnabled, False)
            self._ui(self.btn_all.setEnabled, False)
            total = len(mkvs)
            ok = 0; fail = 0

            for i, mkv_path in enumerate(mkvs):
                self._ui(self.log_box.append, f"[{i+1}/{total}] {Path(mkv_path).name}")
                tracks = get_subtitle_tracks(mkv_path)

                # Filtruj jen textové stopy
                text_tracks = [t for t in tracks if not t["image_based"]]
                if not text_tracks:
                    self._ui(self.log_box.append, "  ⚠ Žádné textové titulkové stopy")
                    continue

                # Vyber stopy podle jazyka
                if pref_langs:
                    # Nejdřív hledej preferovaný jazyk
                    selected = [t for t in text_tracks
                                if t["language"].lower() in pref_langs]
                    # Pokud nenalezen, vezmi první dostupnou
                    if not selected:
                        selected = [text_tracks[0]]
                        self._ui(self.log_box.append,
                            f"  ⚠ Jazyk {pref_langs} nenalezen, extrahuje se: "
                            f"{text_tracks[0]['language']}")
                else:
                    selected = text_tracks  # všechny

                # Extrahuj každou vybranou stopu
                stem = Path(mkv_path).stem
                dst_dir = out_dir or str(Path(mkv_path).parent)
                os.makedirs(dst_dir, exist_ok=True)

                for t in selected:
                    lang = t["language"]
                    ext_map = {
                        "subrip":"srt","ass":"ass","ssa":"ssa",
                        "mov_text":"srt","webvtt":"vtt"
                    }
                    ext = ext_map.get(t["codec"].lower(), "srt")
                    # Suffix: název_jazyk_index.srt
                    suffix = f"_{lang}_{t['sub_index']}" if len(selected) > 1 else f"_{lang}"
                    dst = str(Path(dst_dir) / f"{stem}{suffix}.{ext}")

                    try:
                        import subprocess as _sp
                        r = _sp.run(
                            [FFMPEG, "-y", "-i", mkv_path,
                             "-map", f"0:s:{t['sub_index']}", dst],
                            capture_output=True, timeout=120)
                        if r.returncode == 0 and Path(dst).exists():
                            size = Path(dst).stat().st_size
                            if size > 0:
                                self._ui(self.log_box.append, f"  ✅ {Path(dst).name}")
                                ok += 1
                            else:
                                Path(dst).unlink(missing_ok=True)
                                self._ui(self.log_box.append, f"  ❌ Prázdný soubor: {Path(dst).name}")
                                fail += 1
                        else:
                            self._ui(self.log_box.append, f"  ❌ ffmpeg chyba: {Path(dst).name}")
                            fail += 1
                    except Exception as e:
                        self._ui(self.log_box.append, f"  ❌ Chyba: {e}")
                        fail += 1

            self._ui(self.log_box.append, f"\n✅ Hotovo: {ok} extrahováno, {fail} selhalo")

            self._ui(self.btn_start.setEnabled, True)
            self._ui(self.btn_all.setEnabled, True)

        threading.Thread(target=_run, daemon=True).start()

    def _on_mkv_select(self, row):
        if row<0 or row>=len(self.mkv_files): return
        tracks=get_subtitle_tracks(self.mkv_files[row])
        self.track_table.setRowCount(len(tracks))
        for i,t in enumerate(tracks):
            self.track_table.setItem(i,0,QTableWidgetItem(str(t["sub_index"])))
            self.track_table.setItem(i,1,QTableWidgetItem(t["language"]))
            self.track_table.setItem(i,2,QTableWidgetItem(t["codec"]))
            self.track_table.setItem(i,3,QTableWidgetItem(t["title"]))
            flags=[n for n,k in (("výchozí","default"),("vynucené","forced"),("pro neslyšící","sdh")) if t.get(k)]
            if t["image_based"]: flags.append("obrázkové")
            self.track_table.setItem(i,4,QTableWidgetItem(", ".join(flags)))
            if t["image_based"]:
                for c in range(5):
                    item=self.track_table.item(i,c)
                    if item: item.setForeground(QColor(C['muted']))

    # ── Náhled stopy ─────────────────────────────────────────────────────────
    def _cur_mkv(self):
        r=self.mkv_list.currentRow()
        return self.mkv_files[r] if 0<=r<len(self.mkv_files) else None

    def _on_track_select(self):
        mkv=self._cur_mkv()
        rows=sorted({i.row() for i in self.track_table.selectedIndexes()})
        if not mkv or not rows or not FFMPEG: self.preview_box.clear(); return
        idx=rows[0]
        self._prev_token=getattr(self,"_prev_token",0)+1; token=self._prev_token
        self.preview_box.setPlainText("Načítám náhled…")
        def job():
            try:
                r=subprocess.run([FFMPEG,"-v","error","-i",mkv,"-map",f"0:s:{idx}","-t","240","-f","srt","-"],
                                 capture_output=True,text=True,timeout=40,encoding="utf-8",errors="replace")
                lines=[]
                for blk in re.split(r"\n\s*\n",r.stdout.strip()):
                    p=blk.strip().splitlines()
                    if len(p)>=3 and "-->" in p[1]:
                        lines.append(p[1].split(" --> ")[0].split(",")[0]+"   "+" ".join(p[2:]))
                    if len(lines)>=14: break
                txt="\n".join(lines) or "(stopa je obrázková nebo v prvních minutách nic neobsahuje)"
            except Exception as e:
                txt=f"Náhled se nepodařilo načíst: {e}"
            if token==self._prev_token: self._ui(self.preview_box.setPlainText,txt)
        threading.Thread(target=job,daemon=True).start()

    # ── Extrahovat a přeložit ────────────────────────────────────────────────
    def _extract_and_translate(self):
        tasks=self._collect_tasks(False)
        if not tasks: QMessageBox.warning(self,"Nic","Vyber v tabulce titulkovou stopu."); return
        out_dir=self._get_outdir()
        self.log_box.clear(); self.btn_tr.setEnabled(False)
        def job():
            outs=[]
            for mkv,t in tasks:
                d=out_dir or str(Path(mkv).parent)
                os.makedirs(d,exist_ok=True)
                if extract_track(mkv,t,d,lambda m: self._ui(self.log_box.append,m)) and t.get("_out","").lower().endswith(".srt"):
                    outs.append(t["_out"])
                elif t.get("_out"): self._ui(self.log_box.append,"ℹ Stopa je ASS – k překladu je potřeba SRT, přeskočeno.")
            self._ui(self.btn_tr.setEnabled,True)
            if outs: self._ui(self.translate_requested.emit,outs)
            else: self._ui(self.log_box.append,"Nic k překladu.")
        threading.Thread(target=job,daemon=True).start()

    # ── Přibalit externí titulky ─────────────────────────────────────────────
    @staticmethod
    def _guess_lang(name,default):
        n=name.lower()
        for pat,code in ((r"(?:^|[._\-\[( ])(cze|ces|cz|cs)\b","cze"),(r"(?:^|[._\-\[( ])(slo|slk|sk)\b","slo"),
                         (r"(?:^|[._\-\[( ])(eng|en)\b","eng"),(r"(?:^|[._\-\[( ])(ger|deu|de)\b","ger"),
                         (r"(?:^|[._\-\[( ])(fre|fra|fr)\b","fre"),(r"(?:^|[._\-\[( ])(pol|pl)\b","pol")):
            if re.search(pat,n): return code
        return default

    def _mux_subs(self):
        mkv=self._cur_mkv()
        if not mkv: QMessageBox.warning(self,"Žádné MKV","Nejdřív vyber MKV v seznamu."); return
        paths,_=_pick_open_files(self,"Titulky k přibalení",str(Path(mkv).parent),"Titulky (*.srt *.ass *.ssa *.vtt);;Vše (*)")
        if not paths: return
        lt=self.combo_lang.currentText()
        default="und" if lt.startswith("Vše") else lt.split()[0]
        n_exist=len(get_subtitle_tracks(mkv))
        out=str(Path(self._get_outdir() or Path(mkv).parent)/(Path(mkv).stem+"_titulky.mkv"))
        cmd=[FFMPEG,"-y","-i",mkv]
        for p in paths: cmd+=["-i",p]
        cmd+=["-map","0"]
        for k in range(len(paths)): cmd+=["-map",f"{k+1}:0"]
        cmd+=["-c","copy"]
        for k,p in enumerate(paths):
            cmd+=[f"-metadata:s:s:{n_exist+k}",f"language={self._guess_lang(Path(p).name,default)}",
                  f"-metadata:s:s:{n_exist+k}",f"title={Path(p).stem}"]
        cmd.append(out)
        self._run_remux(cmd,out,f"Přibaluji {len(paths)} titulků")

    # ── Odebrat stopy ────────────────────────────────────────────────────────
    def _strip_tracks(self):
        mkv=self._cur_mkv()
        rows=sorted({i.row() for i in self.track_table.selectedIndexes()})
        if not mkv or not rows: QMessageBox.warning(self,"Nic","Vyber v tabulce stopy, které se mají odebrat."); return
        out=str(Path(self._get_outdir() or Path(mkv).parent)/(Path(mkv).stem+"_bez_titulku.mkv"))
        cmd=[FFMPEG,"-y","-i",mkv,"-map","0"]
        for r in rows: cmd+=["-map",f"-0:s:{r}"]
        cmd+=["-c","copy",out]
        self._run_remux(cmd,out,f"Odebírám {len(rows)} stop")

    def _run_remux(self,cmd,out,what):
        if not FFMPEG: QMessageBox.critical(self,"ffmpeg chybí","ffmpeg nebyl nalezen."); return
        os.makedirs(os.path.dirname(out),exist_ok=True)
        self.log_box.clear(); self.log_box.append(f"{what} → {Path(out).name}")
        for b in (self.btn_mux,self.btn_strip): b.setEnabled(False)
        def job():
            try:
                r=subprocess.run(cmd,capture_output=True,text=True,timeout=3600,encoding="utf-8",errors="replace")
                ok=r.returncode==0 and os.path.exists(out)
                err=(r.stderr or "").strip().splitlines()[-1] if not ok and r.stderr else ""
            except Exception as e:
                ok,err=False,str(e)
            self._ui(self.log_box.append,("✅ Hotovo: "+out) if ok else ("❌ "+(err or "ffmpeg selhal")))
            for b in (self.btn_mux,self.btn_strip): self._ui(b.setEnabled,True)
        threading.Thread(target=job,daemon=True).start()

    def _collect_tasks(self, all_tracks=False):
        tasks=[]
        sel_row=self.mkv_list.currentRow()
        if sel_row<0: return tasks
        mkv=self.mkv_files[sel_row]
        tracks=get_subtitle_tracks(mkv)
        if all_tracks:
            for t in tracks:
                if not t["image_based"]: tasks.append((mkv,t))
        else:
            for idx in self.track_table.selectedIndexes():
                r=idx.row()
                if r<len(tracks) and not tracks[r]["image_based"]:
                    if (mkv,tracks[r]) not in tasks: tasks.append((mkv,tracks[r]))
        return tasks

    def _start(self): self._run_tasks(self._collect_tasks(False))
    def _start_all(self): self._run_tasks(self._collect_tasks(True))

    def _run_tasks(self, tasks):
        if not tasks: QMessageBox.warning(self,"Nic","Vyber titulkové stopy k extrakci."); return
        if not FFMPEG: QMessageBox.critical(self,"ffmpeg chybí","ffmpeg nebyl nalezen."); return
        self.log_box.clear()
        self.worker=MkvWorker(tasks,self._get_outdir())
        self.worker.log_sig.connect(self.log_box.append)
        self.worker.done_sig.connect(lambda ok,t: QMessageBox.information(self,"Hotovo",f"Extrahováno: {ok}/{t}"))
        self.worker.start()


# ══════════════════════════════════════════════════════════════════════════════
#  MODUL 5 – ID3 OPRAVÁŘ
# ══════════════════════════════════════════════════════════════════════════════

try:
    from mutagen.id3 import ID3, ID3NoHeaderError, TPE1
    from mutagen.id3 import Encoding as ID3Encoding
    MUTAGEN_OK = True
except ImportError:
    MUTAGEN_OK = False

def get_artist_tag(path):
    try:
        from mutagen.id3 import ID3
        tags=ID3(str(path)); frame=tags.get("TPE1")
        return str(frame) if frame else None
    except: return None

def apply_artist_fix(path, new_artist):
    try:
        try: tags=ID3(str(path))
        except ID3NoHeaderError: tags=ID3()
        tags["TPE1"]=TPE1(encoding=ID3Encoding.UTF8, text=new_artist)
        tags.save(str(path), v2_version=3, v1=2)
        return None
    except Exception as e: return str(e)

# ══════════════════════════════════════════════════════════════════════════════
#  MODUL – PŘEKLAD TITULKŮ
# ══════════════════════════════════════════════════════════════════════════════

import urllib.error, hashlib

class TranslateError(Exception):
    """HTTP chyba překladače (kód, detail, případná doba čekání)."""
    def __init__(self, code, detail="", retry_after=None):
        super().__init__(f"HTTP {code}: {detail[:200]}")
        self.code, self.detail = code, detail
        ra = None
        try:
            if retry_after: ra = float(retry_after)
        except (TypeError, ValueError):
            ra = None
        if ra is None:
            m = re.search(r'retryDelay"?\s*:\s*"?(\d+)', detail or "")
            if m: ra = float(m.group(1))
        self.retry_after = ra

class TranslateFatal(Exception):
    """Chyba, u které nemá smysl opakovat (špatný klíč, model, vyčerpaná denní kvóta)."""

def _http_json(url, data=None, headers=None, timeout=90):
    body = json.dumps(data).encode("utf-8") if data is not None else None
    h = {"User-Agent": f"MediaForge/{APP_VERSION}", "Accept": "application/json"}
    if body: h["Content-Type"] = "application/json"
    h.update(headers or {})
    req = urllib.request.Request(url, data=body, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try: detail = e.read().decode("utf-8", "replace")
        except Exception: detail = ""
        raise TranslateError(e.code, detail, e.headers.get("Retry-After"))

# Překladové enginy: id → (název v nabídce, krátký popis, kde získat klíč)
TRANSLATE_ENGINES = [
    ("gemini", "Gemini – AI s kontextem (zdarma, doporučeno)"),
    ("deepl",  "DeepL Free – přirozený překlad (zdarma)"),
    ("openai", "Vlastní AI – Groq / OpenRouter / Mistral / Ollama"),
    ("azure",  "Microsoft Translator (Azure) – 2 mil. znaků zdarma"),
    ("google", "Google Translate – bez klíče (základní)"),
]
TRANSLATE_HELP = {
    "gemini": 'Klíč zdarma bez karty: <a href="https://aistudio.google.com/apikey">aistudio.google.com/apikey</a>. '
              'AI čte okolní titulky, drží jména, tykání/vykání a překládá hovorově.',
    "deepl":  'Klíč zdarma (500 000 znaků/měsíc ≈ 5–8 filmů): <a href="https://www.deepl.com/pro-api">deepl.com/pro-api</a>. '
              'Klíč končí „:fx“.',
    "openai": 'Libovolné API kompatibilní s OpenAI. Zdarma: <a href="https://console.groq.com/keys">Groq</a>, '
              '<a href="https://openrouter.ai/keys">OpenRouter</a> (modely „:free“), Mistral. '
              'Ollama běží lokálně a offline, klíč není potřeba.',
    "azure":  'Oficiální Microsoft Translator, plán F0 = 2 000 000 znaků/měsíc zdarma (vyžaduje účet Azure, '
              'klíč a region najdeš v portálu u zdroje Translator: „Keys and Endpoint“). '
              'Dřívější neoficiální bezklíčový přístup přes Edge už nefunguje.',
    "google": 'Bez klíče, ale překládá větu po větě bez kontextu – výsledek je strojovější.',
}
TRANSLATE_MODELS = {
    "gemini": ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.6-flash"],
}
OPENAI_PRESETS = [
    ("Groq (zdarma)",              "https://api.groq.com/openai/v1",  "llama-3.3-70b-versatile"),
    ("OpenRouter (modely :free)",  "https://openrouter.ai/api/v1",    "meta-llama/llama-3.3-70b-instruct:free"),
    ("Mistral (zdarma Experiment)","https://api.mistral.ai/v1",       "mistral-small-latest"),
    ("Ollama – lokálně, offline",  "http://localhost:11434/v1",       "qwen2.5:14b"),
    ("Jiné (vlastní adresa)",      "",                                ""),
]
LANG_EN = {"cs":"Czech","sk":"Slovak","en":"English","de":"German","fr":"French","es":"Spanish",
           "it":"Italian","pl":"Polish","hu":"Hungarian","ro":"Romanian","ru":"Russian",
           "uk":"Ukrainian","ja":"Japanese","zh-CN":"Simplified Chinese"}
DEEPL_TARGET = {"cs":"CS","sk":"SK","en":"EN-US","de":"DE","fr":"FR","es":"ES","it":"IT","pl":"PL",
                "hu":"HU","ro":"RO","ru":"RU","uk":"UK","ja":"JA","zh-CN":"ZH"}

def _ts_path():
    return _config_dir() / "translate_settings.json"

def load_translate_settings():
    try:
        return json.loads(_ts_path().read_text(encoding="utf-8"))
    except Exception:
        return {}

def save_translate_settings(d):
    try:
        p = _ts_path()
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        try: os.chmod(p, 0o600)
        except Exception: pass
    except Exception:
        pass

def _plain_len(s):
    return len(re.sub(r"<[^>]+>|\{[^}]*\}", "", s))

def _rewrap(text, maxw=42):
    """Zalomí titulek na max. 2 vyvážené řádky (dialogové řádky s pomlčkou nechá)."""
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    if not lines: return text
    if len(lines) >= 2 and all(l.lstrip("<i>").lstrip().startswith(("-", "–", "—")) for l in lines):
        return "\n".join(lines)
    if len(lines) <= 2 and all(_plain_len(l) <= maxw + 3 for l in lines):
        return "\n".join(lines)
    flat = " ".join(lines)
    if _plain_len(flat) <= maxw:
        return flat
    words = flat.split(" ")
    if len(words) < 2: return flat
    best, best_cost = 1, None
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        la, lb = _plain_len(a), _plain_len(b)
        cost = max(la, lb) + (0 if la <= lb else 2)   # spodní řádek raději delší
        if best_cost is None or cost < best_cost: best, best_cost = i, cost
    return " ".join(words[:best]) + "\n" + " ".join(words[best:])

def _guess_title(path):
    s = Path(path).stem
    s = re.split(r"(?i)[ ._\-\[(](?:2160p|1080p|720p|480p|web[-_. ]?dl|webrip|bluray|brrip|hdtv|x26[45]|hevc|cze|eng|cs|en)\b", s)[0]
    s = re.sub(r"[._]+", " ", s).strip(" -")
    return s[:80]

def _llm_system(src, dst, title, note):
    sn = LANG_EN.get(src, "the source language (detect it)")
    dn = LANG_EN.get(dst, dst)
    extra = ""
    if dst == "cs":
        extra = ("For Czech: write natural spoken Czech as in a good dubbing/subtitle studio, not bookish. "
                 "Choose tykání/vykání from the relationship of the speakers and keep it consistent. "
                 "Use correct grammatical gender from context. Translate idioms and jokes by Czech equivalents. ")
    s = (f"You are a professional film/TV subtitle translator. Translate subtitle cues from {sn} to {dn}.\n"
         "Rules:\n"
         "- Translate the MEANING and tone, never word by word. Use idiomatic, natural, spoken language of a native speaker; "
         "adapt idioms, slang, jokes and swearing to equivalents.\n"
         f"- {extra}Keep names of people and places unchanged (unless they have a common translated form).\n"
         "- Cues are consecutive lines of one dialogue. A sentence may continue in the next cue - make the parts read naturally together. "
         "Use the CONTEXT (previous cues with their translations) for consistency of terms, names and register.\n"
         "- Never merge, split, drop or reorder cues: output exactly one translation per given id.\n"
         "- Subtitles must be short and easy to read: at most 2 lines, about 42 characters per line (separate lines with \\n). "
         "Condense wordy phrases while keeping the meaning.\n"
         "- Keep formatting: <i></i> tags, leading dashes of dialogue, music notes, [sound descriptions] (translate the text inside).\n"
         "- Reply with ONLY a JSON array: [{\"id\": <id>, \"t\": \"<translation>\"}, ...] and nothing else.\n")
    if title: s += f"\nThe film/series: {title}\n"
    if note:  s += f"Extra notes from the user (genre, characters, terms, style): {note}\n"
    return s

def _parse_llm_json(text):
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.S).strip()
    a, b = t.find("["), t.rfind("]")
    if a < 0 or b <= a:
        a, b = t.find("{"), t.rfind("}")
        if a < 0 or b <= a: raise ValueError("odpověď není JSON")
    data = json.loads(t[a:b+1])
    if isinstance(data, dict):
        for v in data.values():
            if isinstance(v, list): data = v; break
    out = {}
    for it in data:
        try: out[int(it["id"])] = str(it.get("t", it.get("text", "")))
        except Exception: continue
    return out


class SubtitleTranslateWorker(QThread):
    """Přeloží SRT soubory: Gemini / vlastní AI (s kontextem), DeepL Free nebo Google Translate."""
    progress  = pyqtSignal(int, int)       # current, total
    log       = pyqtSignal(str)
    file_done = pyqtSignal(str, bool)      # path, ok
    all_done  = pyqtSignal(int, int)       # ok, fail
    cue_progress = pyqtSignal(int, int)    # hotové / všechny titulky aktuálního souboru

    LANGUAGES = {
        "Čeština (cs)":     "cs",
        "Slovenština (sk)": "sk",
        "Angličtina (en)":  "en",
        "Němčina (de)":     "de",
        "Francouzština (fr)":"fr",
        "Španělština (es)": "es",
        "Italština (it)":   "it",
        "Polština (pl)":    "pl",
        "Maďarština (hu)":  "hu",
        "Rumunština (ro)":  "ro",
        "Ruština (ru)":     "ru",
        "Ukrajinština (uk)":"uk",
        "Japonština (ja)":  "ja",
        "Čínština (zh)":    "zh-CN",
    }

    BATCH = {"google": 50, "azure": 40, "deepl": 40, "gemini": 40, "openai": 25}
    INTERVAL = {"google": 0.3, "azure": 0.3, "deepl": 0.3, "gemini": 4.5, "openai": 2.0}
    CONTEXT_CUES = 8

    def __init__(self, files, src_lang, dst_lang, out_dir, suffix, cfg=None):
        super().__init__()
        self.files    = files
        self.src_lang = src_lang   # "auto" nebo kód
        self.dst_lang = dst_lang
        self.out_dir  = out_dir
        self.suffix   = suffix
        self.cfg      = cfg or {"engine": "google"}
        self.engine   = self.cfg.get("engine", "google")
        self.interval = self.INTERVAL.get(self.engine, 1.0)
        self._last    = 0.0
        self._stop    = False
        self.cache    = {}
        self.allow_fallback = True

    def stop(self): self._stop = True

    # ── pomocné ──────────────────────────────────────────────────────────────
    def _sleep(self, sec):
        end = time.time() + sec
        while time.time() < end and not self._stop:
            time.sleep(0.2)

    def _pace(self):
        wait = self._last + self.interval - time.time()
        if wait > 0: self._sleep(wait)
        self._last = time.time()

    def _retry(self, fn):
        """Zavolá fn s ohledem na limity: 429/5xx a síťové chyby se zopakují."""
        attempts = 6
        for attempt in range(attempts):
            if self._stop: raise TranslateFatal("zastaveno")
            self._pace()
            try:
                return fn()
            except TranslateError as e:
                low = (e.detail or "").lower().replace(" ", "")
                if e.code == 429 and ("perday" in low or "daily" in low):
                    raise TranslateFatal("Vyčerpaná denní kvóta zdarma. Dosavadní překlad je uložený – "
                                         "spusť znovu zítra (nebo změň model/službu), naváže se.")
                if e.code == 456:
                    raise TranslateFatal("DeepL: vyčerpaný měsíční limit 500 000 znaků.")
                if e.code in (429, 500, 502, 503, 504) and attempt < attempts - 1:
                    wait = e.retry_after or min(15 * (attempt + 1), 75)
                    self.log.emit(f"  ⏳ limit/přetížení služby ({e.code}), čekám {int(wait)} s…")
                    self._sleep(wait + 1); continue
                if e.code in (401, 403):
                    raise TranslateFatal("Služba odmítla klíč (401/403) – zkontroluj API klíč.")
                if e.code == 404:
                    raise TranslateFatal("Model nebo adresa nenalezena (404) – zkontroluj název modelu / URL.")
                if e.code == 400 and "api key" in low:
                    raise TranslateFatal("Neplatný API klíč.")
                raise TranslateFatal(f"Chyba služby: {e}")
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                if attempt < 3:
                    self.log.emit(f"  ⏳ síťová chyba ({e}), zkouším znovu…")
                    self._sleep(5 * (attempt + 1)); continue
                raise TranslateFatal(f"Nelze se připojit ke službě: {e}")
        raise TranslateFatal("Služba neodpovídá.")

    # ── jednotlivé služby ────────────────────────────────────────────────────
    def _translate_text(self, text, src, dst):
        """Google Translate neoficiální endpoint (bez klíče)."""
        if len(text) > 4500:
            parts = text.split("\n")
            result_parts = []
            chunk = ""
            for part in parts:
                if len(chunk) + len(part) > 4000:
                    if chunk:
                        result_parts.append(self._translate_chunk(chunk.strip(), src, dst))
                        time.sleep(0.2)
                    chunk = part + "\n"
                else:
                    chunk += part + "\n"
            if chunk.strip():
                result_parts.append(self._translate_chunk(chunk.strip(), src, dst))
            return "\n".join(result_parts)
        return self._translate_chunk(text, src, dst)

    def _translate_chunk(self, text, src, dst):
        import urllib.parse
        params = urllib.parse.urlencode({"client": "gtx", "sl": src, "tl": dst, "dt": "t", "q": text})
        url = f"https://translate.googleapis.com/translate_a/single?{params}"
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"})
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.loads(r.read().decode("utf-8"))
        return "".join(item[0] for item in data[0] if item[0])

    def _batch_google(self, texts):
        SEP = " ||| "
        res = self._retry(lambda: self._translate_text(SEP.join(texts), self.src_lang, self.dst_lang))
        parts = [p.strip() for p in res.split("|||")]
        if len(parts) != len(texts):               # služba sloučila části – přeložit po jednom
            self.log.emit("  ⚠ Google sloučil titulky, překládám po jednom")
            parts = [self._retry(lambda t=t: self._translate_chunk(t, self.src_lang, self.dst_lang))
                     for t in texts]
        return parts

    def _batch_deepl(self, texts):
        key = self.cfg.get("key", "").strip()
        host = "https://api-free.deepl.com" if key.endswith(":fx") else "https://api.deepl.com"
        body = {"text": [t.replace("\n", " ") for t in texts],
                "target_lang": DEEPL_TARGET.get(self.dst_lang, self.dst_lang.upper()),
                "preserve_formatting": True, "tag_handling": "html"}
        if self.src_lang != "auto":
            body["source_lang"] = self.src_lang.split("-")[0].upper()
        if self.title: body["context"] = self.title
        d = self._retry(lambda: _http_json(host + "/v2/translate", body,
                                           {"Authorization": f"DeepL-Auth-Key {key}"}))
        out = [x["text"] for x in d["translations"]]
        if len(out) != len(texts): raise TranslateFatal("DeepL vrátil jiný počet titulků.")
        return out

    def _batch_azure(self, texts):
        import urllib.parse
        c = self.cfg
        dst = {"zh-CN": "zh-Hans"}.get(self.dst_lang, self.dst_lang)
        q = {"api-version": "3.0", "to": dst, "textType": "plain"}
        if self.src_lang != "auto":
            q["from"] = {"zh-CN": "zh-Hans"}.get(self.src_lang, self.src_lang)
        url = "https://api.cognitive.microsofttranslator.com/translate?" + urllib.parse.urlencode(q)
        h = {"Ocp-Apim-Subscription-Key": c.get("key", "").strip()}
        if c.get("region", "").strip(): h["Ocp-Apim-Subscription-Region"] = c["region"].strip()
        d = self._retry(lambda: _http_json(url, [{"Text": t.replace("\n", " ")} for t in texts], h))
        out = [x["translations"][0]["text"] for x in d]
        if len(out) != len(texts): raise TranslateFatal("Microsoft vrátil jiný počet titulků.")
        return out

    def _llm_call(self, system, user):
        c = self.cfg
        if self.engine == "gemini":
            model = c.get("model") or TRANSLATE_MODELS["gemini"][0]
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            body = {"systemInstruction": {"parts": [{"text": system}]},
                    "contents": [{"role": "user", "parts": [{"text": user}]}],
                    "generationConfig": {"temperature": 0.3, "responseMimeType": "application/json"}}
            d = self._retry(lambda: _http_json(url, body, {"x-goog-api-key": c.get("key", "").strip()}))
            try:
                parts = d["candidates"][0]["content"]["parts"]
                return "".join(p.get("text", "") for p in parts if not p.get("thought"))
            except (KeyError, IndexError):
                reason = (d.get("promptFeedback") or {}).get("blockReason") or "prázdná odpověď"
                raise ValueError(f"Gemini: {reason}")
        base = c.get("base_url", "").rstrip("/")
        headers = {}
        if c.get("key", "").strip(): headers["Authorization"] = "Bearer " + c["key"].strip()
        body = {"model": c.get("model", ""), "temperature": 0.3,
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": user}]}
        d = self._retry(lambda: _http_json(base + "/chat/completions", body, headers, timeout=180))
        return d["choices"][0]["message"]["content"] or ""

    def _batch_llm(self, ids, texts, context):
        system = _llm_system(self.src_lang, self.dst_lang, self.title, self.cfg.get("note", ""))
        def ask(sub_ids, sub_texts, ctx):
            user = json.dumps({
                "context": [{"id": i, "src": s, "t": t} for i, s, t in ctx],
                "translate": [{"id": i, "t": t} for i, t in zip(sub_ids, sub_texts)]},
                ensure_ascii=False)
            try:
                return _parse_llm_json(self._llm_call(system, user))
            except (ValueError, KeyError) as e:
                self.log.emit(f"  ⚠ neplatná odpověď AI ({e}), zkouším znovu")
                return {}
        got = ask(ids, texts, context)
        missing = [(i, t) for i, t in zip(ids, texts) if not got.get(i, "").strip()]
        if missing:                                  # druhý pokus jen pro chybějící
            got2 = ask([m[0] for m in missing], [m[1] for m in missing], context)
            got.update({k: v for k, v in got2.items() if v.strip()})
        out = []
        for i, t in zip(ids, texts):
            v = got.get(i, "").strip()
            if not v:                                # poslední záchrana – Google
                if not self.allow_fallback:
                    raise TranslateFatal("Služba odpověděla, ale ne ve správném formátu – zkus jiný model.")
                try:
                    v = self._retry(lambda t=t: self._translate_chunk(t, self.src_lang, self.dst_lang))
                    self.log.emit(f"  ⚠ titulek {i}: AI nevrátila překlad, použit Google")
                except Exception:
                    v = t
            out.append(v)
        return out

    def _translate_batch(self, ids, texts, context):
        if self.engine == "google": return self._batch_google(texts)
        if self.engine == "deepl":  return self._batch_deepl(texts)
        if self.engine == "azure":  return self._batch_azure(texts)
        return self._batch_llm(ids, texts, context)

    # ── cache (aby šlo po vyčerpání limitu navázat) ──────────────────────────
    def _ckey(self, text):
        raw = f"{self.engine}|{self.cfg.get('model','')}|{self.src_lang}|{self.dst_lang}|{text}"
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()

    def _cache_path(self):
        return _config_dir() / "translate_cache.json"

    def _load_cache(self):
        try: self.cache = json.loads(self._cache_path().read_text(encoding="utf-8"))
        except Exception: self.cache = {}

    def _save_cache(self):
        try:
            if len(self.cache) > 60000:
                self.cache = dict(list(self.cache.items())[-40000:])
            self._cache_path().write_text(json.dumps(self.cache, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    def translate_texts(self, texts, title=""):
        """Přeloží seznam titulků (po dávkách, s kontextem). Vrací seznam přeložených textů."""
        self.title = title
        n = len(texts)
        out = [None] * n
        for i, t in enumerate(texts):
            if not re.search(r"\w", re.sub(r"<[^>]+>", "", t)):    # jen ♪ / značky – nepřekládat
                out[i] = t
            elif self._ckey(t) in self.cache:
                out[i] = self.cache[self._ckey(t)]
        todo = [i for i in range(n) if out[i] is None]
        cached = sum(1 for i in range(n) if out[i] is not None and out[i] != texts[i])
        skipped = n - len(todo)
        if cached: self.log.emit(f"  ↻ {cached} titulků už je přeloženo (paměť překladů)")
        size = self.BATCH.get(self.engine, 40)
        done = skipped
        for s in range(0, len(todo), size):
            if self._stop: break
            idxs = todo[s:s+size]
            ctx = []
            first = idxs[0]
            j = first - 1
            while j >= 0 and len(ctx) < self.CONTEXT_CUES:
                if out[j] is not None and re.search(r"\w", texts[j]):
                    ctx.append((j + 1, texts[j], out[j]))
                j -= 1
            ctx.reverse()
            res = self._translate_batch([i + 1 for i in idxs], [texts[i] for i in idxs], ctx)
            for i, r in zip(idxs, res):
                out[i] = r
                self.cache[self._ckey(texts[i])] = r
            self._save_cache()
            done += len(idxs)
            self.cue_progress.emit(done, n)
            self.log.emit(f"  ✓ titulky {idxs[0]+1}–{idxs[-1]+1} z {n}")
        return [o if o is not None else texts[i] for i, o in enumerate(out)]

    def _parse_srt(self, content):
        """Parsuje SRT soubor do seznamu [(idx, čas, text), ...]."""
        content = content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
        blocks = re.split(r"\n\s*\n", content.strip())
        result = []
        for block in blocks:
            lines = block.strip().splitlines()
            if len(lines) < 3: continue
            idx_line  = lines[0].strip()
            time_line = lines[1].strip()
            if "-->" not in time_line: continue
            text = "\n".join(lines[2:])
            result.append((idx_line, time_line, text))
        return result

    def _build_srt(self, blocks):
        """Sestaví SRT soubor z bloků."""
        parts = []
        for idx, (num, timing, text) in enumerate(blocks, 1):
            parts.append(f"{num}\n{timing}\n{text}\n")
        return "\n".join(parts)

    def run(self):
        ok = fail = 0
        total = len(self.files)
        self._load_cache()
        self.title = ""
        for file_idx, src_path in enumerate(self.files):
            if self._stop: break
            self.progress.emit(file_idx, total)
            fname = Path(src_path).name
            self.log.emit(f"▶ {fname}")
            try:
                raw = open(src_path, encoding="utf-8-sig", errors="replace").read()
                blocks = self._parse_srt(raw)
                if not blocks:
                    self.log.emit("  ⚠ Prázdný nebo neplatný SRT soubor")
                    fail += 1; self.file_done.emit(src_path, False); continue
                self.log.emit(f"  {len(blocks)} titulkových bloků")
                title = self.cfg.get("title") or _guess_title(src_path)
                texts = [b[2] for b in blocks]
                translated = self.translate_texts(texts, title)
                if self._stop: break
                translated = [_rewrap(t) for t in translated]
                new_srt = self._build_srt([(b[0], b[1], t) for b, t in zip(blocks, translated)])

                stem = Path(src_path).stem
                dst_dir = self.out_dir or str(Path(src_path).parent)
                os.makedirs(dst_dir, exist_ok=True)
                out_path = str(Path(dst_dir) / f"{stem}{self.suffix}_{self.dst_lang}.srt")
                if os.path.abspath(out_path) == os.path.abspath(src_path):
                    out_path = out_path[:-4] + "_new.srt"
                with open(out_path, "w", encoding="utf-8") as f:
                    f.write(new_srt)
                self.log.emit(f"  ✅ Uloženo: {Path(out_path).name}")
                ok += 1
                self.file_done.emit(src_path, True)
            except TranslateFatal as e:
                if self._stop: break
                self.log.emit(f"  ❌ {e}")
                fail += 1
                self.file_done.emit(src_path, False)
                if "klíč" in str(e) or "kvóta" in str(e) or "limit" in str(e) or "Model" in str(e):
                    fail += total - file_idx - 1; break      # další soubory by selhaly stejně
            except Exception as e:
                self.log.emit(f"  ❌ Chyba: {e}")
                fail += 1
                self.file_done.emit(src_path, False)

        self.progress.emit(total, total)
        self.all_done.emit(ok, fail)


class _FnThread(QThread):
    """Spustí funkci mimo GUI vlákno; výsledek vrátí signálem."""
    done = pyqtSignal(bool, str)
    def __init__(self, fn):
        super().__init__(); self.fn = fn
    def run(self):
        try: self.done.emit(True, str(self.fn()))
        except TranslateFatal as e: self.done.emit(False, str(e))
        except Exception as e: self.done.emit(False, str(e))


class SubtitleTranslatePage(QWidget):
    def __init__(self):
        super().__init__()
        self.files  = []
        self.worker = None
        self._setup()

    def _setup(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0,0,0,0); lay.setSpacing(0)
        lay.addWidget(page_header("🌍 Překlad titulků",
            "Přirozený překlad SRT titulků  •  Gemini AI  •  DeepL  •  Microsoft  •  Ollama  •  Google"))

        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setContentsMargins(24,6,24,22); cl.setSpacing(0)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(14)

        # ── Levý panel – soubory ─────────────────────────────────────────────
        left_w = QWidget()
        left   = QVBoxLayout(left_w)
        left.setContentsMargins(8,10,12,8); left.setSpacing(14)

        # Seznam souborů
        lbl = QLabel("SRT soubory ke překladu:"); lbl.setObjectName("muted")
        left.addWidget(lbl)

        self.file_list = QListWidget()
        use_cards(self.file_list, 'translate')
        self.file_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        left.addWidget(self.file_list)

        # Tlačítka přidání
        btn_row = QHBoxLayout(); btn_row.setSpacing(6)
        btn_add = QPushButton("➕ Přidat SRT")
        btn_add.clicked.connect(self._add_files)
        btn_dir = QPushButton("📂 Ze složky")
        btn_dir.setToolTip("Přidá všechny SRT soubory ze složky")
        btn_dir.clicked.connect(self._add_from_dir)
        btn_clr = QPushButton("🗑 Vymazat")
        btn_clr.clicked.connect(self._clear)
        self.count_lbl = QLabel("0 souborů"); self.count_lbl.setObjectName("muted")
        btn_row.addWidget(btn_add); btn_row.addWidget(btn_dir)
        btn_row.addWidget(btn_clr); btn_row.addStretch()
        btn_row.addWidget(self.count_lbl)
        left.addLayout(btn_row)

        # Výstupní složka
        self.outdir_widget, self._get_outdir, self._set_outdir = make_outdir_row(self, "translate")
        left.addWidget(self.outdir_widget)

        # Progress
        self.prog = QProgressBar(); self.prog.setValue(0)
        self.prog_lbl = QLabel("Připraveno"); self.prog_lbl.setObjectName("muted")
        left.addWidget(self.prog); left.addWidget(self.prog_lbl)

        # Start / Stop
        act_row = QHBoxLayout(); act_row.setSpacing(6)
        self.btn_start = QPushButton("▶  Přeložit")
        self.btn_start.setObjectName("primary")
        self.btn_start.clicked.connect(self._start)
        self.btn_stop = QPushButton("⏹ Zastavit")
        self.btn_stop.setObjectName("danger")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._stop)
        act_row.addWidget(self.btn_start, 3); act_row.addWidget(self.btn_stop, 1)
        left.addLayout(act_row)

        # Log
        log_lbl = QLabel("Log:"); log_lbl.setObjectName("muted")
        self.log_box = QTextEdit(); self.log_box.setReadOnly(True)
        self.log_box.setMaximumHeight(160)
        left.addWidget(log_lbl); left.addWidget(self.log_box)

        # ── Pravý panel – nastavení ──────────────────────────────────────────
        right_w = QWidget()
        right   = QVBoxLayout(right_w)
        right.setContentsMargins(12,10,8,8); right.setSpacing(14)
        right.setAlignment(Qt.AlignmentFlag.AlignTop)

        # Překladač
        grp_eng = QGroupBox("Překladač")
        ge = QGridLayout(grp_eng)
        ge.setSpacing(8); ge.setContentsMargins(10,12,10,10)
        ge.setColumnStretch(1,1); ge.setColumnMinimumWidth(0,100)
        self.combo_engine = QComboBox()
        for eid, label in TRANSLATE_ENGINES:
            self.combo_engine.addItem(label, eid)
        self.lbl_help = QLabel(); self.lbl_help.setObjectName("muted")
        self.lbl_help.setWordWrap(True); self.lbl_help.setOpenExternalLinks(True)
        self.combo_preset = QComboBox()
        for name, _u, _m in OPENAI_PRESETS: self.combo_preset.addItem(name)
        self.edit_base = QLineEdit(); self.edit_base.setPlaceholderText("https://…/v1")
        self.edit_key = QLineEdit(); self.edit_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.edit_key.setPlaceholderText("API klíč (uložen jen u tebe v počítači)")
        self.combo_model = QComboBox(); self.combo_model.setEditable(True)
        self.combo_model.setToolTip("Název modelu. Nabídky se časem mění – aktuální najdeš u poskytovatele.")
        self.edit_region = QLineEdit(); self.edit_region.setPlaceholderText("např. westeurope (u „global“ nech prázdné)")
        self.edit_note = QLineEdit()
        self.edit_note.setPlaceholderText("např. komedie, postavy si tykají, Dr. House")
        self.edit_note.setToolTip("Volitelná poznámka pro AI: žánr, jména, zvláštní výrazy, styl (tykání/vykání).\n"
                                  "Pomáhá k přirozenějšímu překladu. Pro DeepL se nepoužívá.")
        self.btn_test = QPushButton("🔌 Otestovat spojení")
        self.btn_test.clicked.connect(self._test_engine)
        self.btn_prev = QPushButton("👁 Vyzkoušet na prvních titulcích")
        self.btn_prev.setToolTip("Přeloží prvních 8 replik vybraného souboru, ať vidíš styl překladu dřív než celý film")
        self.btn_prev.clicked.connect(self._preview_translate)
        self.prev_box = QTextEdit(); self.prev_box.setReadOnly(True); self.prev_box.setFixedHeight(190)
        self.prev_box.setPlaceholderText("Tady uvidíš původní repliky a jejich překlad.")
        self.prev_box.setVisible(False)
        self.lbl_test = QLabel(""); self.lbl_test.setWordWrap(True); self.lbl_test.setObjectName("muted")
        self._eng_rows = {}
        def _row(r, name, w):
            lab = QLabel(name); ge.addWidget(lab, r, 0); ge.addWidget(w, r, 1)
            self._eng_rows[name] = (lab, w)
        ge.addWidget(self.combo_engine, 0, 0, 1, 2)
        ge.addWidget(self.lbl_help, 1, 0, 1, 2)
        _row(2, "Poskytovatel:", self.combo_preset)
        _row(3, "Adresa API:", self.edit_base)
        _row(4, "API klíč:", self.edit_key)
        _row(5, "Model:", self.combo_model)
        _row(6, "Region:", self.edit_region)
        _row(7, "Poznámka:", self.edit_note)
        ge.addWidget(self.btn_test, 8, 0, 1, 2)
        ge.addWidget(self.lbl_test, 9, 0, 1, 2)
        ge.addWidget(self.btn_prev, 10, 0, 1, 2)
        ge.addWidget(self.prev_box, 11, 0, 1, 2)
        right.addWidget(grp_eng)

        # Jazyk zdroje
        grp_lang = QGroupBox("Jazyky překladu")
        gl = QGridLayout(grp_lang)
        gl.setSpacing(12); gl.setContentsMargins(6,4,6,6)
        gl.setColumnStretch(1,1); gl.setColumnMinimumWidth(0,100)

        self.combo_src = QComboBox()
        self.combo_src.addItem("Automaticky (detect)")
        for label in SubtitleTranslateWorker.LANGUAGES:
            self.combo_src.addItem(label)
        self.combo_src.setToolTip("Jazyk zdrojových titulků\nAutomaticky = služba jazyk pozná sama")


        self.combo_dst = QComboBox()
        for label in SubtitleTranslateWorker.LANGUAGES:
            self.combo_dst.addItem(label)
        self.combo_dst.setCurrentText("Čeština (cs)")
        self.combo_dst.setToolTip("Cílový jazyk překladu")

        gl.addWidget(QLabel("Zdroj:"),  0, 0); gl.addWidget(self.combo_src, 0, 1)
        gl.addWidget(QLabel("Cíl:"),    1, 0); gl.addWidget(self.combo_dst, 1, 1)
        right.addWidget(grp_lang)

        # Možnosti výstupu
        grp_out = QGroupBox("Výstup")
        go = QGridLayout(grp_out)
        go.setSpacing(8); go.setContentsMargins(10,12,10,10)
        go.setColumnStretch(1,1); go.setColumnMinimumWidth(0,100)

        self.suffix_edit = QLineEdit("_translated")
        self.suffix_edit.setToolTip(
            "Suffix výstupního souboru před kódem jazyka\n"
            "Příklad: film_translated_cs.srt")
        go.addWidget(QLabel("Suffix:"), 0, 0); go.addWidget(self.suffix_edit, 0, 1)

        # Ukládání: vedle originálu nebo do výstupní složky
        self.chk_beside = QCheckBox("Uložit vedle originálu")
        self.chk_beside.setChecked(True)
        self.chk_beside.setToolTip("Ignoruje nastavení výstupní složky")
        go.addWidget(self.chk_beside, 1, 0, 1, 2)
        right.addWidget(grp_out)

        # Info box
        grp_info = QGroupBox("Informace")
        gi = QVBoxLayout(grp_info)
        gi.setContentsMargins(10,12,10,10); gi.setSpacing(4)
        info = QLabel(
            "AI překladače (Gemini, Groq…) čtou okolní titulky,\n"
            "drží jména i tykání/vykání a píší hovorovou řečí.\n"
            "Delší řádky se automaticky zalomí na max. 2 řádky.\n\n"
            "Hotové titulky se pamatují: když dojde denní limit\n"
            "zdarma, příště se naváže tam, kde to skončilo.\n\n"
            "Zdarma limity: Gemini ≈ stovky požadavků denně\n"
            "(film ≈ 40 požadavků), DeepL 500 000 znaků/měs."
        )
        info.setObjectName("muted")
        info.setWordWrap(True)
        gi.addWidget(info)
        right.addWidget(grp_info)
        right.addStretch()

        # Scroll pro pravý panel
        right_scroll = QScrollArea()
        right_scroll.setWidget(right_w)
        right_scroll.setWidgetResizable(True)
        right_scroll.setMinimumWidth(280)
        right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        right_scroll.setStyleSheet("QScrollArea{border:none;background:transparent;}")

        splitter.addWidget(left_w); splitter.addWidget(right_scroll)
        splitter.setStretchFactor(0, 3); splitter.setStretchFactor(1, 2)
        splitter.setSizes([700, 380])
        cl.addWidget(splitter)
        lay.addWidget(content)

        self._ts = load_translate_settings()
        self._engine_loaded = None
        self.combo_engine.currentIndexChanged.connect(self._on_engine_changed)
        self.combo_preset.currentIndexChanged.connect(self._on_preset_changed)
        eng = self._ts.get("engine", "google")
        i = max(0, self.combo_engine.findData(eng))
        self.combo_engine.setCurrentIndex(i)
        self.edit_note.setText(self._ts.get("note", ""))
        self._on_engine_changed()

    # ── Nastavení překladače ─────────────────────────────────────────────────
    def _eng(self):
        return self.combo_engine.currentData() or "google"

    def _store_current(self):
        eng = self._engine_loaded
        if not eng: return
        e = self._ts.setdefault("engines", {}).setdefault(eng, {})
        e["key"] = self.edit_key.text().strip()
        e["model"] = self.combo_model.currentText().strip()
        if eng == "azure":
            e["region"] = self.edit_region.text().strip()
        if eng == "openai":
            e["base_url"] = self.edit_base.text().strip()
            e["preset"] = self.combo_preset.currentIndex()

    def _on_engine_changed(self, *_):
        self._store_current()
        eng = self._eng()
        self._engine_loaded = eng
        e = self._ts.get("engines", {}).get(eng, {})
        self.lbl_help.setText(TRANSLATE_HELP.get(eng, ""))
        env_key = {"gemini": "GEMINI_API_KEY", "deepl": "DEEPL_API_KEY", "azure": "AZURE_TRANSLATOR_KEY"}.get(eng)
        self.edit_key.setText(e.get("key", "") or (os.environ.get(env_key, "") if env_key else ""))
        self.edit_region.setText(e.get("region", ""))
        self.combo_model.blockSignals(True); self.combo_model.clear()
        if eng == "gemini":
            self.combo_model.addItems(TRANSLATE_MODELS["gemini"])
            self.combo_model.setCurrentText(e.get("model") or TRANSLATE_MODELS["gemini"][0])
        elif eng == "openai":
            p = e.get("preset", 0)
            self.combo_preset.blockSignals(True); self.combo_preset.setCurrentIndex(p); self.combo_preset.blockSignals(False)
            self.combo_model.addItems([m for _n, _u, m in OPENAI_PRESETS if m])
            self.combo_model.setCurrentText(e.get("model") or OPENAI_PRESETS[p][2])
            self.edit_base.setText(e.get("base_url") or OPENAI_PRESETS[p][1])
        self.combo_model.blockSignals(False)
        show = {"Poskytovatel:": eng == "openai", "Adresa API:": eng == "openai",
                "API klíč:": eng in ("gemini", "deepl", "openai", "azure"),
                "Region:": eng == "azure",
                "Model:": eng in ("gemini", "openai"),
                "Poznámka:": eng in ("gemini", "openai")}
        for name, (lab, w) in self._eng_rows.items():
            lab.setVisible(show[name]); w.setVisible(show[name])
        self.btn_test.setVisible(eng != "google")
        self.lbl_test.setText("")

    def _on_preset_changed(self, i):
        if self._eng() != "openai": return
        _n, url, model = OPENAI_PRESETS[i]
        if url: self.edit_base.setText(url)
        if model: self.combo_model.setCurrentText(model)

    def _engine_cfg(self):
        eng = self._eng()
        cfg = {"engine": eng, "key": self.edit_key.text().strip(),
               "model": self.combo_model.currentText().strip(),
               "base_url": self.edit_base.text().strip(), "region": self.edit_region.text().strip(), "note": self.edit_note.text().strip()}
        return cfg

    def _save_settings(self):
        self._store_current()
        self._ts["engine"] = self._eng()
        self._ts["note"] = self.edit_note.text().strip()
        save_translate_settings(self._ts)

    def _check_cfg(self, cfg):
        eng = cfg["engine"]
        local = "localhost" in cfg["base_url"] or "127.0.0.1" in cfg["base_url"]
        if eng in ("gemini", "deepl", "azure") and not cfg["key"]:
            return "Vlož API klíč (odkaz je v nabídce výše, získání je zdarma)."
        if eng == "openai":
            if not cfg["base_url"]: return "Vyplň adresu API."
            if not cfg["model"]: return "Vyplň název modelu."
            if not cfg["key"] and not local: return "Vlož API klíč."
        return None

    def _test_engine(self):
        cfg = self._engine_cfg()
        err = self._check_cfg(cfg)
        if err:
            self.lbl_test.setText("⚠ " + err); return
        self._save_settings()
        dst_text = self.combo_dst.currentText()
        dst = SubtitleTranslateWorker.LANGUAGES.get(dst_text, "cs")
        self.btn_test.setEnabled(False); self.lbl_test.setText("Zkouším…")
        def job():
            w = SubtitleTranslateWorker([], "en", dst, "", "", cfg)
            w.interval = 0; w.title = ""; w.allow_fallback = False
            msgs = []
            w.log.connect(msgs.append)
            out = w._translate_batch([1, 2], ["Where have you been? I was worried sick.",
                                              "Oh, come on! Don't give me that look."], [])
            return " / ".join(out)
        self._test_thread = _FnThread(job)
        self._test_thread.done.connect(self._on_test_done)
        self._test_thread.start()

    def _preview_translate(self):
        row = self.file_list.currentRow()
        path = self.files[row] if 0 <= row < len(self.files) else (self.files[0] if self.files else None)
        if not path:
            QMessageBox.warning(self, "Žádný soubor", "Nejdřív přidej SRT soubor."); return
        cfg = self._engine_cfg()
        err = self._check_cfg(cfg)
        if err: QMessageBox.warning(self, "Nastavení překladače", err); return
        self._save_settings()
        src = SubtitleTranslateWorker.LANGUAGES.get(self.combo_src.currentText(), "auto") if not self.combo_src.currentText().startswith("Auto") else "auto"
        dst = SubtitleTranslateWorker.LANGUAGES.get(self.combo_dst.currentText(), "cs")
        self.btn_prev.setEnabled(False); self.prev_box.setVisible(True); self.prev_box.setPlainText("Překládám…")
        def job():
            w = SubtitleTranslateWorker([], src, dst, "", "", cfg)
            w.interval = 0; w.title = cfg.get("title") or _guess_title(path)
            raw = open(path, encoding="utf-8-sig", errors="replace").read()
            blocks = [b for b in w._parse_srt(raw) if re.search(r"\w", b[2])]
            start = min(len(blocks) // 5, 40)               # přeskoč úvodní titulky/reklamu
            sample = blocks[start:start + 8]
            if not sample: raise TranslateFatal("V souboru nejsou žádné titulky.")
            out = w._translate_batch([i + 1 for i in range(len(sample))], [b[2] for b in sample], [])
            lines = []
            for b, t in zip(sample, out):
                lines.append("▸ " + b[2].replace("\n", " ") + "\n✔ " + _rewrap(t).replace("\n", " ") + "\n")
            return "\n".join(lines)
        self._prev_thread = _FnThread(job)
        self._prev_thread.done.connect(self._on_preview_done)
        self._prev_thread.start()

    def _on_preview_done(self, ok, msg):
        self.btn_prev.setEnabled(True)
        self.prev_box.setPlainText(msg if ok else "❌ " + msg)

    def _on_test_done(self, ok, msg):
        self.btn_test.setEnabled(True)
        self.lbl_test.setText(("✅ Funguje: " if ok else "❌ ") + msg)

    # ── Soubory ──────────────────────────────────────────────────────────────
    @staticmethod
    def _srt_info(path):
        """Rychlý rozbor SRT: počet titulků, čas posledního, velikost."""
        try:
            txt = open(path, encoding="utf-8-sig", errors="replace").read()
            times = re.findall(r"-->\s*(\d+):(\d+):(\d+)", txt)
            last = int(times[-1][0]) * 3600 + int(times[-1][1]) * 60 + int(times[-1][2]) if times else 0
            return {"cues": len(times), "last": last, "size": os.path.getsize(path)}
        except OSError:
            return {}

    def _append_file(self, p):
        if p in self.files: return
        self.files.append(p)
        it = QListWidgetItem(Path(p).name); it.setToolTip(p)
        it.setData(INFO_ROLE, {"info": self._srt_info(p), "pix": None})
        self.file_list.addItem(it)

    def _add_files(self):
        paths, _ = _pick_open_files(
            self, "Vybrat SRT soubory", "",
            "Titulky (*.srt *.SRT);;Vše (*)")
        for p in paths: self._append_file(p)
        self.count_lbl.setText(f"{len(self.files)} souborů")

    def handle_drop(self, paths):
        for p in paths:
            if p.lower().endswith(".srt"): self._append_file(p)
        self.count_lbl.setText(f"{len(self.files)} souborů")

    def _add_from_dir(self):
        d = _pick_dir(self, "Složka se SRT soubory")
        if not d: return
        srts = sorted(str(f) for f in Path(d).rglob("*.srt"))
        for p in srts: self._append_file(p)
        self.count_lbl.setText(f"{len(self.files)} souborů")
        if not srts:
            QMessageBox.information(self, "Prázdná složka",
                "Ve složce nebyly nalezeny žádné SRT soubory.")

    def _clear(self):
        self.files.clear()
        self.file_list.clear()
        self.count_lbl.setText("0 souborů")

    # ── Překlad ──────────────────────────────────────────────────────────────
    def _start(self):
        if not self.files:
            QMessageBox.warning(self, "Žádné soubory",
                "Přidej alespoň jeden SRT soubor."); return

        # Zdroj
        src_text = self.combo_src.currentText()
        if src_text.startswith("Automaticky"):
            src_lang = "auto"
        else:
            src_lang = SubtitleTranslateWorker.LANGUAGES.get(src_text, "auto")

        # Cíl
        dst_text = self.combo_dst.currentText()
        dst_lang = SubtitleTranslateWorker.LANGUAGES.get(dst_text, "cs")

        if src_lang == dst_lang:
            QMessageBox.warning(self, "Stejný jazyk",
                "Zdrojový a cílový jazyk jsou stejné."); return

        cfg = self._engine_cfg()
        err = self._check_cfg(cfg)
        if err:
            QMessageBox.warning(self, "Nastavení překladače", err); return
        self._save_settings()

        # Výstupní složka
        out_dir = "" if self.chk_beside.isChecked() else self._get_outdir()
        suffix  = self.suffix_edit.text() or "_translated"

        self.log_box.clear()
        self.prog.setValue(0)
        self.prog.setMaximum(len(self.files))
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.log_box.append(f"Překlad {src_text} → {dst_text}  ({self.combo_engine.currentText()})")
        self.log_box.append(f"{len(self.files)} souborů\n")

        self.worker = SubtitleTranslateWorker(
            self.files, src_lang, dst_lang, out_dir, suffix, cfg)
        self.worker.cue_progress.connect(
            lambda d, n: self.prog_lbl.setText(f"{d}/{n} titulků"))
        self.worker.progress.connect(
            lambda cur, tot: (
                self.prog.setValue(cur),
                self.prog_lbl.setText(f"{cur}/{tot} souborů")
            ))
        self.worker.log.connect(self.log_box.append)
        self.worker.file_done.connect(self._on_file_done)
        self.worker.all_done.connect(self._on_done)
        self.worker.start()

    def _stop(self):
        if self.worker: self.worker.stop()
        self.btn_stop.setEnabled(False)
        self.log_box.append("⏹ Zastaveno uživatelem")

    def _on_file_done(self, path, ok):
        for i in range(self.file_list.count()):
            item = self.file_list.item(i)
            if item and item.toolTip() == path:
                item.setForeground(
                    QColor(C["success"] if ok else C["error"]))
                break

    def _on_done(self, ok, fail):
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.prog.setValue(self.prog.maximum())
        if ok or fail:
            QMessageBox.information(self, "Překlad dokončen",
                f"Přeloženo souborů: {ok}" + (f"\nSelhalo: {fail} (podrobnosti v logu)" if fail else "") +
                "\n\nPřeložené titulky jsou uložené vedle originálu.")
        self.prog_lbl.setText(f"Hotovo: {ok} přeloženo, {fail} selhalo")



# ══════════════════════════════════════════════════════════════════════════════
#  MODUL 7 – OŘEZ A SPOJENÍ VIDEA
# ══════════════════════════════════════════════════════════════════════════════

def parse_time(txt):
    """'90', '1:30', '1:02:03.5' → sekundy (nebo None)."""
    txt = (txt or "").strip().replace(",", ".")
    if not txt: return None
    try:
        parts = [float(x) for x in txt.split(":")]
    except ValueError:
        return None
    if len(parts) > 3: return None
    sec = 0.0
    for p in parts: sec = sec * 60 + p
    return sec

def fmt_ts(sec):
    sec = max(0.0, float(sec or 0))
    h = int(sec // 3600); m = int(sec % 3600 // 60); s = sec % 60
    return f"{h}:{m:02d}:{s:04.1f}"

def invert_segments(segs, duration):
    """Doplněk úseků v rozsahu 0..duration (pro režim „vystřihnout“)."""
    out, pos = [], 0.0
    for s, e in sorted(segs):
        if s - pos > 0.05: out.append((pos, s))
        pos = max(pos, e)
    if duration - pos > 0.05: out.append((pos, duration))
    return out

def _concat_quote(p):
    return p.replace("'", "'\\''")


class FrameAtWorker(QThread):
    done = pyqtSignal(int, str)
    def __init__(self, req_id, path, t, out):
        super().__init__(); self.req_id, self.path, self.t, self.out = req_id, path, t, out
    def run(self):
        try:
            subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-ss", f"{self.t:.3f}", "-i", self.path,
                            "-frames:v", "1", "-vf", "scale=960:-2", "-q:v", "3", self.out],
                           capture_output=True, timeout=30)
        except Exception:
            pass
        self.done.emit(self.req_id, self.out if os.path.exists(self.out) else "")


class FramePreview(QWidget):
    """Náhled snímku 16:9 se zaoblenými rohy."""
    def __init__(self):
        super().__init__()
        self.pix = None
        self.text = "Vyber video"
        self.setMinimumSize(420, 236)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    def hasHeightForWidth(self): return True
    def heightForWidth(self, w): return int(w * 9 / 16)
    def sizeHint(self): return QSize(640, 360)
    def set_pix(self, pix, text=""):
        self.pix = pix; self.text = text; self.update()
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width(); h = min(self.height(), int(w * 9 / 16)); w = int(h * 16 / 9)
        r = QRectF((self.width() - w) / 2, 0, w, h)
        clip = QPainterPath(); clip.addRoundedRect(r, 16, 16)
        p.setClipPath(clip)
        p.fillRect(r, QColor("#0b0d12"))
        if self.pix is not None and not self.pix.isNull():
            sc = self.pix.scaled(int(r.width()), int(r.height()), Qt.AspectRatioMode.KeepAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap(int(r.x() + (r.width() - sc.width()) / 2), int(r.y() + (r.height() - sc.height()) / 2), sc)
        else:
            p.setPen(QColor("#8a94a3")); f = QFont(self.font()); f.setPixelSize(15); p.setFont(f)
            p.drawText(r, int(Qt.AlignmentFlag.AlignCenter), self.text)
        p.setClipping(False)
        p.setPen(QPen(QColor(C["border"]), 1)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawRoundedRect(r, 16, 16)
        p.end()


class TrimJoinWorker(QThread):
    progress = pyqtSignal(float)
    log      = pyqtSignal(str)
    done     = pyqtSignal(bool, str)          # ok, výstupní soubor / chyba

    def __init__(self, task):
        super().__init__()
        self.task = task
        self._stop = False
        self._proc = None

    def stop(self):
        self._stop = True
        try:
            if self._proc: self._proc.terminate()
        except Exception: pass

    def _run(self, cmd, total, base=0.0, span=100.0):
        """Spustí ffmpeg, průběh čte z -progress. Vrací (ok, poslední chybové řádky)."""
        cmd = cmd[:1] + ["-nostdin", "-loglevel", "error", "-nostats", "-progress", "pipe:1"] + cmd[1:]
        self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      text=True, encoding="utf-8", errors="replace")
        tail = []
        for line in self._proc.stdout:
            line = line.strip()
            if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                try:
                    t = float(line.split("=")[1]) / 1_000_000.0
                    if total > 0: self.progress.emit(min(99.0, base + span * t / total))
                except ValueError: pass
            elif "=" not in line and line:
                tail.append(line); tail = tail[-6:]
        rc = self._proc.wait()
        return rc == 0, "\n".join(tail)

    def run(self):
        import tempfile
        t = self.task
        tmp = tempfile.mkdtemp(prefix="mf_trim_")
        try:
            if t["op"] == "trim": ok, msg = self._trim(t, tmp)
            else:                 ok, msg = self._join(t, tmp)
        except Exception as e:
            ok, msg = False, str(e)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        if self._stop: ok, msg = False, "Zastaveno uživatelem"
        if ok: self.progress.emit(100.0)
        self.done.emit(ok, msg)

    def _trim(self, t, tmp):
        src, segs, out, mode = t["src"], t["segments"], t["out"], t["mode"]
        total = sum(e - s for s, e in segs)
        ext = Path(out).suffix.lower()
        parts, done_len = [], 0.0
        for i, (s, e) in enumerate(segs):
            if self._stop: return False, "Zastaveno"
            dst = out if len(segs) == 1 else os.path.join(tmp, f"part{i:03d}{ext}")
            cmd = [FFMPEG, "-y", "-ss", f"{s:.3f}", "-i", src, "-t", f"{e - s:.3f}", "-map", "0:v:0", "-map", "0:a?"]
            if ext == ".mkv": cmd += ["-map", "0:s?"]
            if mode == "fast":
                cmd += ["-c", "copy", "-avoid_negative_ts", "make_zero"]
            else:
                cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(t.get("crf", 18)), "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "192k"]
                if ext == ".mkv": cmd += ["-c:s", "copy"]
            cmd.append(dst)
            self.log.emit(f"✂ úsek {i+1}/{len(segs)}: {fmt_ts(s)} → {fmt_ts(e)}")
            ok, err = self._run(cmd, e - s, 100.0 * done_len / total, 100.0 * (e - s) / total)
            if not ok: return False, err or "ffmpeg selhal"
            done_len += e - s; parts.append(dst)
        if len(parts) > 1:
            lst = os.path.join(tmp, "list.txt")
            with open(lst, "w", encoding="utf-8") as f:
                for p_ in parts: f.write(f"file '{_concat_quote(p_)}'\n")
            self.log.emit("🔗 spojuji úseky")
            ok, err = self._run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out], total)
            if not ok: return False, err or "spojení úseků selhalo"
        return True, out

    def _join(self, t, tmp):
        files, out, infos = t["files"], t["out"], t["infos"]
        total = sum((i.get("duration") or 0) for i in infos) or 1.0
        if t["copy"]:
            lst = os.path.join(tmp, "list.txt")
            with open(lst, "w", encoding="utf-8") as f:
                for p_ in files: f.write(f"file '{_concat_quote(p_)}'\n")
            self.log.emit("🔗 spojuji bez překódování")
            ok, err = self._run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", lst, "-map", "0:v", "-map", "0:a?",
                                 "-c", "copy", out], total)
            return (ok, out if ok else (err or "spojení selhalo"))
        first = infos[0]
        W = (first.get("w") or 1920) // 2 * 2; H = (first.get("h") or 1080) // 2 * 2
        fps = first.get("fps") or 30
        audio = all(i.get("acodec") for i in infos)
        cmd = [FFMPEG, "-y"]
        for p_ in files: cmd += ["-i", p_]
        fc = []
        for i in range(len(files)):
            fc.append(f"[{i}:v]scale={W}:{H}:force_original_aspect_ratio=decrease,"
                      f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps:.3f},format=yuv420p[v{i}]")
            if audio: fc.append(f"[{i}:a:0]aresample=48000,aformat=channel_layouts=stereo[a{i}]")
        seq = "".join(f"[v{i}]" + (f"[a{i}]" if audio else "") for i in range(len(files)))
        fc.append(f"{seq}concat=n={len(files)}:v=1:a={1 if audio else 0}[v]" + ("[a]" if audio else ""))
        cmd += ["-filter_complex", ";".join(fc), "-map", "[v]"]
        if audio: cmd += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(t.get("crf", 20)), out]
        self.log.emit(f"🔗 klipy se liší – překódovávám na {W}×{H} @ {fps:.2f} fps" + ("" if audio else " (bez zvuku – některý klip nemá audio)"))
        ok, err = self._run(cmd, total)
        return (ok, out if ok else (err or "spojení selhalo"))


class TrimJoinPage(QWidget):
    def __init__(self):
        super().__init__()
        self.src = None; self.info = None; self.worker = None
        self._req = 0; self._pending_t = 0.0; self._fw = []
        self._setup()

    # ── UI ────────────────────────────────────────────────────────────────────
    def _setup(self):
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        lay.addWidget(page_header("✂ Ořez a spojení", "Vystřihni část videa nebo spoj klipy  •  bez ztráty kvality, když to jde"))
        content = QWidget(); cl = QVBoxLayout(content); cl.setContentsMargins(32, 4, 32, 28); cl.setSpacing(14)
        self.tabs = QTabWidget(); self.tabs.setDocumentMode(True)
        self.tabs.addTab(self._build_trim(), "✂  Ořez")
        self.tabs.addTab(self._build_join(), "🔗  Spojení")
        self.tabs.setMinimumHeight(520)
        cl.addWidget(self.tabs)
        # společná spodní část
        self.outdir_widget, self._get_outdir, self._set_outdir = make_outdir_row(self, "trim")
        cl.addWidget(self.outdir_widget)
        self.prog = QProgressBar(); self.prog.setValue(0); cl.addWidget(self.prog)
        row = QHBoxLayout(); row.setSpacing(12)
        self.btn_start = QPushButton("▶  Zpracovat"); self.btn_start.setObjectName("primary")
        self.btn_start.clicked.connect(self._start)
        self.btn_stop = QPushButton("⏹ Zastavit"); self.btn_stop.setObjectName("danger"); self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(lambda: self.worker and self.worker.stop())
        row.addWidget(self.btn_start, 3); row.addWidget(self.btn_stop, 1)
        cl.addLayout(row)
        self.log_box = QTextEdit(); self.log_box.setReadOnly(True); self.log_box.setFixedHeight(110)
        cl.addWidget(self.log_box)
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setWidget(content)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sa.setFrameShape(QFrame.Shape.NoFrame)
        lay.addWidget(sa, 1)

    def _build_trim(self):
        w = QWidget(); root = QHBoxLayout(w); root.setContentsMargins(0, 8, 0, 0); root.setSpacing(24)
        left = QVBoxLayout(); left.setSpacing(12)
        self.preview = FramePreview(); left.addWidget(self.preview)
        self.slider = QSlider(Qt.Orientation.Horizontal); self.slider.setRange(0, 0)
        self.slider.valueChanged.connect(self._on_slider)
        left.addWidget(self.slider)
        self.pos_lbl = QLabel("0:00:00.0 / 0:00:00.0"); self.pos_lbl.setObjectName("muted")
        left.addWidget(self.pos_lbl)
        # začátek / konec
        grid = QGridLayout(); grid.setHorizontalSpacing(10); grid.setVerticalSpacing(10)
        self.ed_start = QLineEdit("0:00:00.0"); self.ed_end = QLineEdit("0:00:00.0")
        b1 = QPushButton("◀ Začátek sem"); b1.setToolTip("Nastaví začátek úseku na aktuální pozici posuvníku")
        b1.clicked.connect(lambda: self.ed_start.setText(fmt_ts(self.slider.value() / 1000)))
        b2 = QPushButton("Konec sem ▶"); b2.setToolTip("Nastaví konec úseku na aktuální pozici posuvníku")
        b2.clicked.connect(lambda: self.ed_end.setText(fmt_ts(self.slider.value() / 1000)))
        grid.addWidget(QLabel("Začátek"), 0, 0); grid.addWidget(self.ed_start, 0, 1); grid.addWidget(b1, 0, 2)
        grid.addWidget(QLabel("Konec"), 1, 0); grid.addWidget(self.ed_end, 1, 1); grid.addWidget(b2, 1, 2)
        grid.setColumnStretch(1, 1)
        left.addLayout(grid)
        left.addStretch()
        root.addLayout(left, 3)

        right = QVBoxLayout(); right.setSpacing(14)
        g_src = QGroupBox("Zdroj"); sl = QVBoxLayout(g_src)
        self.src_lbl = QLabel("Žádné video – přetáhni ho sem nebo klikni"); self.src_lbl.setWordWrap(True)
        btn = QPushButton("📂 Vybrat video…"); btn.clicked.connect(self._browse_trim)
        sl.addWidget(self.src_lbl); sl.addWidget(btn)
        right.addWidget(g_src)

        g_seg = QGroupBox("Úseky"); gl = QVBoxLayout(g_seg); gl.setSpacing(10)
        self.tbl = QTableWidget(0, 3); self.tbl.setHorizontalHeaderLabels(["Začátek", "Konec", "Délka"])
        self.tbl.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tbl.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tbl.setMinimumHeight(150)
        gl.addWidget(self.tbl)
        br = QHBoxLayout(); br.setSpacing(8)
        ba = QPushButton("➕ Přidat úsek"); ba.clicked.connect(self._add_seg)
        bd = QPushButton("🗑"); bd.setToolTip("Odebrat vybraný úsek"); bd.clicked.connect(self._del_seg)
        br.addWidget(ba, 3); br.addWidget(bd, 1); gl.addLayout(br)
        self.combo_keep = QComboBox()
        self.combo_keep.addItems(["Zachovat označené úseky", "Vystřihnout označené úseky (např. reklamy)"])
        gl.addWidget(self.combo_keep)
        right.addWidget(g_seg)

        g_mode = QGroupBox("Režim"); ml = QVBoxLayout(g_mode); ml.setSpacing(10)
        self.combo_mode = QComboBox()
        self.combo_mode.addItem("Rychle – bez překódování (bez ztráty, řez na klíčových snímcích)", "fast")
        self.combo_mode.addItem("Přesně – překódovat (H.264, na snímek přesné)", "exact")
        self.combo_mode.setToolTip("Rychlý režim je okamžitý a bez ztráty kvality, ale střih může být posunutý o pár sekund.\n"
                                   "Přesný režim video překóduje, trvá déle.")
        ml.addWidget(self.combo_mode)
        right.addWidget(g_mode)
        right.addStretch()
        root.addLayout(right, 2)
        return w

    def _build_join(self):
        w = QWidget(); root = QHBoxLayout(w); root.setContentsMargins(0, 8, 0, 0); root.setSpacing(24)
        left = QVBoxLayout(); left.setSpacing(12)
        self.join_list = DropList(VIDEO_EXTS, "video")
        self.join_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.join_list.placeholder = "Přetáhni klipy sem – spojí se v tomto pořadí"
        self.join_list.files_dropped.connect(self._add_join)
        self.join_list.info_ready.connect(lambda _p: self._join_status())
        self.join_list.setMinimumHeight(260)
        left.addWidget(self.join_list, 1)
        self.join_status = QLabel(""); self.join_status.setObjectName("badge"); self.join_status.setWordWrap(True)
        self.join_status.setVisible(False); left.addWidget(self.join_status)
        root.addLayout(left, 3)
        right = QVBoxLayout(); right.setSpacing(14)
        g = QGroupBox("Klipy"); gl = QVBoxLayout(g); gl.setSpacing(10)
        for text, fn in (("➕ Přidat klipy…", self._browse_join), ("▲ Nahoru", lambda: self._move(-1)),
                         ("▼ Dolů", lambda: self._move(1)), ("🗑 Odebrat vybrané", self._del_join),
                         ("Vymazat vše", lambda: (self.join_list.clear(), self._join_status()))):
            b = QPushButton(text); b.clicked.connect(fn); gl.addWidget(b)
        right.addWidget(g)
        g2 = QGroupBox("Výstup"); g2l = QVBoxLayout(g2); g2l.setSpacing(10)
        g2l.addWidget(QLabel("Název souboru:"))
        self.ed_join_name = QLineEdit("spojeno"); g2l.addWidget(self.ed_join_name)
        right.addWidget(g2)
        right.addStretch()
        root.addLayout(right, 2)
        return w

    # ── Ořez ──────────────────────────────────────────────────────────────────
    def _browse_trim(self):
        paths, _ = _pick_open_files(self, "Vybrat video", "", "Video (*.mp4 *.mkv *.avi *.mov *.wmv *.m4v *.flv *.ts *.webm);;Vše (*)")
        if paths: self._load_trim(paths[0])

    def _load_trim(self, path):
        self.src = path
        self.info = probe_media(path)
        d = self.info.get("duration") or 0
        self.src_lbl.setText(f"<b>{Path(path).name}</b><br><span style='color:{C['muted']}'>{media_meta_line(self.info, 'video')}</span>")
        self.slider.blockSignals(True); self.slider.setRange(0, int(d * 1000)); self.slider.setValue(0); self.slider.blockSignals(False)
        self.ed_start.setText(fmt_ts(0)); self.ed_end.setText(fmt_ts(d))
        self.tbl.setRowCount(0)
        self._on_slider(0)

    def _on_slider(self, v):
        d = (self.info or {}).get("duration") or 0
        self.pos_lbl.setText(f"{fmt_ts(v/1000)} / {fmt_ts(d)}")
        if not self.src or not FFMPEG: return
        self._pending_t = v / 1000
        if not hasattr(self, "_deb"):
            self._deb = QTimer(self); self._deb.setSingleShot(True); self._deb.timeout.connect(self._grab)
        self._deb.start(220)

    def _grab(self):
        self._req += 1
        out = str(_thumb_dir() / f"trim_{os.getpid()}_{self._req % 4}.jpg")
        w = FrameAtWorker(self._req, self.src, self._pending_t, out)
        w.done.connect(self._on_frame); self._fw.append(w)
        w.finished.connect(lambda w=w: self._fw.remove(w) if w in self._fw else None)
        w.start()

    def _on_frame(self, req, path):
        if req != self._req: return                       # zastaralý snímek
        pm = QPixmap(path) if path else None
        self.preview.set_pix(pm, "Náhled se nepodařilo načíst")

    def _add_seg(self):
        s, e = parse_time(self.ed_start.text()), parse_time(self.ed_end.text())
        d = (self.info or {}).get("duration") or 0
        if s is None or e is None or e <= s or (d and s >= d):
            QMessageBox.warning(self, "Neplatný úsek", "Konec musí být větší než začátek (formát h:mm:ss nebo sekundy)."); return
        e = min(e, d) if d else e
        r = self.tbl.rowCount(); self.tbl.insertRow(r)
        for c, txt in enumerate((fmt_ts(s), fmt_ts(e), fmt_ts(e - s))):
            it = QTableWidgetItem(txt); it.setData(Qt.ItemDataRole.UserRole, (s, e)); self.tbl.setItem(r, c, it)

    def _del_seg(self):
        rows = sorted({i.row() for i in self.tbl.selectedItems()}, reverse=True)
        for r in rows: self.tbl.removeRow(r)

    def _segments(self):
        segs = [self.tbl.item(r, 0).data(Qt.ItemDataRole.UserRole) for r in range(self.tbl.rowCount())]
        if not segs:
            s, e = parse_time(self.ed_start.text()), parse_time(self.ed_end.text())
            if s is None or e is None or e <= s: return None
            segs = [(s, e)]
        d = (self.info or {}).get("duration") or 0
        if self.combo_keep.currentIndex() == 1 and d:
            segs = invert_segments(segs, d)
        return segs

    # ── Spojení ───────────────────────────────────────────────────────────────
    def _browse_join(self):
        paths, _ = _pick_open_files(self, "Vybrat klipy", "", "Video (*.mp4 *.mkv *.avi *.mov *.wmv *.m4v *.flv *.ts *.webm);;Vše (*)")
        if paths: self._add_join(paths)

    def _add_join(self, paths):
        have = {self.join_list.item(i).toolTip() for i in range(self.join_list.count())}
        for p in paths:
            if p in have: continue
            it = QListWidgetItem(Path(p).name); it.setToolTip(p)
            data = self.join_list.infos.get(p)
            self.join_list.addItem(it)
        self.join_list.request_info(paths)
        self._join_status()

    def _del_join(self):
        for it in self.join_list.selectedItems(): self.join_list.takeItem(self.join_list.row(it))
        self._join_status()

    def _move(self, d):
        rows = sorted({self.join_list.row(i) for i in self.join_list.selectedItems()}, reverse=(d > 0))
        for r in rows:
            n = r + d
            if 0 <= n < self.join_list.count():
                it = self.join_list.takeItem(r); self.join_list.insertItem(n, it); it.setSelected(True)
        self._join_status()

    def _join_paths(self):
        return [self.join_list.item(i).toolTip() for i in range(self.join_list.count())]

    def _join_compat(self):
        paths = self._join_paths()
        infos = [self.join_list.infos.get(p) for p in paths]
        if not paths or any(i is None for i in infos): return None, infos
        key = lambda i: (i["vcodec"], i["w"], i["h"], round(i["fps"] or 0, 2), i["acodec"], i["sr"], i["ch"])
        return all(key(i) == key(infos[0]) for i in infos), infos

    def _join_status(self):
        n = self.join_list.count()
        if n < 2:
            self.join_status.setVisible(False); return
        ok, infos = self._join_compat()
        if ok is None: txt = "Načítám informace o klipech…"
        elif ok: txt = "✅ Klipy mají stejné parametry – spojí se okamžitě a bez ztráty kvality."
        else: txt = "ℹ Klipy se liší (rozlišení / kodek / fps) – spojí se s překódováním na parametry prvního klipu."
        tot = sum((i or {}).get("duration") or 0 for i in infos)
        self.join_status.setText(f"{txt}   Celková délka {fmt_dur(tot)}"); self.join_status.setVisible(True)

    # ── Společné ──────────────────────────────────────────────────────────────
    def handle_drop(self, paths):
        vids = [p for p in paths if Path(p).suffix.lower() in VIDEO_EXTS]
        if not vids: return
        if self.tabs.currentIndex() == 0: self._load_trim(vids[0])
        else: self._add_join(vids)

    def _out_dir(self, ref):
        d = self._get_outdir()
        return d if d else str(Path(ref).parent)

    def _start(self):
        if not FFMPEG:
            QMessageBox.critical(self, "ffmpeg chybí", "ffmpeg nebyl nalezen."); return
        if self.tabs.currentIndex() == 0:
            if not self.src:
                QMessageBox.warning(self, "Žádné video", "Nejdřív vyber video."); return
            segs = self._segments()
            if not segs:
                QMessageBox.warning(self, "Žádný úsek", "Nastav začátek a konec, nebo přidej úseky."); return
            mode = self.combo_mode.currentData()
            ext = Path(self.src).suffix.lower()
            if mode == "exact": ext = ".mkv" if ext == ".mkv" else ".mp4"
            out = self._unique(os.path.join(self._out_dir(self.src), f"{Path(self.src).stem}_orez{ext}"))
            task = {"op": "trim", "src": self.src, "segments": segs, "mode": mode, "out": out}
        else:
            paths = self._join_paths()
            if len(paths) < 2:
                QMessageBox.warning(self, "Málo klipů", "Přidej aspoň dva klipy."); return
            ok, infos = self._join_compat()
            if ok is None:
                QMessageBox.information(self, "Moment", "Informace o klipech se ještě načítají, zkus to za chvilku."); return
            ext = Path(paths[0]).suffix.lower() if ok else ".mp4"
            name = re.sub(r'[\\/:*?"<>|]', "_", self.ed_join_name.text().strip() or "spojeno")
            out = self._unique(os.path.join(self._out_dir(paths[0]), name + ext))
            task = {"op": "join", "files": paths, "infos": infos, "copy": bool(ok), "out": out}
        os.makedirs(os.path.dirname(out), exist_ok=True)
        self.log_box.clear(); self.prog.setValue(0)
        self.btn_start.setEnabled(False); self.btn_stop.setEnabled(True)
        self.worker = TrimJoinWorker(task)
        self.worker.progress.connect(lambda p: self.prog.setValue(int(p)))
        self.worker.log.connect(self.log_box.append)
        self.worker.done.connect(self._done)
        self.worker.start()

    @staticmethod
    def _unique(path):
        base, ext = os.path.splitext(path); n = 2
        while os.path.exists(path):
            path = f"{base}_{n}{ext}"; n += 1
        return path

    def _done(self, ok, msg):
        self.btn_start.setEnabled(True); self.btn_stop.setEnabled(False)
        if ok:
            self.log_box.append(f"✅ Hotovo: {msg}")
            QMessageBox.information(self, "Hotovo", f"Uloženo:\n{msg}")
        else:
            self.log_box.append(f"❌ {msg}")
            QMessageBox.warning(self, "Nepovedlo se", msg)


class MainWindow(QMainWindow):
    # ── Drag & drop kamkoli do okna: soubory jdou do aktuální stránky ──────────
    def _drop_target_ok(self):
        pg = self.stack.currentWidget()
        return bool(pg.findChildren(DropList)) or hasattr(pg, "handle_drop")

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and self._drop_target_ok():
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls() and self._drop_target_ok():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = expand_paths([u.toLocalFile() for u in e.mimeData().urls()])
        pg = self.stack.currentWidget()
        lists = pg.findChildren(DropList)
        if hasattr(pg, "handle_drop"):
            pg.handle_drop(paths)
        elif lists:
            lists[0].ingest(paths)
        e.acceptProposedAction()

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setWindowTitle(f"MediaForge v{APP_VERSION} – Media Toolkit")
        self.setMinimumSize(1100, 680)
        # Spusť maximalizované na 1080p
        screen = QApplication.primaryScreen().availableGeometry()
        if screen.width() >= 1920 and screen.height() >= 1080:
            self.resize(1920, 1080)
            self.move(screen.x(), screen.y())
        else:
            self.resize(screen.width(), screen.height())
            self.move(screen.x(), screen.y())
        self.showMaximized()
        self.setWindowIcon(get_app_icon())
        self._init_ui()
        QTimer.singleShot(200, self._check_ffmpeg)

    def _init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_lay = QHBoxLayout(central)
        main_lay.setContentsMargins(0, 0, 0, 0)
        main_lay.setSpacing(0)

        self.sidebar = Sidebar()
        self.sidebar.module_selected.connect(self._switch_page)
        self.sidebar.theme_changed.connect(self._apply_theme)
        main_lay.addWidget(self.sidebar)

        self.stack = QStackedWidget()
        self.pages = [VideoPage(), SubtitleBurnPage(), AudioPage(), MkvPage(), SubtitleTranslatePage(), TrimJoinPage()]
        for p in self.pages:
            self.stack.addWidget(p)
        polish_ui(self.stack)
        main_lay.addWidget(self.stack, 1)
        self.pages[3].translate_requested.connect(self._to_translate)

    def _to_translate(self, paths):
        """Titulky vytažené z MKV se rovnou přidají do stránky Překlad."""
        self.pages[4].handle_drop(paths)
        self.sidebar._select(4)

    def _switch_page(self, idx):
        self.stack.setCurrentIndex(idx)

    def _apply_theme(self, name: str):
        """Přepne téma za běhu – přebarví celou aplikaci."""
        set_theme(name)
        save_theme(name)
        QApplication.instance().setStyleSheet(build_stylesheet())
        self.sidebar.apply_theme()
        self.update()

    def _check_ffmpeg(self):
        ok = bool(FFMPEG)
        gpu_parts = []
        if "nvidia" in AVAIL_GPUS: gpu_parts.append("NVENC")
        if "amd"    in AVAIL_GPUS: gpu_parts.append("AMD VAAPI")
        if "intel"  in AVAIL_GPUS: gpu_parts.append("Intel VAAPI")
        gpu_info = ("GPU: " + ", ".join(gpu_parts)) if gpu_parts else "GPU: jen CPU"
        self.sidebar.set_ffmpeg(ok, gpu_info)
        if not ok:
            QMessageBox.warning(self, "ffmpeg nenalezen",
                "ffmpeg nebyl nalezen v PATH ani vedle aplikace.\n\n"
                "Instalace:\n"
                "  Ubuntu/Debian:  sudo apt install ffmpeg\n"
                "  Arch/Manjaro:   sudo pacman -S ffmpeg\n"
                "  Fedora:         sudo dnf install ffmpeg\n\n"
                "Pro ID3 modul:  pip install mutagen --break-system-packages")


def _install_excepthook():
    """V PyQt6 neošetřená výjimka ve slotu appku bez varování ukončí. Tady ji místo toho
    zapíšeme do logu a ukážeme dialog; aplikace běží dál."""
    import traceback
    log_path = os.path.join(os.path.expanduser("~"), ".mediaforge-error.log")

    def hook(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        try:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(time.strftime("[%Y-%m-%d %H:%M:%S] ") + text + "\n")
        except Exception:
            pass
        sys.stderr.write(text)
        try:
            if QApplication.instance() is not None:
                QMessageBox.critical(None, "Neočekávaná chyba",
                    f"{exc_type.__name__}: {exc}\n\nPodrobnosti jsou v souboru:\n{log_path}")
        except Exception:
            pass
    sys.excepthook = hook


def main():
    _install_excepthook()
    _force_light_native_dialogs()
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    set_theme(load_saved_theme())
    app.setStyleSheet(build_stylesheet())
    app.setApplicationName("MediaForge")
    app.setWindowIcon(get_app_icon())
    ensure_ffmpeg()
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
