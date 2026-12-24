#!/bin/bash
# ════════════════════════════════════════════════════════════════════════
#  MediaForge – build .rpm balíčku (Fedora/openSUSE/RHEL)
#  Vyžaduje: rpmbuild  (balíček "rpm-build" / "rpm")
#
#  Použití:  ./build_rpm.sh
#  Výstup:   mediaforge-2.5.1-1.noarch.rpm
# ════════════════════════════════════════════════════════════════════════
set -e

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
TOPDIR="$HERE/rpm_build/_topdir"

rm -rf "$TOPDIR"
mkdir -p "$TOPDIR"/{BUILD,RPMS,SOURCES,SPECS,SRPMS}

export SOURCE_ROOT="$ROOT"
rpmbuild --define "_topdir $TOPDIR" \
         --define "source_root $ROOT" \
         -bb "$HERE/rpm_build/mediaforge.spec"

OUT_RPM=$(find "$TOPDIR/RPMS" -name '*.rpm' | head -n1)
cp "$OUT_RPM" "$HERE/$(basename "$OUT_RPM")"
echo "Hotovo: $HERE/$(basename "$OUT_RPM")"
