"""stophook.py — Claude Code の Stop hook の共通の仕組み。スライドの lint（lint_slides.py --hook）と解説動画の台本の検査
（check_script.py --hook）で共有する。標準ライブラリのみ。

- session_paths: 変更のあるファイルのうち、このセッションが書き換えたもの（同じ作業ツリーの他のセッションを止めない）
- first_run: 同じ Stop で2回呼ばれたら2回目は何もしない（スキルの frontmatter とユーザー設定の両方に置いた場合）
- counter: 同じセッションで続けて止めた回数（上限を超えたら止めずに本人へ通知する。無限ループ防止）
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

# Bash でファイルを書き換えた印。読むだけ（cat・grep・sed -n・lint）のコマンドは数えない
WRITE_HINT = re.compile(
    r"open\([^)]*['\"][wa]b?['\"]|\.write\(|write_text|write_bytes|to_csv\(|savefig\("
    r"|\bsed\s+-i|\bperl\s+-\w*i|\btee\b|\b(?:cp|mv|rm)\s|\bgit\s+(?:checkout|restore)\b"
    r"|prepare\.py|render_check|quarto\s+render|tts\.py|npm\s+run\s+tts"
    r"|>>?\s*[\"']?[\w./$-]*\.(?:qmd|csv|py|json|md|ya?ml)\b"
)
EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")


def session_paths(transcript: Path, decks: list[Path]) -> list[Path] | None:
    """decks（デッキの qmd・台本の script.md など）のうち、このセッションが書き換えたもの。フォルダ単位で見る。会話の記録が読めなければ None（全部を見る）。

    同じ作業ツリーを複数のセッションが使うと、他のセッションが書きかけのデッキで、触っていないセッションが
    止められる。書き換えたセッションだけを止めるため、記録の tool_use から (1) Edit・Write の file_path がデッキのフォルダの下に
    ある、(2) Bash のコマンドがデッキのフォルダ名を含むかデッキのフォルダの中で動き、かつ書き換えの印
    （WRITE_HINT）がある、のどちらかがあれば、そのセッションが書き換えたとみなす。記録に tool_use が1つも読めないとき（記録の形が変わった
    など）も None を返す。取りこぼして止めないより、止めすぎる方を選ぶ。
    """
    try:
        text = transcript.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return None
    dirs = {p: p.parent.resolve() for p in decks}
    names = {d.name for d in dirs.values()}
    mine: set[Path] = set()
    seen = 0
    for line in text.splitlines():
        if '"tool_use"' not in line:
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        content = (d.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        uses = [c for c in content if isinstance(c, dict) and c.get("type") == "tool_use"]
        seen += len(uses)
        if not any(n in line for n in names):
            continue
        cwd = d.get("cwd") or ""
        for c in uses:
            inp = c.get("input") or {}
            for p, dd in dirs.items():
                if p in mine:
                    continue
                if c.get("name") in EDIT_TOOLS:
                    fp = inp.get("file_path") or inp.get("notebook_path") or ""
                    if fp and Path(fp).resolve().is_relative_to(dd):
                        mine.add(p)
                elif c.get("name") == "Bash":
                    cmd = str(inp.get("command") or "")
                    here = bool(cwd) and Path(cwd).resolve().is_relative_to(dd)
                    if (here or dd.name in cmd) and WRITE_HINT.search(cmd):
                        mine.add(p)
    if not seen:
        return None
    return sorted(mine)


def first_run(session: str, transcript: str, prefix: str = "lint_slides") -> bool:
    """同じ Stop で2回呼ばれたら2回目は何もしない（スキルの frontmatter とユーザー設定の両方に置いた場合）。

    鍵は会話の記録の大きさと更新時刻。Stop で止めて書き直せば記録が伸びるので、次の Stop はまた見る。
    """
    try:
        st = os.stat(transcript)
    except Exception:
        return True
    tag = re.sub(r"[^A-Za-z0-9_-]", "", session) or "default"
    tmp = Path(tempfile.gettempdir())
    mark = tmp / f"{prefix}_{tag}_{st.st_size}_{st.st_mtime_ns}.ran"
    try:
        os.close(os.open(mark, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except FileExistsError:
        return False
    except Exception:
        return True
    for old in tmp.glob(f"{prefix}_{tag}_*.ran"):
        if old != mark:
            old.unlink(missing_ok=True)
    return True


def counter(session: str, prefix: str = "lint_slides", reset: bool = False) -> int:
    """同じセッションで続けて止めた回数（reset で0に戻す）。"""
    f = Path(tempfile.gettempdir()) / f"{prefix}_{re.sub(r'[^A-Za-z0-9_-]', '', session) or 'default'}.count"
    if reset:
        f.unlink(missing_ok=True)
        return 0
    n = int(f.read_text()) + 1 if f.exists() else 1
    f.write_text(str(n))
    return n


def repo_root(start: Path) -> Path:
    try:
        r = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=start, capture_output=True, text=True, check=True)
        return Path(r.stdout.strip())
    except Exception:
        return start


def read_input() -> dict:
    """Stop hook に渡される JSON（cwd・session_id・transcript_path）。読めなければ空。"""
    import sys
    try:
        return json.load(sys.stdin)
    except Exception:
        return {}
