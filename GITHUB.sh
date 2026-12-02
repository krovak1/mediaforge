#!/bin/bash
# Založení repozitáře na GitHubu a spuštění buildu.
# Použití:  bash GITHUB.sh [nazev-repa] [private|public]
#
# Vyžaduje git a GitHub CLI (gh), přihlášené přes:  gh auth login
set -e
cd "$(dirname "${BASH_SOURCE[0]}")"

REPO="${1:-mediaforge}"
VIS="${2:-private}"

git init -b main
git add .
git commit -m "MediaForge 1.3"

gh repo create "$REPO" "--$VIS" --source=. --remote=origin --push

# Tag spustí GitHub Actions: postaví exe + instalátor + deb + rpm a vytvoří Release
git tag v1.3
git push origin v1.3

echo
echo "Hotovo. Průběh buildu:  gh run watch"
echo "Release po dokončení:   gh release view v1.3 --web"
