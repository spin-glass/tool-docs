#!/bin/bash
# このリポジトリのスキルとエージェントを、ユーザーレベル（~/.claude/skills・~/.claude/agents）へリンクする。
# リンクなので、このリポジトリを更新すれば、どのプロジェクトからもそのまま新しい版が使われる。
# 何度走らせてもよい。同じ所を指すリンクはそのままにし、別のものがある名前は触らずに表示する。
#
#   scripts/link_skills.sh              # 全部のスキルとエージェント
#   scripts/link_skills.sh doc-rules    # 名前を指定（複数可）
#   scripts/link_skills.sh --list       # 今の状態を見るだけ（何も変えない）
#
# リンクの先は CLAUDE_HOME（既定は ~/.claude）。外すときは、そのリンクを rm する。
# 改名前（tool-slides）のフォルダを指すリンクと、tool-slides という名前のリンクは、最後に表示する（触らない）。
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="${CLAUDE_HOME:-$HOME/.claude}"
LIST=0
NAMES=()
for a in "$@"; do
  case "$a" in
    --list) LIST=1 ;;
    -h|--help) sed -n '2,12p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) NAMES+=("$a") ;;
  esac
done

wanted() {  # 名前を指定していなければ全部
  [ "${#NAMES[@]}" -eq 0 ] && return 0
  local n
  for n in "${NAMES[@]}"; do [ "$n" = "$1" ] && return 0; done
  return 1
}

# worktree から走らせると、消える場所へのリンクになる。本体の clone で走らせる
if [ "$LIST" -eq 0 ] && [ "$(git -C "$ROOT" rev-parse --git-dir 2>/dev/null)" != "$(git -C "$ROOT" rev-parse --git-common-dir 2>/dev/null)" ]; then
  if [ -z "${CLAUDE_HOME:-}" ]; then
    echo "ここは git の worktree（${ROOT}）。リンクは本体の clone で走らせて作る" >&2
    exit 1
  fi
fi

rc=0
link_one() {  # $1=リンクの元（このリポジトリの中） $2=リンクを置く所 $3=表示する名前
  local src="$1" dst="$2" name="$3"
  if [ -L "$dst" ] && [ "$(readlink "$dst")" = "$src" ]; then
    echo "そのまま  ${name}"
  elif [ -e "$dst" ] || [ -L "$dst" ]; then
    echo "別のものがある  ${name}（${dst}。触らない）"
    rc=1
  elif [ "$LIST" -eq 1 ]; then
    echo "未リンク  ${name}"
  else
    mkdir -p "$(dirname "$dst")" && ln -s "$src" "$dst" && echo "リンクした  ${name} → ${dst}"
  fi
}

for d in "$ROOT"/.claude/skills/*/; do
  name="$(basename "$d")"
  [ -f "$d/SKILL.md" ] || continue
  wanted "$name" || continue
  link_one "${d%/}" "$DEST/skills/$name" "skills/$name"
done
for f in "$ROOT"/.claude/agents/*.md; do
  [ -f "$f" ] || continue
  name="$(basename "$f" .md)"
  wanted "$name" || continue
  link_one "$f" "$DEST/agents/$name.md" "agents/$name"
done
# 改名前（tool-slides、2026-12-23 に改名）のリンクが残っていれば表示する。触らない
#   リンクの先が改名前のフォルダ（…/tool-slides/…）のもの、リンクの名前が tool-slides のもの
for dst in "$DEST"/skills/* "$DEST"/agents/*; do
  [ -L "$dst" ] || continue
  target="$(readlink "$dst")"
  name="$(basename "$dst" .md)"
  case "$target" in */tool-slides/*) ;; *) [ "$name" = "tool-slides" ] || continue ;; esac
  echo "改名前のリンク  $(basename "$(dirname "$dst")")/$(basename "$dst") → ${target}（触らない。rm \"${dst}\" のあと、もう一度走らせると今の場所へリンクされる）"
done
exit $rc
