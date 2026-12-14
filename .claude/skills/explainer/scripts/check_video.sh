#!/bin/sh
# 解説動画の検収を1回で回す：台本の検査 → 型の検査 → 場面ごとのコマ（slide-glance に1枚ずつ見せる）→ 合図ごとのコマの一覧
# → 聞き取り（読み違い）→ 検収の記録の照合。
#   .claude/skills/explainer/scripts/check_video.sh videos/<id> [--no-asr]
# 出力は <フォルダ>/_check/（git に入れない）：scene-NN.png、standalone/scene-NN.md、cues.png、asr.md
set -eu
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../../../.." && pwd)
videos=$(cd "$repo/videos" && pwd -P)
dir=$(cd "${1:?使い方: check_video.sh videos/<id> [--no-asr]}" && pwd -P)
id=$(basename "$dir")
asr=1
[ "${2:-}" = "--no-asr" ] && asr=0
echo "tool-slides: $repo（$(git -C "$repo" rev-parse --short HEAD 2>/dev/null || echo '?')）"
case "$dir" in
  "$videos"/*) ;;
  *) grep -qF "\"$dir\"" "$videos/local.gen.ts" 2>/dev/null || { echo "リポジトリの外の動画は先に一覧に足す: (cd $videos && npm run link -- $dir)" >&2; exit 2; } ;;
esac

echo "== 台本の検査"
python3 "$here/check_script.py" "$dir" || { echo "block があるので止める。台本を直してからもう一度" >&2; exit 2; }

echo "== 型の検査"
(cd "$videos" && npx tsc --noEmit)

echo "== 場面ごとのコマ（_check/scene-NN.png。一言を言い終えたところ）"
shots=$(python3 "$here/check_script.py" --standalone "$dir")
sh "$videos/scripts/font.sh"
# shellcheck disable=SC2086
(cd "$videos" && node scripts/stills.mjs "$id" "$dir/_check" $shots)

echo "== 合図ごとのコマの一覧（_check/cues.png。合図の0.6秒後）"
cues=$(python3 -c 'import json,sys; t=json.load(open(sys.argv[1])); print(" ".join(f"{k}={round(v + 0.6, 3)}" for k, v in t["cues"].items()))' "$dir/timeline.json")
rm -rf "$dir/_check/cues"
if [ -n "$cues" ]; then
  # shellcheck disable=SC2086
  (cd "$videos" && node scripts/stills.mjs "$id" "$dir/_check/cues" $cues) > /dev/null
  files=""
  for c in $cues; do files="$files $dir/_check/cues/${c%%=*}.png"; done
  # shellcheck disable=SC2086
  uv run -q --no-project --with pillow python -I "$here/sheet.py" "$dir/_check/cues.png" $files
fi

echo "== 聞き取り（_check/asr.md）"
if [ "$asr" = 0 ]; then
  echo "飛ばした（--no-asr）。読み違いは確かめていない"
elif [ ! -f "$videos/public/$id/narration.wav" ]; then
  echo "飛ばした（声が無い。npm run tts -- $id）"
elif [ "$(uname -sm)" != "Darwin arm64" ]; then
  echo "飛ばした（mlx-whisper は Apple Silicon の Mac だけ）"
else
  uv run -q --no-project --python 3.12 --with mlx-whisper==0.4.3 python -I "$here/asr.py" "$dir" || echo "聞き取りが失敗した（上の出力）。読み違いは確かめていない"
fi

echo "== 検収の記録"
python3 "$here/check_script.py" --accept "$dir"
echo "次：_check/standalone/scene-NN.md を slide-reader に、_check/scene-NN.png を slide-glance に1つずつ渡し（上の版を添える）、"
echo "返事を _check/standalone/scene-NN.reader.md・scene-NN.glance.md に保存してから、もう一度 --accept で照合する"
