"""figure_facts.py — 図の中身（語・数値・矢印の向き・関係・言い方の強さ）が本文と出典にあるかの照合。スライドと設計書で共有する。
標準ライブラリのみ。

流れ：図のソースから箱と矢印の一覧を機械で取り出す → 本文と並べた依頼（<name>-facts.md）を書く → サブエージェント
figure-facts が図ごとに OK か NG を返す → 返事（<name>-facts.reply.md）を今の図と本文の版で比べる。
箱と矢印を機械で一覧にするのは、図の要素を見落とさせないため（モデルに図を見て数えさせない）。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import acceptance

# 資料の種類ごとの決まり（依頼の先頭に書く）。設計書の図は原文と主張の表を描き直したもの、スライドの図はそれ自体が主な中身
RULES = {
    "design-doc": "図にだけある語・数値・つながりも NG（原文と主張の表に無いことは、図にも描かない）。",
    "slides": "図そのものが主な中身なので、図にだけある語とつながりは NG にしない。NG にするのは、図にだけある数値、本文と食い違う語・数値・つながり、"
              "逆の向き、見込みを断定で描いたもの。",
}
REPLY_RE = re.compile(r"^[^\w\n]*([\w.-]+)[ \t]*（[ \t]*版[ \t:：]*([0-9a-f]{8})[ \t]*）[ \t]*[:：][ \t]*\**(OK|NG)\**[ \t]*[｜|]?[ \t]*(.*?)[ \t]*$", re.M)


@dataclass
class Fig:
    label: str                  # 警告に出す名前（"図4"、"3枚目"）
    stem: str                   # 返事の名前（"doc-fig-04"、"slide-03"）
    png: Path
    kind: str                   # "Mermaid"・"D2"・"コード"
    code: str
    text: str                   # 照合の相手（同じ章・同じ枚の本文とノート・主張の表の行）
    boxes: list[str] = field(default_factory=list)
    arrows: list[str] = field(default_factory=list)

    @property
    def version(self) -> str:
        """図と、照合の相手の文の版。どちらかを直すと、照合もやり直しになる。"""
        return acceptance.version(self.code, self.text)


# ---- 箱と矢印の一覧 ---------------------------------------------------------
_ID = r"[^\W\d][\w]*(?:-\w+)*"
_SHAPE = (r'\[\[.*?\]\]|\[\(.*?\)\]|\(\[.*?\]\)|\(\(.*?\)\)|\{\{.*?\}\}|\["[^"]*"\]|\("[^"]*"\)|\{"[^"]*"\}|\[/.*?/\]'
          r"|\[[^\]]*\]|\([^)]*\)|\{[^}]*\}|>[^\]]*\]")
_NODE_RE = re.compile(rf"\s*({_ID})\s*({_SHAPE})?(?:\s*:::\s*[\w-]+)?")
_LINK_RE = re.compile(r"\s*(?P<back><)?(?:(?:--|==|-\.)\s*(?P<t1>[^-=.>|~\s][^>=|~]*?)\s*(?P<e1>(?:-{2,}|={2,}|\.+-)[>ox]?)"
                      r"|(?P<e2>~{3,}|(?:-\.+-|={2,}|-{2,})[>ox]?))(?:\s*\|\s*\"?(?P<t2>[^|\"]*)\"?\s*\|)?")
_SKIP = ("%%", "classDef", "class ", "style ", "linkStyle", "direction", "click ", "accTitle", "accDescr")


def clean_label(s: str) -> str:
    s = re.sub(r"<br\s*/?>|\\n", "／", s)
    return re.sub(r"<[^>]+>", "", s).strip().strip('"').strip("'").strip()


def _arrow(a: str, b: str, text: str, head: bool, tail: bool = False) -> str:
    mark = "↔" if head and tail else "→" if head else "←" if tail else "—（向き無し）"
    return f"「{a}」{mark}「{b}」" + (f"（文字「{text}」）" if text else "")


def mermaid_parts(body: str) -> tuple[list[str], list[str]]:
    """Mermaid の流れ図の（箱の語, 矢印）。流れ図でなければ空（ソースをそのまま渡す）。見えない線（~~~）は数えない。"""
    lines = [l.strip() for l in body.splitlines()]
    first = next((l for l in lines if l and not l.startswith("%%")), "")
    if not re.match(r"^(flowchart|graph)\b", first):
        return [], []
    label: dict[str, str] = {}
    links: list[tuple[str, str, str, bool, bool]] = []
    groups: list[str] = []
    for line in lines:
        if not line or line.startswith(_SKIP) or line == "end" or re.match(r"^(flowchart|graph)\b", line):
            continue
        m = re.match(rf"^subgraph\s+(?:({_ID})\s*)?(?:\[\"?(.*?)\"?\]|\"(.*?)\")?\s*(.*)$", line)
        if line.startswith("subgraph") and m:
            name = m[2] or m[3] or " ".join(x for x in (m[1], m[4]) if x)
            if m[1] and (m[2] or m[3]):
                label[m[1]] = clean_label(name)
            groups.append(clean_label(name))
            continue
        for stmt in line.split(";"):
            pos, prev, pending = 0, [], None
            while pos < len(stmt):
                now = []
                while True:
                    n = _NODE_RE.match(stmt, pos)
                    if not n:
                        break
                    if n[2] or n[1] not in label:
                        shape = n[2] or ""
                        label[n[1]] = clean_label(re.sub(r"^[\[({>/]+|[\])}/]+$", "", shape)) if shape else label.get(n[1], n[1])
                    now.append(n[1])
                    pos = n.end()
                    amp = re.match(r"\s*&", stmt[pos:])
                    if not amp:
                        break
                    pos += amp.end()
                if pending and now:
                    links += [(a, b, *pending) for a in prev for b in now]
                k = _LINK_RE.match(stmt, pos)
                if not now or not k:
                    break
                end = k["e1"] or k["e2"]
                pending = None if end.startswith("~") else (clean_label(k["t1"] or k["t2"] or ""), end[-1] in ">ox", bool(k["back"]))
                prev, pos = now, k.end()
    inside = [f"囲み「{g}」" for g in groups]
    boxes = [f"「{t}」" for i, t in label.items() if t not in groups]
    return boxes + inside, [_arrow(label[a], label[b], t, h, r) for a, b, t, h, r in links]


_D2_KEYS = re.compile(r"^(?:.*\.)?(direction|shape|style|class|classes|width|height|near|icon|link|tooltip|label|vars|grid-\w+|layout)\b[\w.-]*\s*:")


def d2_parts(src: str) -> tuple[list[str], list[str]]:
    """D2 の（箱の語, 矢印）。入れ物（`x: 名前 { … }`）の中の箱も数える。"""
    label: dict[str, str] = {}
    links: list[tuple[str, str, str, bool, bool]] = []
    stack: list[str] = []
    for raw in src.splitlines():
        s = re.sub(r"(?:^|\s)#.*$", "", raw).strip()
        if s.startswith("}"):
            if stack:
                stack.pop()
            continue
        if not s or _D2_KEYS.match(s):
            if s.endswith("{"):
                stack.append(stack[-1] if stack else "")
            continue
        opens = s.endswith("{")
        s = re.sub(r"\s*\{[^{}]*\}\s*$|\s*\{$", "", s)
        m = re.match(r'^((?:[^:"]|"[^"]*")+?)\s*:\s*(.*)$', s)
        lhs, text = (m[1], clean_label(m[2])) if m else (s, "")
        ends = re.split(r"\s*(<->|->|<-|--)\s*", lhs)
        prefix = (stack[-1] + ".") if stack and stack[-1] else ""
        ids = [prefix + e.strip().strip('"') for e in ends[::2] if e.strip()]
        for i in ids:
            label.setdefault(i, i.split(".")[-1])
        for k, op in enumerate(ends[1::2]):
            links.append((ids[k], ids[k + 1], text, op in ("->", "<->"), op in ("<-", "<->")))
        if len(ids) == 1:
            if text:
                label[ids[0]] = text
            if opens:
                stack.append(ids[0])
        elif opens:
            stack.append(stack[-1] if stack else "")
    return [f"「{t}」" for t in label.values()], [_arrow(label[a], label[b], t, h, r) for a, b, t, h, r in links]


# ---- 依頼と返事 -------------------------------------------------------------
def read_replies(path: Path) -> dict[tuple[str, str], tuple[str, str]]:
    """返事を読む：(図の名前, 版) → (OK／NG, 理由)。同じ組が2つあれば後のもの。"""
    if not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8", errors="replace")
    return {(m[1], m[2]): (m[3], m[4]) for m in REPLY_RE.finditer(text)}


def claim_lines(rows: dict[str, dict[str, str]], ids: list[str]) -> list[str]:
    """主張の表の行を、照合の相手の文にする。"""
    out = []
    for c in dict.fromkeys(ids):
        r = rows.get(c)
        if r:
            quote = f"（原文: {r['quote']}）" if r.get("quote") else ""
            out.append(f"主張の表 {c}（{r.get('status', '')}）: {r.get('claim', '')}{quote}{' ' + r['note'] if r.get('note') else ''}")
    return out


def request_text(figs: list[Fig], whole: Path, doc_type: str) -> str:
    out = ["# 図の中身と本文の照合の依頼", "", f"この資料の決まり: {RULES[doc_type]}", "",
           f"文書の全体（この依頼の本文に見当たらないときだけ開いて探す）: {whole}", ""]
    for f in figs:
        out += [f"## {f.stem}（版 {f.version}）", "", f"図の絵: {f.png}", ""]
        if f.boxes or f.arrows:
            out += ["箱: " + "、".join(f.boxes), "", "矢印:", *[f"- {a}" for a in f.arrows], ""]
        else:
            out += [f"図のソース（{f.kind}）:", "", "```", f.code.strip(), "```", ""]
        out += ["本文:", "", *[f"> {l}".rstrip() for l in f.text.strip().splitlines()], ""]
    return "\n".join(out)


def check(figs: list[Fig], reply_dir: Path, name: str, whole: Path, doc_type: str) -> tuple[list[str], list[str]]:
    """返事を今の図と本文に比べる。(WARNING の行, 並べる行)。まだの図があれば <name>-facts.md に依頼を書く。"""
    request, reply = reply_dir / f"{name}-facts.md", reply_dir / f"{name}-facts.reply.md"
    got = read_replies(reply)
    waiting = [f for f in figs if (f.stem, f.version) not in got]
    lines = [f"図の中身の照合: {len(figs) - len(waiting)}/{len(figs)}図"]
    if waiting:
        reply_dir.mkdir(parents=True, exist_ok=True)
        request.write_text(request_text(waiting, whole, doc_type), encoding="utf-8")
        lines.append(f"figure-facts に渡す: {request}（{len(waiting)}図）。返事は {reply.name} の末尾に足す")
    else:
        request.unlink(missing_ok=True)
    warns = []
    if waiting:
        warns.append(f"WARNING 照合: 中身を本文と照合していない図（facts-missing）: {'・'.join(f.label for f in waiting)}")
    for f in figs:
        word, why = got.get((f.stem, f.version), ("", ""))
        if word == "NG":
            warns.append(f"WARNING 照合: {f.label} の中身が本文と合わない（facts-ng）: {why or '理由なし'}。図か本文のどちらかを直す")
        elif word:
            lines.append(f"  {f.label}: OK")
    return warns, lines
