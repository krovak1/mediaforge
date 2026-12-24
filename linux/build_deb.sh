#!/bin/bash
# ════════════════════════════════════════════════════════════════════════
#  MediaForge – build .deb balíčku (Debian/Ubuntu)
#
#  Instaluje se jako "raw" Python skript + systémové PyQt6/ffmpeg balíčky
#  (stejný přístup jako na Arch – vyhýbá se problémům s PyInstallerem na Linuxu).
#
#  Použití:  ./build_deb.sh
#  Výstup:   mediaforge_2.5.2_all.deb
# ════════════════════════════════════════════════════════════════════════
set -e

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
VERSION="2.5.2"
PKG="mediaforge"
BUILD="$HERE/pkgroot_deb"

rm -rf "$BUILD"
mkdir -p "$BUILD/DEBIAN"
mkdir -p "$BUILD/opt/mediaforge"
mkdir -p "$BUILD/usr/bin"
mkdir -p "$BUILD/usr/share/applications"
for s in 16 22 24 32 48 64 128 256 512; do
    mkdir -p "$BUILD/usr/share/icons/hicolor/${s}x${s}/apps"
done

# ── Program ────────────────────────────────────────────────────────────
cp "$ROOT/src/mediaforge.py" "$BUILD/opt/mediaforge/mediaforge.py"
cp "$ROOT/assets/icon.png"   "$BUILD/opt/mediaforge/icon.png"

cat > "$BUILD/usr/bin/mediaforge" <<'EOF'
#!/bin/sh
exec python3 /opt/mediaforge/mediaforge.py "$@"
EOF
chmod 755 "$BUILD/usr/bin/mediaforge"
chmod 644 "$BUILD/opt/mediaforge/mediaforge.py"

# ── Desktop soubor + ikony ───────────────────────────────────────────────
cp "$HERE/mediaforge.desktop" "$BUILD/usr/share/applications/mediaforge.desktop"
for s in 16 22 24 32 48 64 128 256 512; do
    cp "$ROOT/assets/icon_${s}.png" "$BUILD/usr/share/icons/hicolor/${s}x${s}/apps/mediaforge.png"
done

# ── DEBIAN/control ───────────────────────────────────────────────────────
cat > "$BUILD/DEBIAN/control" <<EOF
Package: $PKG
Version: $VERSION
Section: video
Priority: optional
Architecture: all
Depends: python3 (>= 3.10), python3-pyqt6, ffmpeg
Recommends: python3-mutagen
Maintainer: Marek Chromý <marek@example.com>
Homepage: https://example.com/mediaforge
Description: MediaForge – kompletní mediální nástroj
 Video converter s GPU akcelerací (VAAPI/NVENC), audio converter,
 hromadné vypalování titulků, extrakce titulků z MKV, ID3 tag fixer
 a přejmenovávač souborů – vše v jedné PyQt6 aplikaci.
EOF

cat > "$BUILD/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q /usr/share/icons/hicolor || true
fi
exit 0
EOF
chmod 755 "$BUILD/DEBIAN/postinst"

# ── Build ────────────────────────────────────────────────────────────────
OUT="$HERE/${PKG}_${VERSION}_all.deb"
dpkg-deb --build --root-owner-group "$BUILD" "$OUT"
echo "Hotovo: $OUT"
