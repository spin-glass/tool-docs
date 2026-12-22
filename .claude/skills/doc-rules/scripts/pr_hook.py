#!/usr/bin/env python3
"""pr_hook.py — gh pr create・gh pr edit の前に PR Description を検査する PreToolUse フック。標準ライブラリのみ。

入力は標準入力の JSON（tool_name・tool_input.command・cwd・session_id）。
- Bash の `gh pr create`・`gh pr edit` でなければ何もしない（終了コード 0）。
- 題も本文も読めない形（--fill・--web・本文が標準入力・題だけの edit など）は止めない。
- 本文のファイルの相対パスは、同じコマンドの中の `cd <フォルダ> &&` のあとなら、そのフォルダから読む。
- block があれば終了コード 2 で止め、理由を標準エラーに書く（Claude に返る）。
- warning だけなら、同じ題と本文での1回目だけ止めて理由を返し、2回目は通す（直さない理由があるときに進めるように）。
- フック自身の失敗では止めない（何も出さずに終了コード 0）。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

GH_PR_RE = re.compile(r"(?:^|[\s;&|(])gh\s+pr\s+(create|edit)\b")
HEREDOC_RE = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n(.*?)\n[ \t]*\2\b", re.S)
STOP_TOKENS = {"&&", "||", ";", "|", "&"}
UNEXPANDED_RE = re.compile(r"\$\{?\w+\}?")
CD_RE = re.compile(r"(?:^|&&|;)\s*cd\s+(\"[^\"]+\"|'[^']+'|[^\s;&|]+)\s*(?=&&|;)")
SEEN_DIR = Path(tempfile.gettempdir()) / "doc-rules-pr-hook"


def heredoc(text: str) -> str | None:
    m = HEREDOC_RE.search(text)
    return m.group(3) if m else None


def working_dir(before: str, cwd: Path) -> Path:
    """gh の前に `cd <フォルダ> &&` があれば、そのフォルダ（本文のファイルの相対パスは、そこから読む）。"""
    for m in CD_RE.finditer(before):
        d = Path(m.group(1).strip("\"'")).expanduser()
        if not UNEXPANDED_RE.search(str(d)):
            cwd = d if d.is_absolute() else cwd / d
    return cwd


def parse(command: str, cwd: Path) -> tuple[str | None, str | None]:
    """コマンドから (題, 本文) を取り出す。読めないものは None。"""
    m = GH_PR_RE.search(command)
    if not m:
        return None, None
    cwd = working_dir(command[:m.start()], cwd)
    rest = command[m.end():]
    title = body = None
    try:
        tokens = shlex.split(rest, posix=True)
    except ValueError:
        tokens = None
    if tokens is None:                       # 引用符が閉じていない（ヒアドキュメントの中の ' など）。形だけで拾う
        t = re.search(r"(?:--title|-t)[ =]+(\"([^\"]*)\"|'([^']*)')", rest)
        title = (t.group(2) or t.group(3)) if t else None
        return title, heredoc(rest)
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok in STOP_TOKENS:
            break
        key, _, inline = tok.partition("=")
        val = inline if inline else (tokens[i + 1] if i + 1 < len(tokens) else None)
        step = 1 if inline else 2
        if key in ("--title", "-t"):
            title, i = val, i + step
        elif key in ("--body", "-b"):
            body, i = val, i + step
        elif key in ("--body-file", "-F"):
            if val and val != "-":
                p = Path(val).expanduser()
                p = p if p.is_absolute() else cwd / p
                body = p.read_text(encoding="utf-8", errors="replace") if p.is_file() else None
            i += step
        else:
            i += 1
    if body is not None and (body.lstrip().startswith("$(") or "<<" in body):
        # --body "$(cat <<'EOF' … EOF)"。本文に引用符があると単語の区切りがずれるので、元の文字列から取り直す
        body = heredoc(rest) or heredoc(body)
    if body is not None and UNEXPANDED_RE.fullmatch(body.strip()):         # --body "$BODY" は中身が分からない
        body = None
    if title is not None and (title.lstrip().startswith("$(") or UNEXPANDED_RE.fullmatch(title.strip())):
        title = None
    return title, body


def decide(data: dict) -> tuple[int, str]:
    """(終了コード, 標準エラーに書く文)。0 は通す、2 は止める。"""
    if data.get("tool_name") not in (None, "Bash"):
        return 0, ""
    command = (data.get("tool_input") or {}).get("command") or ""
    if not GH_PR_RE.search(command):
        return 0, ""
    cwd = Path(data.get("cwd") or ".")
    title, body = parse(command, cwd)
    if body is None:                         # 題だけの変更や、本文を読めない形は見ない
        return 0, ""
    import check_text
    import textcheck
    ng = textcheck.load_ng_words(doc_type="pr")
    found = check_text.check("pr", body, title, ng)
    if not found:
        return 0, ""
    lines = [f.fmt("PR") for f in found]
    blocks = sum(f.severity == "block" for f in found)
    check = HERE / "check_text.py"
    how = (f"本文をファイルに書いて直し、`python3 {check} --type pr --title \"題\" <本文のファイル>` で確認してから、"
           "`gh pr create --body-file <本文のファイル>` で作る。決まりは同じスキルの references/pr.md")
    if blocks:
        return 2, "PR Description の検査で block がある。直してからもう一度実行する。\n" + "\n".join(lines) + "\n" + how
    key = hashlib.sha1(f"{data.get('session_id', '')}\0{title}\0{body}".encode("utf-8")).hexdigest()
    seen = SEEN_DIR / key
    if seen.exists():
        return 0, ""
    SEEN_DIR.mkdir(parents=True, exist_ok=True)
    seen.write_text("", encoding="utf-8")
    return 2, ("PR Description の検査で warning がある。直してからもう一度実行する。"
               "直さない理由があるなら、同じコマンドをそのままもう一度実行すれば通る。\n" + "\n".join(lines) + "\n" + how)


def main() -> int:
    try:
        data = json.load(sys.stdin)
        code, message = decide(data if isinstance(data, dict) else {})
    except Exception as e:                   # フックの失敗で作業を止めない（DOC_RULES_HOOK_DEBUG=1 で理由を出す）
        if os.environ.get("DOC_RULES_HOOK_DEBUG"):
            print(f"pr_hook.py: {type(e).__name__}: {e}", file=sys.stderr)
        return 0
    if message:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
