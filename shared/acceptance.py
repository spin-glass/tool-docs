"""acceptance.py — 検収の記録（別のコンテキストの読み手の返事）を、今の版と比べる。スライド（1枚＝1単位）と解説動画
（1場面＝1単位）で共有する。標準ライブラリのみ。

読み手は2人（.claude/agents/）:
  slide-reader  単位の文だけを読み、単体で通じるかを返す → <stem>.reader.md（判定: 通じる／…）
  slide-glance  単位の PNG だけを見て、言っていること・最初に目が行く所・持ち帰る一言との照合を返す → <stem>.glance.md
返事には単位の版（8桁）を写させ、直したあとの古い返事を見分ける。
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

VERSION_RE = re.compile(r"版\s*[:：]?\s*([0-9a-f]{8})")
KEYS = ("判定", "この枚が言っていること", "最初に目が行く所", "一言との照合")


@dataclass
class Unit:
    label: str            # 警告の一覧に出す名前（"3"、"flow"）
    title: str            # 対照の行の頭（"3枚目"、"場面2 flow"）
    stem: str             # 返事のファイル名の頭（"slide-03"、"scene-02"）
    version: str          # version() で作った8桁
    takeaway: str | None  # 持ち帰る一言
    focus: str | None     # 目が行く所
    glance_version: str | None = None   # 絵の版（動画の場面は PNG の中身も入れる。無ければ version）


def version(*parts: str) -> str:
    """単位の版（中身から作る8桁）。"""
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()[:8]


def read_reply(path: Path) -> dict[str, str]:
    """返事のファイルを読む（無ければ空）。版・判定・言っていること・最初に目が行く所・一言との照合。"""
    if not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8", errors="replace")
    out = {}
    m = VERSION_RE.search(text)
    if m:
        out["版"] = m.group(1)
    for key in KEYS:
        m = re.search(rf"^\s*{key}\s*[:：]\s*(.+?)\s*$", text, re.M)
        if m:
            out[key] = m.group(1)
    return out


def write_texts(out_dir: Path, prefix: str, items: list[tuple[str, str]]) -> list[Path]:
    """読み手に渡す単位の文を1単位1ファイルに書く（<stem>.md）。前に書いた文は消し、返事（.reader.md・.glance.md）は残す。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    own = re.compile(rf"^{re.escape(prefix)}-\d+\.md$")
    for old in out_dir.glob(f"{prefix}-*.md"):
        if own.match(old.name):
            old.unlink()
    paths = []
    for stem, text in items:
        p = out_dir / f"{stem}.md"
        p.write_text(text, encoding="utf-8")
        paths.append(p)
    return paths


def compare(units: list[Unit], reply_dir: Path, unit: str = "枚", stem_pattern: str = "slide-NN",
            picture: str = "PNG") -> tuple[list[str], list[str]]:
    """返事を今の単位と比べる。(WARNING の行, 対照の行)。

    slide-reader の返事: 無い・版が違う（直したあと読み直していない）・判定が「通じる」でない単位。
    slide-glance の返事: 無い・版が違う・一言との照合が無いか「食い違い」の単位。
    対照の行は、単位ごとの持ち帰る一言と、絵だけを見た読み手の一言を並べる（報告に写す）。"""
    miss: dict[str, list[str]] = {k: [] for k in ("reader", "reader-old", "reader-ng", "glance", "glance-old", "glance-ng")}
    pairs = []
    for u in units:
        r = read_reply(reply_dir / f"{u.stem}.reader.md")
        if not r:
            miss["reader"].append(u.label)
        elif r.get("版") != u.version:
            miss["reader-old"].append(u.label)
        elif r.get("判定", "").strip() != "通じる":
            miss["reader-ng"].append(f"{u.label}（{r.get('判定', '判定なし')}）")
        g = read_reply(reply_dir / f"{u.stem}.glance.md")
        if not g:
            miss["glance"].append(u.label)
        elif g.get("版") != (u.glance_version or u.version):
            miss["glance-old"].append(u.label)
        elif not g.get("一言との照合", "").startswith("一致"):
            miss["glance-ng"].append(f"{u.label}（{g.get('一言との照合', '照合なし')}）")
        if g:
            pairs.append(f"  {u.title} 一言「{u.takeaway or '（無い）'}」／{picture} だけの読み手「{g.get('この枚が言っていること', '?')}」"
                         f"（目が行く所: {g.get('最初に目が行く所', '?')}／focus: {u.focus or '（無い）'}）")
    say = {
        "reader": f"slide-reader の返事が無い{unit}",
        "reader-old": f"slide-reader の返事が今の{unit}より古い（版が違う。直したあと読み直していない）{unit}",
        "reader-ng": f"slide-reader の判定が「通じる」でない{unit}（拾われた語を直して読み直す）",
        "glance": f"{picture} だけを見た読み手（slide-glance）の返事が無い{unit}",
        "glance-old": f"{picture} だけを見た読み手の返事が今の{unit}より古い{unit}",
        "glance-ng": f"持ち帰る一言との照合が無いか「食い違い」の{unit}（{unit}を直して見せ直す）",
    }
    warns = [f"WARNING 検収: {say[k]}: {'・'.join(v[:12])}{'…' if len(v) > 12 else ''}" for k, v in miss.items() if v]
    done_r = len(units) - len(miss["reader"]) - len(miss["reader-old"])
    done_g = len(units) - len(miss["glance"]) - len(miss["glance-old"])
    stem = stem_pattern
    head = (f"検収の記録（{reply_dir}）: slide-reader {done_r}/{len(units)}{unit}、{picture} の一言 {done_g}/{len(units)}{unit}。"
            f"返事は {stem}.reader.md・{stem}.glance.md にそのまま保存する")
    return warns, [head, *pairs]
