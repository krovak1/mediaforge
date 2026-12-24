#!/bin/bash
# Nahrání na GitHub + spuštění buildu (Release s exe, instalátorem, deb, rpm).
# Použití:  bash "nahraj na git.sh" [nazev-repa] [private|public]
# Funguje pro nové i už existující repo. Vyžaduje git a gh (gh auth login).
set -e
cd "$(dirname "${BASH_SOURCE[0]}")"

REPO="${1:-mediaforge}"
VIS="${2:-private}"
VER="$(grep -m1 '^APP_VERSION' src/mediaforge.py | cut -d'"' -f2 | tr ' ' '-')"
USER_GH="$(gh api user --jq .login)"

[ -d .git ] || git init -b main

if gh repo view "$USER_GH/$REPO" >/dev/null 2>&1; then
    # Repo už existuje: napojit a převzít jeho historii (soubory ve složce zůstanou)
    git remote get-url origin >/dev/null 2>&1 || git remote add origin "https://github.com/$USER_GH/$REPO.git"
    git fetch origin
    git reset origin/main -q 2>/dev/null || true
    git add .
    git commit -m "MediaForge $VER" || echo "(žádné nové změny k commitu)"
    git push -u origin main
else
    git add .
    git commit -m "MediaForge $VER" || echo "(žádné nové změny k commitu)"
    gh repo create "$REPO" "--$VIS" --source=. --remote=origin --push
fi

# Tag spustí GitHub Actions
git tag -f "v$VER"
git push -f origin "v$VER"

echo
echo "Hotovo. Průběh buildu:  gh run watch"
echo "Release po dokončení:   gh release view v$VER --web"
