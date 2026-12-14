#!/bin/sh
# 書体（Noto Sans JP の可変フォント）を public/fonts/ に置く。スライドと同じファイル（brand.py --font）。
# 描画のたびに Google Fonts から取りに行かない。public/ は作り直せるので git に入れない。
set -eu
cd "$(dirname "$0")/.."
dst=public/fonts/NotoSansJP.ttf
[ -s "$dst" ] && exit 0
mkdir -p public/fonts
src=$(python3 ../.claude/skills/slides/scripts/brand.py --font)
cp "$src" "$dst"
echo "書体: $src → videos/$dst" >&2
