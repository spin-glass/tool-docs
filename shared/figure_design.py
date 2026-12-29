"""figure_design.py — 図のデザインのレビュー（作り手とは別の担当が、項目ごとに はい・いいえ で見る）。スライドと設計書で共有する。
標準ライブラリのみ。

流れ：図の絵の一覧の依頼（<name>-design.md）を書く → サブエージェント figure-design が図ごとに5項目を返す → 返事
（<name>-design.reply.md）を今の図の版で比べる。直すのは「印」と「位置」だけで、残りの3つは参考として並べる。
文字の重なりとはみ出しは機械の検査、本文と合うかは figure_facts.py が見るので、ここでは見ない。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import acceptance

ITEMS = {          # 名前 → (見本の表の名前, 「いいえ」なら直すか, 何を見るか)
    "印": ("mark", True, "図形・色・線の種類ごとに、何を表すかが図の中で分かる"),
    "位置": ("near", True, "数値と語が、指す図形のすぐ横にある"),
    "そろい": ("align", False, "比べる2つの位置・順番・大きさの基準がそろっている"),
    "色": ("color", False, "強調の色を1つの意味だけに使っている"),
    "飾り": ("decoration", False, "意味の無い飾りが無い"),
}
HEAD_RE = re.compile(r"^[^\w\n]*([\w.-]+)[ \t]*（[ \t]*版[ \t:：]*([0-9a-f]{8})[ \t]*）[ \t]*[:：][ \t]*(.+?)[ \t]*$", re.M)
ITEM_RE = re.compile(rf"({'|'.join(ITEMS)})\s*[=＝:：]\s*\**(はい|いいえ)\**\s*(?:（(.*?)）)?(?=\s*[／｜|]|\s*$)")


@dataclass
class Shot:
    label: str              # "図4"・"3枚目"
    stem: str
    version: str            # 絵の版（読み手の返事と同じもの）
    png: Path
    title: str = ""         # 絵に入っていない題（設計書の「図4 …」）
    source: str = ""        # 直す前に戻すときに使うソース


def read_replies(path: Path) -> dict[tuple[str, str], dict[str, tuple[str, str]]]:
    """返事を読む：(図の名前, 版) → {項目: (はい／いいえ, 理由と直し方)}。項目が5つそろっていない行は読まない。"""
    if not path.is_file():
        return {}
    out = {}
    for m in HEAD_RE.finditer(path.read_text(encoding="utf-8", errors="replace")):
        got = {k: (word, why or "") for k, word, why in ITEM_RE.findall(m[3])}
        if set(got) == set(ITEMS):
            out[(m[1], m[2])] = got
    return out


def must_fix(items: dict[str, tuple[str, str]]) -> list[str]:
    return [k for k, (_, fix, _) in ITEMS.items() if fix and items[k][0] == "いいえ"]


def request_text(shots: list[Shot]) -> str:
    out = ["# 図のデザインのレビューの依頼", ""]
    for s in shots:
        out += [f"## {s.stem}（版 {s.version}）", "", f"- 図の絵: {s.png}", *([f"- 絵の下に出る題: {s.title}"] if s.title else []), ""]
    return "\n".join(out)


def check(shots: list[Shot], reply_dir: Path, name: str) -> tuple[list[str], list[str]]:
    """返事を今の図と比べる。(WARNING の行, 並べる行)。まだの図があれば <name>-design.md に依頼を書く。"""
    request, reply = reply_dir / f"{name}-design.md", reply_dir / f"{name}-design.reply.md"
    got = read_replies(reply)
    waiting = [s for s in shots if (s.stem, s.version) not in got]
    lines = [f"図のデザインのレビュー: {len(shots) - len(waiting)}/{len(shots)}図"]
    warns = []
    if waiting:
        reply_dir.mkdir(parents=True, exist_ok=True)
        request.write_text(request_text(waiting), encoding="utf-8")
        lines.append(f"figure-design に渡す: {request}（{len(waiting)}図）。返事は {reply.name} の末尾に足す")
        warns.append(f"WARNING デザイン: レビューしていない図（design-missing）: {'・'.join(s.label for s in waiting)}")
    else:
        request.unlink(missing_ok=True)
    for s in shots:
        items = got.get((s.stem, s.version))
        if not items:
            continue
        bad = must_fix(items)
        for k in bad:
            warns.append(f"WARNING デザイン: {s.label} の「{ITEMS[k][2]}」が いいえ（design-ng）: {items[k][1] or '理由なし'}")
        note = [f"{k}（{items[k][1]}）" for k, (_, fix, _) in ITEMS.items() if not fix and items[k][0] == "いいえ"]
        lines.append(f"  {s.label}: {'直す' if bad else 'よい'}" + (f"／参考: {'、'.join(note)}" if note else ""))
        warns += acceptance.regressed(reply_dir, name, s.label, s.stem, s.version, s.source, {"デザイン": not bad})
    return warns, lines
