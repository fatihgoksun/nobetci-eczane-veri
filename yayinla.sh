#!/bin/zsh
# Türkiye'deki bir makinede çalıştırılır (GitHub'ın sunucularını e-Devlet kesiyor):
# 81 il çekilir, durum + JSON "data" dalına yazılır, GitHub Pages yayını "sadece yayınla" kipinde tetiklenir.
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
REPO=fatihgoksun/nobetci-eczane-veri
cd "$(dirname "$0")"

python3 build_data.py --all

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp -r cache "$tmp/cache"
cp -r public/v1 "$tmp/v1"
(
  cd "$tmp"
  git init -q -b data
  git add -A
  git commit -qm "veri $(date -u +%Y-%m-%dT%H:%MZ)"
  git push -qf "https://github.com/$REPO.git" data
)
gh workflow run -R "$REPO" "Nöbet verisi" -f cek=false
echo "yayın tetiklendi $(date)"
