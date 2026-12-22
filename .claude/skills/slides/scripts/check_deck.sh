#!/usr/bin/env bash
# デッキの検査を1回で回す: （prepare.py）→ lint → 描画と全枚のスクショ（render_check.sh）。
# 使い方: check_deck.sh <deck> [--prepare] [--only N[,M...]] [--pdf] [--quick | --full]
#   <deck>     index.qmd を含むフォルダ、または .qmd のパス
#   --prepare  デッキのフォルダの prepare.py（一次データ → data/*.csv の集計）を先に走らせる。
#              一次データが変わったときだけ付ける。qmd は data/ を読むだけにしておく
#   --only/--pdf は render_check.sh にそのまま渡す。2つは一緒に使えない（lint の前に止める）。直した枚の確認は --only だけで回し、
#              PDF が要るときは --only を付けずに --pdf で全枚を描き直す（PDF は全枚の PNG からまとめて作る）
#   --quick    急ぎ（デッキの頭の <!-- pace: quick --> と同じ。書いてあれば付けなくてよい）: lint が止めるのは
#              placeholder・image-missing・banned-word だけ、描くのは git の HEAD から変わった枚だけ、検収の記録は見ない。
#              省いた検査を最後に出すので、報告に写す
#   --full     pace: quick のデッキでも、全部の検査と全枚の描画をする（急ぎが終わったら回す）
# lint に block があれば描画しない（修正してから回す）。描画のあと、検収の記録（slide-reader の返事・PNG だけを見た
# 読み手の返事。_check/standalone/）を今の枚と比べる。その前に slide-reader に渡す文（_check/standalone/slide-NN.md）を
# 今の qmd から書き出し直す（--quick では書き出さない）。終わったら _check/slide-*.png を全枚 Read で見る。
set -euo pipefail

HERE="$(cd -P "$(dirname "$0")" && pwd)"
REPO="$(cd -P "$HERE/../../../.." && pwd)"   # <repo>/.claude/skills/slides/scripts の4つ上
USAGE="usage: check_deck.sh <deck> [--prepare] [--only N[,M...]] [--pdf] [--quick | --full]"
PREPARE=0
PACE=""   # quick / full（空ならデッキの <!-- pace: --> に従う）
PASS=()   # render_check.sh に渡す引数
TARGET=""
while (($#)); do
  case "$1" in
    --prepare) PREPARE=1 ;;
    --only) PASS+=(--only "${2:?--only には枚の番号を渡す（例 --only 5,13）}"); shift ;;
    --only=*|--pdf) PASS+=("$1") ;;
    --quick) PACE=quick ;;
    --full) PACE=full ;;
    -*) echo "知らないオプション: $1"$'\n'"$USAGE" >&2; exit 1 ;;
    *) [[ -z "$TARGET" ]] || { echo "デッキは1つだけ渡す: $TARGET と $1"$'\n'"$USAGE" >&2; exit 1; }
       TARGET="$1" ;;
  esac
  shift
done
[[ -n "$TARGET" ]] || { echo "$USAGE" >&2; exit 1; }
ONLY_SET=0; PDF_SET=0
for a in ${PASS[@]+"${PASS[@]}"}; do [[ "$a" == --only* ]] && ONLY_SET=1; [[ "$a" == --pdf ]] && PDF_SET=1; done
if [[ "$ONLY_SET" == 1 && "$PDF_SET" == 1 ]]; then
  echo "--only と --pdf は一緒に使えない（PDF は全枚の PNG からまとめて作る）。" \
       "直した枚の確認は --only だけで回し、PDF が要るときは --only を付けずに: check_deck.sh $TARGET --pdf" >&2
  exit 1
fi
QMD="$TARGET"
[[ -d "$QMD" ]] && QMD="$QMD/index.qmd"
if [[ ! -f "$QMD" && -d "$TARGET" ]]; then   # index.qmd 以外の名前のデッキ（フォルダに .qmd が1つだけ）
  n="$(find "$TARGET" -maxdepth 1 -name '*.qmd' ! -name '_*' | wc -l | tr -d ' ')"   # mapfile は macOS の bash 3.2 に無い
  [[ "$n" == 1 ]] || { echo "フォルダに .qmd が ${n} 個ある。.qmd のパスで渡す" >&2; exit 1; }
  QMD="$(find "$TARGET" -maxdepth 1 -name '*.qmd' ! -name '_*')"
fi
[[ -f "$QMD" ]] || { echo "not found: $QMD" >&2; exit 1; }
DECK_DIR="$(cd "$(dirname "$QMD")" && pwd)"
T0=$SECONDS
if [[ -z "$PACE" ]] && grep -qE '<!--[[:space:]]*pace[[:space:]]*:[[:space:]]*quick[[:space:]]*-->' "$QMD"; then PACE=quick; fi

if [[ "$PREPARE" == 1 ]]; then
  [[ -f "$DECK_DIR/prepare.py" ]] || { echo "--prepare: $DECK_DIR/prepare.py が無い" >&2; exit 1; }
  # Python は render_check.sh と同じ順に探す: $SLIDES_PYTHON → プロジェクトの .venv → スキルのリポジトリの .venv
  PY="${SLIDES_PYTHON:-}"
  if [[ -z "$PY" || ! -x "$PY" ]]; then
    PY=""
    d="$DECK_DIR"
    while [[ "$d" != "/" ]]; do
      if [[ -f "$d/_quarto.yml" && -x "$d/.venv/bin/python" ]]; then PY="$d/.venv/bin/python"; break; fi
      d="$(dirname "$d")"
    done
    if [[ -z "$PY" && -x "$REPO/.venv/bin/python" ]]; then PY="$REPO/.venv/bin/python"; fi
  fi
  [[ -n "$PY" ]] || { echo ".venv がない: (cd $REPO && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt)" \
                       "／別の Python を使うなら SLIDES_PYTHON=/path/to/python" >&2; exit 1; }
  echo "== prepare.py（$PY）"
  (cd "$DECK_DIR" && "$PY" prepare.py)
  if git -C "$DECK_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    # 集計が変わった表を示す（空なら前と同じ）。新しく作られた表（未追跡）も出す
    git -C "$DECK_DIR" --no-pager diff --stat -- data/ || true
    git -C "$DECK_DIR" ls-files --others --exclude-standard -- data/ | sed 's/^/new  /' || true
  fi
fi

echo "== lint"
set +e
LINT_PACE=()
if [[ "$PACE" == quick ]]; then LINT_PACE=(--quick); elif [[ "$PACE" == full ]]; then LINT_PACE=(--full); fi
python3 "$HERE/lint_slides.py" ${LINT_PACE[@]+"${LINT_PACE[@]}"} "$QMD"
LINT=$?
set -e
if [[ "$LINT" != 0 ]]; then
  echo "lint に block がある。修正してから回す（描画はしていない）" >&2
  exit "$LINT"
fi

if [[ "$PACE" == quick ]]; then
  ONLY_GIVEN=0
  for a in ${PASS[@]+"${PASS[@]}"}; do [[ "$a" == --only* || "$a" == --pdf ]] && ONLY_GIVEN=1; done
  DRAWN="全枚"
  if [[ "$ONLY_GIVEN" == 0 ]]; then
    CHANGED="$(python3 "$HERE/lint_slides.py" --changed "$QMD" 2>/dev/null || true)"
    if [[ -n "$CHANGED" ]]; then PASS+=(--only "$CHANGED"); DRAWN="変わった枚（${CHANGED}）"; fi
  fi
  echo "== render_check（pace: quick。描くのは${DRAWN}）"
  "$HERE/render_check.sh" "$QMD" ${PASS[@]+"${PASS[@]}"}
  echo "== 完了（$((SECONDS - T0))秒）。描いた PNG を Read で見る"
  SKIPPED="quick で止めなかった lint の block、slide-reader の読み直し、PNG だけを見せた一言、doc-reviewer"
  if [[ "$DRAWN" != 全枚 ]]; then SKIPPED="${SKIPPED}、変わっていない枚の描画"; fi
  echo "省いた検査（報告に書く）: ${SKIPPED}。急ぎが終わったら check_deck.sh --full で回す"
  exit 0
fi

echo "== render_check"
"$HERE/render_check.sh" "$QMD" ${PASS[@]+"${PASS[@]}"}
echo "== 検収の記録"
# slide-reader に渡す _check/standalone/slide-NN.md を今の qmd から書き出し直す（--only でも全枚）。
# 直したあとに書き出し直さないと、slide-reader が直す前の文を読む。返事（.reader.md・.glance.md）は残る
python3 "$HERE/lint_slides.py" --standalone "$QMD" >/dev/null
echo "slide-reader に渡す文を今の qmd から書き出し直した（$(dirname "$QMD")/_check/standalone/slide-NN.md）"
python3 "$HERE/lint_slides.py" --accept "$QMD"
echo "== 完了（$((SECONDS - T0))秒）。_check/slide-*.png を全枚 Read で見る"
