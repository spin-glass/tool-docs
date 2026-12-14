#!/bin/sh
# 1本を mp4 に書き出す: npm run render -- <動画のフォルダ名>（例 2026-12-14-model-switch）→ <フォルダ>/out/<フォルダ名>.mp4
# 声（public/<フォルダ名>/narration.wav）が無ければ止める。先に npm run tts -- <フォルダ名>。
set -eu
cd "$(dirname "$0")/.."
id=${1:?"使い方: npm run render -- <動画のフォルダ名>"}
id=$(basename "$id")
shift
[ -f "$id/index.tsx" ] || { echo "動画のフォルダが無い: videos/$id" >&2; exit 2; }
[ -f "public/$id/narration.wav" ] || { echo "声が無い: videos/public/$id/narration.wav（npm run tts -- $id）" >&2; exit 2; }
sh scripts/font.sh
mkdir -p "$id/out"
exec npx remotion render src/index.ts "$id" "$id/out/$id.mp4" "$@"
