"""rulelog.py — 検査がどの規則を何件出したかを、端末の中だけに記録する。決まりを止める・強める候補を出すために使う
（scripts/rule_report.py）。標準ライブラリのみ。

残すもの：日時・文書の種類・文書のパスのハッシュ・規則ごとの件数（block と warning）だけ。文・題・ファイル名は残さない。
保存先：~/.local/state/tool-docs/rule_hits.jsonl（XDG_STATE_HOME があればその下）。環境変数 TOOL_DOCS_RULE_LOG で場所を変えられ、
off で記録しない。一時フォルダ・雛形・テスト用のファイルと、コミット済みで変更の無い文書は記録しない（作り終えた古い文書は直さないので、
数えると、あとから足した規則が「残ったまま」に見える）。記録に失敗しても検査は続ける。
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Iterable

MAX_BYTES = 5_000_000      # これを超えたら1つ前（.1）に回して新しく始める


def log_path() -> Path | None:
    env = os.environ.get("TOOL_DOCS_RULE_LOG", "")
    if env == "off":
        return None
    if env:
        return Path(env).expanduser()
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local/state")
    return Path(base) / "tool-docs/rule_hits.jsonl"


def _temporary(path: Path) -> bool:
    roots = {Path(tempfile.gettempdir()).resolve(), Path("/tmp").resolve(), Path("/var/tmp").resolve()}
    return any(path.is_relative_to(r) for r in roots)


def skip(path: Path) -> bool:
    """記録しない文書：一時フォルダ、`_` で始まるフォルダ（雛形）、このリポジトリの tests/。"""
    p = path.resolve()
    tests = Path(__file__).resolve().parent.parent / "tests"
    return _temporary(p) or p.is_relative_to(tests) or any(x.startswith("_") for x in p.parts)


def finished(path: Path) -> bool:
    """git にコミット済みで、変更が無い文書か。git の外の文書は False（作っている途中とみなす）。"""
    r = subprocess.run(["git", "-C", str(path.parent), "status", "--porcelain", "--ignored", "--", path.name],
                       capture_output=True, text=True, timeout=10)
    return r.returncode == 0 and not r.stdout.strip()


def record(doc_type: str, path: Path | None, found: Iterable[tuple[str, str]], key: str | None = None) -> None:
    """1回の検査の結果（(重さ, 規則) の並び）を1行足す。違反が0件の検査も残す（直ったことが分かるように）。
    key は、文書をパスで見分けられないとき（PR の題）に使う。"""
    try:
        out = log_path()
        if out is None or (os.environ.get("TOOL_DOCS_RULE_LOG") is None and "unittest" in sys.modules):
            return
        if key is None and (path is None or skip(path) or finished(path.resolve())):
            return
        ident = key if key is not None else str(path.resolve())
        counts: dict[str, Counter] = {"block": Counter(), "warning": Counter()}
        for sev, rule in found:
            if sev in counts:
                counts[sev][rule] += 1
        row = {"t": datetime.now().isoformat(timespec="minutes"), "type": doc_type,
               "doc": hashlib.sha256(ident.encode("utf-8")).hexdigest()[:12], **{k: dict(v) for k, v in counts.items()}}
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.exists() and out.stat().st_size > MAX_BYTES:
            out.replace(out.with_suffix(out.suffix + ".1"))
        with out.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:      # 記録は検査の付け足し。書けない端末でも、検査の結果と終了コードを変えない
        return


def read(path: Path | None = None) -> list[dict]:
    p = path or log_path()
    rows = []
    for f in ([p.with_suffix(p.suffix + ".1"), p] if p else []):
        if not f.is_file():
            continue
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                row = json.loads(line)
                row["doc"], row["type"], row["block"].items(), row["warning"].items()
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
            rows.append(row)
    return rows


def summary(rows: list[dict]) -> dict[tuple[str, str], dict[str, int]]:
    """(文書の種類, 規則) → {docs: 出た文書の数, gone: 最後の検査で消えていた数, left: 残っている数, warning: 最後に warning だった数}。"""
    seen: dict[tuple[str, str], set[str]] = {}
    last: dict[tuple[str, str], dict] = {}
    for r in rows:
        last[(r["type"], r["doc"])] = r
        for rule in {**r["block"], **r["warning"]}:
            seen.setdefault((r["type"], rule), set()).add(r["doc"])
    out = {}
    for (kind, rule), docs in seen.items():
        left = [d for d in docs if last[(kind, d)]["block"].get(rule) or last[(kind, d)]["warning"].get(rule)]
        out[(kind, rule)] = {"docs": len(docs), "gone": len(docs) - len(left), "left": len(left),
                             "warning": sum(bool(last[(kind, d)]["warning"].get(rule)) for d in left)}
    return out
