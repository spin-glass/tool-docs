#!/usr/bin/env python3
"""決まりごとの効き目を数え、止める候補と強める候補を出す（shared/rulelog.py の記録と、決まりの台帳 shared/rules.md を読む）。

  python3 scripts/rule_report.py               # 候補だけ（無ければ1行）
  python3 scripts/rule_report.py --all         # 規則ごとの、出た文書・消えた文書・残った文書の数も出す

止める候補：10以上の文書で出て、3割を超える文書に残ったままの warning。値は仮（文の好みに近い warning は残ることが多いと見て、
解析の道具の目安の10%より緩くした）。強める候補：台帳の「元の指摘」に番号が2つ以上ある warning。
候補は案。止めるときは台帳の「決まりを止めるとき」、強めるときは「指摘を決まりにするとき」に従う。標準ライブラリのみ。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "shared"))
import rulelog  # noqa: E402
import textcheck  # noqa: E402

MIN_DOCS = 10
LEFT_SHARE = 0.3


def to_stop(stats: dict[tuple[str, str], dict[str, int]], min_docs: int = MIN_DOCS, share: float = LEFT_SHARE) -> list[str]:
    return [f"{rule}（{kind}）: {s['docs']}の文書で出て、{s['left']}に残ったまま（{s['left'] / s['docs']:.0%}）"
            for (kind, rule), s in sorted(stats.items(), key=lambda kv: -kv[1]["left"] / kv[1]["docs"])
            if s["docs"] >= min_docs and s["warning"] / s["docs"] > share]


def to_strengthen(rules: dict[str, dict]) -> list[str]:
    out = []
    for name, r in rules.items():
        refs = list(dict.fromkeys(re.findall(r"#\d+", r["origin"])))
        if r["active"] and r["severity"] == "warning" and len(refs) >= 2:
            out.append(f"{name}: 同じ趣旨の指摘が{len(refs)}回（{'・'.join(refs)}）。block にできるか、雛形で防げるかを見る")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--all", action="store_true", help="規則ごとの数も出す")
    ap.add_argument("--log", type=Path, help="記録のファイル（既定は端末の記録）")
    a = ap.parse_args(argv)
    rows = rulelog.read(a.log)
    stats = rulelog.summary(rows)
    docs = len({(r["type"], r["doc"]) for r in rows})
    if a.all:
        print("| 種類 | 規則 | 出た文書 | 消えた | 残った |\n|---|---|---|---|---|")
        for (kind, rule), s in sorted(stats.items(), key=lambda kv: (kv[0][0], -kv[1]["docs"])):
            print(f"| {kind} | {rule} | {s['docs']} | {s['gone']} | {s['left']} |")
    stop, strong = to_stop(stats), to_strengthen(textcheck.load_rules()[1])
    for title, items in (("止める・範囲を狭める候補", stop), ("強める候補", strong)):
        if items:
            print(f"{title}:")
            print("\n".join(f"- {x}" for x in items))
    if not stop and not strong:
        print(f"候補なし（記録した文書 {docs}・検査 {len(rows)}回。止める候補は{MIN_DOCS}以上の文書で出た規則だけを見る）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
