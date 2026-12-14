#!/usr/bin/env python3
"""デッキ（Quarto の index.qmd）のノートから、解説動画の台本 script.md の下書きを1回だけ作る。標準ライブラリのみ。

使い方:
  python3 script_from_deck.py decks/<name>/index.qmd videos/<id>          # videos/<id>/script.md に書く
  python3 script_from_deck.py decks/<name>/index.qmd videos/<id> --force  # 雛形でない script.md も上書きする

下書きの形（取り込んだあとは別物として直す。デッキと同期しない）:
  - 先頭：デッキの audience・action・purpose をそのまま写し、minutes は発表の長さなので [要確認] にする（動画の長さを本人と決める）。
    status は ghost（骨子の承認から）。source にデッキのパスと git の版を残す。
  - 場面：本編の1枚＝1場面（id は slideNN）。段の名前は章ラベル（無ければ見出し）、一言・目が行く所は枚の takeaway・focus、
    形は枚の型から（flow→流れ、number→数 など）。問いは見出しを添えた [要確認]（場面ごとに問いを本人と決める）。
  - 文：ノートを文に分け、（クリック）を外して、場面の中の <!-- --> に置く（承認の前に文を書かない決まりのため）。
    骨子の承認のあとで、コメントを外して `- id: 文` にし、画面を変える語に [語]{合図} を付ける。
比較用の動画では、ノートの12文に問い2文とまとめ2文を足した。デッキに問い・まとめの枚が無ければ、検査が question-missing・
recap-missing を出す。
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path[:0] = [str(REPO / ".claude/skills/slides/scripts"), str(REPO / "shared")]
import lint_slides as lint  # noqa: E402

SHAPES = {"flow": "流れ", "number": "数", "chart": "数（棒）", "cards": "並び", "table": "並び（表）", "pair": "前後",
          "outcome": "条件と結果", "timeline": "流れ（時間）", "direction": "向き", "roles": "並び（体制）",
          "architecture": "構成", "images": "絵", "text": "[要確認]"}
CLICK_RE = re.compile(r"[（(]\s*(?:クリック|click)\s*[）)]", re.I)
SENT_RE = re.compile(r"[^。！？!?]+[。！？!?]?")


def sentences(notes: list[tuple[int, str]]) -> list[str]:
    text = CLICK_RE.sub("", " ".join(t.strip() for _, t in notes))
    text = re.sub(r"\s+", "", text)
    return [m.group(0) for m in SENT_RE.finditer(text) if m.group(0).strip("。！？!? ")]


def deck_version(path: Path) -> str:
    try:
        return subprocess.run(["git", "log", "-1", "--format=%h", "--", path.name], cwd=path.parent,
                              capture_output=True, text=True, check=True).stdout.strip() or "未コミット"
    except Exception:
        return "git の外"


def draft(deck_path: Path) -> str:
    deck = lint.parse_deck(deck_path)
    meta = {k: v for k, (_, v) in deck.meta.items()}
    try:
        rel = deck_path.resolve().relative_to(REPO)
    except ValueError:
        rel = deck_path
    title = str(deck.front.get("title", "")).strip().strip("\"'")
    out = ["---"]
    if title:
        out.append(f"title: {title}")
    for key in ("audience", "action", "purpose"):
        out.append(f"{key}: {meta.get(key) or '[要確認]'}")
    out += [f"minutes: [要確認]（デッキは発表 {meta.get('minutes', '?')} 分。動画の長さを本人と決める）",
            "voice: ja-JP-NanamiNeural",
            "status: ghost",
            f"source: {rel} @ {deck_version(deck_path)} のノートから下書きを取り込んだ。以後はデッキと同期しない",
            "---", "",
            "<!-- 下書き（script_from_deck.py）。場面ごとに問い・形・一言を本人と決めて骨子の承認を取り、承認のあとで"
            " 各場面のコメントの文を `- id: 文` に直して、画面を変える語に [語]{合図} を付ける。"
            "発表用の枚をそのまま読み上げない（場面は作り直す）。 -->", ""]
    for s in deck.slides:
        if s.appendix or s.level != 2 or not lint.has_content(s):
            continue
        sid = f"slide{s.index:02d}"
        head = lint.strip_md(lint.INLINE_CODE_RE.sub("…", s.title))   # 見出しの中の `{python} …` は値が分からないので「…」
        label = s.kicker or head
        shape = ", ".join(SHAPES.get(t, t) for t in s.types) or "[要確認]"
        if s.kicker == "問い" or any("parts.question(" in c for _, c in s.cells):
            shape = "問い"
        elif s.kicker in ("まとめ", "結論"):
            shape = "まとめ"
        out += [f"## {sid}：{label}",
                f"問い: [要確認]（見出し「{head}」が答える問い）",
                f"形: {shape}",
                f"一言: {s.takeaway or '[要確認]'}",
                f"目が行く所: {s.focus or '[要確認]'}", ""]
        said = sentences(s.notes)
        if said:
            out.append(f"<!-- デッキのノート（{len(said)}文）。承認のあとで文に直す：")
            out += [f"- {sid.replace('slide', 's')}_{k}: {t}" for k, t in enumerate(said, 1)]
            out += ["-->", ""]
    return "\n".join(out).rstrip() + "\n"


def is_template(path: Path) -> bool:
    template = REPO / "videos/_template/script.md"
    return template.is_file() and path.read_text(encoding="utf-8") == template.read_text(encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("deck", type=Path)
    ap.add_argument("video", type=Path)
    ap.add_argument("--force", action="store_true", help="雛形でない script.md も上書きする")
    args = ap.parse_args()
    dst = args.video / "script.md" if args.video.suffix != ".md" else args.video
    if dst.exists() and not args.force and not is_template(dst):
        print(f"{dst} はもう書かれている（雛形と違う）。上書きするなら --force", file=sys.stderr)
        return 2
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(draft(args.deck), encoding="utf-8")
    print(f"{dst} に下書きを書いた。次：場面ごとの問い・形・一言を本人と決める（python3 {HERE / 'check_script.py'} {dst.parent}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
