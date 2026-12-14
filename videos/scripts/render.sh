#!/bin/sh
# 1本を mp4 に書き出す: npm run render -- <動画のフォルダ名 か 外のフォルダのパス> → <フォルダ>/out/<フォルダ名>.mp4
# 声（public/<フォルダ名>/narration.wav）が無ければ止める。先に npm run tts -- <同じ引数>。外のフォルダは先に npm run link。
set -eu
cd "$(dirname "$0")/.."
arg=${1:?"使い方: npm run render -- <動画のフォルダ名 か 外のフォルダのパス>"}
shift
if [ -d "$arg" ]; then dir=$(cd "$arg" && pwd); else dir="$PWD/$(basename "$arg")"; fi
id=$(basename "$dir")
[ -f "$dir/index.tsx" ] || { echo "動画のフォルダが無い: $dir" >&2; exit 2; }
[ -f "public/$id/narration.wav" ] || { echo "声が無い: videos/public/$id/narration.wav（npm run tts -- $arg）" >&2; exit 2; }
sh scripts/font.sh
mkdir -p "$dir/out"
exec npx remotion render src/index.ts "$id" "$dir/out/$id.mp4" "$@"
