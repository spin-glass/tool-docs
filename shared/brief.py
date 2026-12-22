"""brief.py — 作る前に決める項目（前段）の検査。スライドのデッキ（<!-- audience: … --> のコメント）と解説動画の台本
（script.md の先頭の YAML）で共有する。標準ライブラリのみ。

前段の項目（意味はどちらも同じ）:
  audience  誰に（見たもの・ふだん使う語・関心）          action   見た・聞いたあとにしてほしいこと1つ
  minutes   持ち時間・長さ（分）                         status   ghost（骨子だけ。本文を書かない）／approved（骨子を本人が承認）
  decided-by 承認した人の原文と日付（本人「…」 YYYY-MM-DD） purpose  読み手・見る人が減らしたい手間、得たいもの
デッキと設計書には、任意で <!-- audience-scope: outside --> を書ける（聞き手が書き手のチームの外。書かなければ今までどおり）。
承認のあとで骨子を変えるときは、本人に承認を取り直して <!-- reapproved: 本人「…」 YYYY-MM-DD --> を書く（どちらも同じ）。
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

STATUSES = ("ghost", "approved")
AUDIENCE_SCOPES = {"outside": "書き手のチームの外"}
AUDIENCE_SCOPE_RE = re.compile(r"<!--\s*audience-scope\s*:\s*(.*?)\s*-->")
REAPPROVED_RE = re.compile(r"<!--\s*reapproved\s*:\s*(.*?)\s*-->", re.S)


def check(meta: dict[str, tuple[int, str]], required: tuple[str, ...], ng: dict[str, list[re.Pattern]],
          missing: str, minutes_integer: bool = True) -> list[tuple[str, int, str, str]]:
    """前段の項目を見る。meta は 項目 → (行番号, 値)。(重さ, 行, 規則, 文) の並び。

    missing は欠けた項目の文（{key} が項目名になる）。minutes_integer が偽なら、1.5 のような小数も許す（動画の長さ）。"""
    out: list[tuple[str, int, str, str]] = []
    for key in required:
        if key not in meta:
            out.append(("block", 1, "gate-missing", missing.format(key=key)))
    for key, (ln, v) in meta.items():
        if not v or any(p.search(v) for p in ng.get("placeholder", [])):
            out.append(("block", ln, "gate-missing", f"`{key}` が未確定: {v!r}。本人に確認してから書く"))
    if "minutes" in meta:
        ln, v = meta["minutes"]
        ok = v.isdigit() if minutes_integer else bool(re.fullmatch(r"\d+(?:\.\d+)?", v))
        if not ok:
            out.append(("block", ln, "gate-minutes", f"minutes が{'整数' if minutes_integer else '数'}でない: {v!r}"))
    if "status" in meta and meta["status"][1] not in STATUSES:
        out.append(("block", meta["status"][0], "gate-status", f"status は {'/'.join(STATUSES)} のどれか: {meta['status'][1]!r}"))
    return out


def audience_scope(text: str) -> str:
    """文書に書かれた audience-scope の値（無ければ空）。設計書（check_doc.py）が読む。"""
    m = AUDIENCE_SCOPE_RE.search(text)
    return m.group(1) if m else ""


def head_text(path: Path) -> str | None:
    """git の HEAD にある同じファイルの中身（承認済みの版・直した枚を見分けるため）。git の外か、まだ無ければ None。"""
    try:
        root = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=Path(path).resolve().parent,
                              capture_output=True, text=True, check=True).stdout.strip()
        rel = Path(path).resolve().relative_to(Path(root).resolve()).as_posix()
        r = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=root, capture_output=True, encoding="utf-8")
    except Exception:
        return None
    return r.stdout if r.returncode == 0 else None


def reapprovals(text: str) -> set[str]:
    """本人が承認し直した記録 <!-- reapproved: 本人「…」 YYYY-MM-DD -->（本人の原文と日付があるものだけ）。"""
    found = REAPPROVED_RE.findall(text)
    return {" ".join(v.split()) for v in found if "「" in v and re.search(r"\d{4}-\d{2}-\d{2}", v)}
