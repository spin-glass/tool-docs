"""acceptance.py — 検収の記録（別のコンテキストの読み手の返事）を、今の版と比べる。スライド（1枚＝1単位）と解説動画
（1場面＝1単位）、設計書の図（1つの図＝1単位）で共有する。標準ライブラリのみ。

読み手は2人と、照合役が1人（.claude/agents/）:
  slide-reader    単位の文だけを読み、単体で通じるかを返す → <stem>.reader.md（判定: 通じる／…）。設計書の図では使わない
  slide-glance    単位の PNG だけを見て、言っていること・最初に目が行く所を返す → <stem>.glance.md
  takeaway-match  先に決めた「言いたいこと」と slide-glance の答えの文だけを比べる → match.reply.md（はい／一部／いいえ）
返事には単位の版（8桁）を写させ、直したあとの古い返事を見分ける。合否は返事の語から規則で決める（モデルに合否を選ばせない）。
"""
from __future__ import annotations

import hashlib
import json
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
    source: str = ""      # 直す前に戻すときに使うソース（枚の qmd・図の Mermaid）

    @property
    def picture_version(self) -> str:
        return self.glance_version or self.version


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


MATCH_RE = re.compile(r"^[^\w\n]*([\w.-]+)[ \t]*（[ \t]*版[ \t:：]*([0-9a-f]{8})[ \t]*）[ \t]*[:：][ \t]*\**(はい|一部|いいえ)\**[ \t]*[｜|]?[ \t]*(.*?)[ \t]*$", re.M)


def regressed(reply_dir: Path, name: str, label: str, stem: str, ver: str, source: str, checks: dict[str, bool]) -> list[str]:
    """確認の結果を版ごとに記録し、直す前の版で通っていた確認が今の版で通らなければ、WARNING の行を返す（直す前に戻す）。

    記録は <name>-history.json。直す前のソースは before/<stem>-<版>.txt に残すので、そのまま貼り戻せる。
    戻すかどうかは、この規則だけで決める（モデルに選ばせない）。"""
    path = reply_dir / f"{name}-history.json"
    try:
        log = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        log = {}
    runs = log.setdefault(stem, [])
    now = next((r for r in runs if r["version"] == ver), None)
    if now is None:
        now = {"version": ver, "checks": {}}
        runs.append(now)
    now["checks"].update(checks)
    reply_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(log, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if source:
        keep = reply_dir / "before" / f"{stem}-{ver}.txt"
        keep.parent.mkdir(exist_ok=True)
        keep.write_text(source, encoding="utf-8")
    i = runs.index(now)
    if i == 0:
        return []
    old = runs[i - 1]
    lost = [k for k, ok in checks.items() if not ok and old["checks"].get(k)]
    if not lost:
        return []
    kept = reply_dir / "before" / f"{stem}-{old['version']}.txt"
    where = f"直す前のソース: {kept}" if kept.is_file() else "git の前の版から戻す"
    return [f"WARNING 検収: {label} は、直す前の版（{old['version']}）で通っていた確認（{'・'.join(lost)}）が通らなくなった。直す前に戻す（{where}）"]


def match_version(takeaway: str, answer: str) -> str:
    """照合の版。言いたいことか読み手の答えのどちらかが変わると変わる。"""
    return version(takeaway.strip(), answer.strip())


def read_matches(path: Path) -> dict[tuple[str, str], tuple[str, str]]:
    """照合役の返事を読む：(単位の名前, 照合の版) → (はい／一部／いいえ, 理由)。同じ組が2つあれば後のもの。"""
    if not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8", errors="replace")
    return {(m[1], m[2]): (m[3], m[4]) for m in MATCH_RE.finditer(text)}


def match_of(u: Unit, glance: dict[str, str], matches: dict[tuple[str, str], tuple[str, str]]) -> tuple[str, str]:
    """照合の結果：(状態, 言葉)。状態は ok・ng・none（照合が無い）・self（作り手が書いた照合の「一致」だけがある）。

    照合役の返事があればそれだけを見る。無ければ、前の書き方（slide-glance の返事の後ろに作り手が足した
    `一言との照合: 一致／食い違い（…）`）を読む。"""
    answer = glance.get("この枚が言っていること", "")
    if u.takeaway:
        got = matches.get((u.stem, match_version(u.takeaway, answer)))
        if got:
            word = got[0] + (f"：{got[1]}" if got[1] else "")
            return ("ok" if got[0] == "はい" else "ng"), word
    old = glance.get("一言との照合", "")
    if old.startswith("一致"):
        return "self", old
    return ("ng", old) if old else ("none", "照合なし")


def write_match_request(units: list[Unit], reply_dir: Path, name: str = "match") -> tuple[Path, int]:
    """照合役に渡す文（<name>.md）を書く。言いたいことと、今の絵を見た読み手の答えがそろっていて、照合がまだのものだけ。
    (ファイル, 書いた数) を返す。0件なら前の依頼を消す。"""
    path, reply = reply_dir / f"{name}.md", reply_dir / f"{name}.reply.md"
    matches, items = read_matches(reply), []
    for u in units:
        g = read_reply(reply_dir / f"{u.stem}.glance.md")
        answer = g.get("この枚が言っていること", "")
        if not (u.takeaway and answer) or g.get("版") != u.picture_version:
            continue
        v = match_version(u.takeaway, answer)
        if (u.stem, v) not in matches:
            items.append(f"## {u.stem}（版 {v}）\n\n- 言いたいこと: {u.takeaway.strip()}\n- 読み手の答え: {answer}\n")
    if items:
        reply_dir.mkdir(parents=True, exist_ok=True)
        path.write_text("# 照合の依頼\n\n" + "\n".join(items), encoding="utf-8")
    else:
        path.unlink(missing_ok=True)
    return path, len(items)


def compare(units: list[Unit], reply_dir: Path, unit: str = "枚", stem_pattern: str = "slide-NN",
            picture: str = "PNG", texts: bool = True, match_name: str = "match") -> tuple[list[str], list[str]]:
    """返事を今の単位と比べる。(WARNING の行, 対照の行)。照合がまだの単位があれば、照合役に渡す <match_name>.md を書く。

    slide-reader の返事: 無い・版が違う（直したあと読み直していない）・判定が「通じる」でない単位（texts=False なら見ない）。
    slide-glance の返事: 無い・版が違う単位。言いたいこととの照合: 無い・「はい」でない単位。
    対照の行は、単位ごとの言いたいことと、絵だけを見た読み手の答えを並べる（報告に写す）。"""
    keys = (("reader", "reader-old", "reader-ng") if texts else ()) + ("glance", "glance-old", "match", "match-ng")
    miss: dict[str, list[str]] = {k: [] for k in keys}
    request, waiting = write_match_request(units, reply_dir, match_name)
    matches = read_matches(reply_dir / f"{match_name}.reply.md")
    pairs, own, back = [], [], []
    for u in units:
        if texts:
            r = read_reply(reply_dir / f"{u.stem}.reader.md")
            if not r:
                miss["reader"].append(u.label)
            elif r.get("版") != u.version:
                miss["reader-old"].append(u.label)
            elif r.get("判定", "").strip() != "通じる":
                miss["reader-ng"].append(f"{u.label}（{r.get('判定', '判定なし')}）")
        g = read_reply(reply_dir / f"{u.stem}.glance.md")
        state, word = match_of(u, g, matches) if g else ("none", "")
        if not g:
            miss["glance"].append(u.label)
        elif g.get("版") != u.picture_version:
            miss["glance-old"].append(u.label)
        elif state == "none":
            miss["match"].append(u.label)
        elif state == "ng":
            miss["match-ng"].append(f"{u.label}（{word}）")
        elif state == "self":
            own.append(u.label)
        if state in ("ok", "ng", "self") and g.get("版") == u.picture_version:
            back += regressed(reply_dir, match_name, u.label, u.stem, u.picture_version, u.source, {"照合": state != "ng"})
        if g:
            pairs.append(f"  {u.title} 一言「{u.takeaway or '（無い）'}」／{picture} だけの読み手「{g.get('この枚が言っていること', '?')}」"
                         f"（照合: {word or 'なし'}／目が行く所: {g.get('最初に目が行く所', '?')}／focus: {u.focus or '（無い）'}）")
    say = {
        "reader": f"slide-reader の返事が無い{unit}",
        "reader-old": f"slide-reader の返事が今の{unit}より古い（版が違う。直したあと読み直していない）{unit}",
        "reader-ng": f"slide-reader の判定が「通じる」でない{unit}（拾われた語を直して読み直す）",
        "glance": f"{picture} だけを見た読み手（slide-glance）の返事が無い{unit}",
        "glance-old": f"{picture} だけを見た読み手の返事が今の{unit}より古い{unit}",
        "match": f"言いたいことと読み手の答えの照合が無い{unit}（照合役 takeaway-match に {request} を渡す）",
        "match-ng": f"読み手の答えが言いたいことと食い違う{unit}（{unit}を1回だけ直して見せ直す。shared/rules.md「見る順番と、直す回数」）",
    }
    warns = [f"WARNING 検収: {say[k]}: {'・'.join(v[:12])}{'…' if len(v) > 12 else ''}" for k, v in miss.items() if v] + back
    stem = stem_pattern
    done_g = len(units) - len(miss["glance"]) - len(miss["glance-old"])
    done_r = f"slide-reader {len(units) - len(miss['reader']) - len(miss['reader-old'])}/{len(units)}{unit}、" if texts else ""
    save = f"{stem}.reader.md・{stem}.glance.md" if texts else f"{stem}.glance.md"
    lines = [f"検収の記録（{reply_dir}）: {done_r}{picture} の一言 {done_g}/{len(units)}{unit}。返事は {save} にそのまま保存する"]
    if waiting:
        lines.append(f"照合役 takeaway-match に渡す: {request}（{waiting}{unit}）。返事は {match_name}.reply.md の末尾に足す")
    if own:
        lines.append(f"作り手が書いた照合だけの{unit}（照合役は見ていない）: {'・'.join(own)}")
    return warns, [*lines, *pairs]
