"""textcheck.py — 文の語の検査。スライド（lint_slides.py）・設計書（check_doc.py）・解説動画の台本（check_script.py）・
そのほかの文（check_text.py、lint_slides.py --text）で共有する。標準ライブラリのみ。

どの規則がどの種類の文書に効くかは、決まりの台帳 shared/rules.md の表が正本（rules_for で読む）。
辞書の正本は .claude/skills/slides/references/ng_words.md（```ng:<class> のフェンスに1行1正規表現）。そこへ利用者ごとの辞書
（既定は ~/.config/tool-docs/ng_words.md、環境変数 TOOL_DOCS_NG_WORDS で替えられる）を足す。
新しい場所に無ければ、改名前の場所（~/.config/tool-slides/ng_words.md、TOOL_SLIDES_NG_WORDS）を読む（user_ng_file）。
利用者が「この語を使わない」と決めた語は、利用者ごとの辞書の ```ng:banned に1行足す（block になる）。
フェンスに文書の種類を書くと（```ng:banned pr）、その種類だけに効く。書かなければ、台帳でその規則が効く種類に効く。

    import textcheck
    ng = textcheck.load_ng_words(doc_type="text")
    for severity, rule, message in textcheck.check_line(textcheck.clean(行), ng, "text"): ...
"""
from __future__ import annotations

import os
import re
import unicodedata
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
NG_WORDS_FILE = REPO / ".claude" / "skills" / "slides" / "references" / "ng_words.md"


def user_ng_file() -> Path:
    """利用者ごとの辞書のパス。環境変数、~/.config の順に見て、どちらも新しい名前（tool-docs）を先にする。
    改名前の名前（tool-slides、2026-12-23 に改名）しか無い端末では、そのまま前のファイルを使う。どれも無ければ新しい場所。"""
    env = os.environ.get("TOOL_DOCS_NG_WORDS") or os.environ.get("TOOL_SLIDES_NG_WORDS")
    if env:
        return Path(env)
    new, old = (Path.home() / ".config" / name / "ng_words.md" for name in ("tool-docs", "tool-slides"))
    return old if old.is_file() and not new.is_file() else new


USER_NG_FILE = user_ng_file()
RULES_FILE = REPO / "shared" / "rules.md"          # 決まりの台帳（文書の種類 × 規則）
SCOPED = "@scoped"                                 # フェンスに種類を書いた語を入れておく所（ng["banned@scoped"]）
FENCE_RE = re.compile(r"^```ng:(\w+)(?:[ \t]+(\S.*?))?\s*$")

COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
QUOTE_RE = re.compile(r"「[^」]*」")
WORDING_HINT = "普通の言い方にする（照合する・確認する・通知する・保存先など。ng_words.md の (e)）"

# 読み手に決めさせる言い方。許すのは、頭に依頼者の言葉を残したときだけ（<!-- asks: decide（依頼者「…」） -->）
ASK_DECIDE_RE = re.compile(r"決めてください|選んでください|判断してください|ご判断|決めていただ|選んでいただ|判断いただ|"
                           r"どちらにするか|どれにするか|伺いたいこと")
# 聞き手が見たか分からない資料・経緯への参照
BACKREF_RE = re.compile(r"\d{1,2}[-/]\d{1,2}\s*の(?:見積|資料|案|一覧|データ|分)|先日の|前回の|先ほどの|この前の|以前お(?:見せ|送り|渡し)")
# 作り手が付けた呼び名の形（「P群」「後半組」「表B」「案A」）
COINED_RE = re.compile(r"(?<![A-Za-z])[A-Z]{1,2}(?:群|系|組)|(?:前半|後半)組|(?:表|案|群|パターン)\s?[A-Z](?![A-Za-z])")
# 資料の中身を説明する前置き（「この資料は〜を説明します」）。見出しと1行目の主張が同じ役目をするので書かない。
# 「この資料は営業が顧客に説明する際に使う」のように、ほかの資料を指す文は拾わない（言い切りの「する」は文の終わりだけ）
PREFACE_RE = re.compile(r"(?:この|本)(?:資料|スライド|デッキ|発表|報告)(?:は|では)、?[^。\n]{0,40}?"
                        r"(?:説明|紹介|報告|共有|整理|解説)(?:し(?:ます|ています)|いたします|する(?=[。\s]|$))")

# 辞書のクラス → (既定の重さ, 規則の名前, 何か)。重さと効く種類の正本は決まりの台帳（shared/rules.md）で、
# ここの重さが台帳と同じであることはテスト（tests/test_rule_cases.py）が見る
WORD_CLASSES = (("banned", "block", "banned-word", "使わないと決めた語"),
                ("placeholder", "block", "placeholder", "未確定の記述"),
                ("tone", "warning", "tone", "上からの言い方"),
                ("buzzword", "warning", "buzzword", "中身のない語"),
                ("wording", "warning", "wording", "職場で使わない言い方"))
PHRASES = ((ASK_DECIDE_RE, "asks-decision", "読み手に決めさせる言い方"),
           (BACKREF_RE, "audience-unseen", "聞き手が見たか分からない資料への参照"),
           (COINED_RE, "coined-term", "作り手が付けた呼び名に見える語"),
           (PREFACE_RE, "preface", "資料の中身を説明する前置き"))


def zen_len(s: str) -> float:
    """全角=1、半角=0.5 で数える（空白は数えない）。"""
    n = 0.0
    for ch in s:
        if ch.isspace():
            continue
        n += 1 if unicodedata.east_asian_width(ch) in ("F", "W", "A") else 0.5
    return n


def strip_md(s: str) -> str:
    """Markdown の記号を外して、見える文だけにする。"""
    s = COMMENT_RE.sub("", s)
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)(\{[^}]*\})?", "", s)       # 画像
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)               # リンク
    s = re.sub(r"\[([^\]]*)\]\{[^}]*\}", r"\1", s)               # span
    s = re.sub(r"\{[.#][^}]*\}", "", s)                          # 属性
    s = re.sub(r"<[^>]+>", "", s)                                 # HTML
    s = re.sub(r"^\s*([-*+]|\d+[.)])\s+", "", s)                  # 箇条記号
    s = re.sub(r"^\s*>\s?", "", s)                                # 引用
    s = re.sub(r"[*_`~]|\|", "", s)                               # 強調・表
    s = re.sub(r"^\s*:?-{3,}:?\s*$", "", s)                       # 表の区切り
    return s.strip()


def clean(raw: str) -> str:
    """検査にかける形：コメントと Markdown の記号を外し、「」の中（引用）を除く。"""
    return QUOTE_RE.sub("", strip_md(COMMENT_RE.sub("", raw)))


def load_ng_words(path: Path | None = None, user: Path | None = None,
                  doc_type: str | None = None) -> dict[str, list[re.Pattern]]:
    """```ng:<class> フェンス内を1行1正規表現として読む。path を渡さなければ、正本の辞書に利用者ごとの辞書（user、既定は
    USER_NG_FILE）を足して返す。

    フェンスに文書の種類を書いた語（```ng:banned pr,text。`*` は全部の種類）は、doc_type がその種類のときだけ読み、
    クラスの並びと「クラス＋SCOPED」の並びの両方に入れる（台帳でその規則が効かない種類でも、書いた語だけは効かせるため）。
    doc_type を渡さなければ、種類を書いたフェンスは `*` のものだけを読む。"""
    if path is None:
        classes = load_ng_words(NG_WORDS_FILE, doc_type=doc_type)
        for cls, pats in load_ng_words(user or USER_NG_FILE, doc_type=doc_type).items():
            classes.setdefault(cls, []).extend(pats)
        return classes
    classes: dict[str, list[re.Pattern]] = {}
    if not Path(path).exists():
        return classes
    current: list[list[re.Pattern]] | None = None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        m = FENCE_RE.match(line)
        if m:
            cls, scope = m.group(1), fence_scope(m.group(2))
            if scope is None:
                current = [classes.setdefault(cls, [])]
            elif "*" in scope or (doc_type is not None and doc_type in scope):
                current = [classes.setdefault(cls, []), classes.setdefault(cls + SCOPED, [])]
            else:
                current = []                      # この種類には効かない語。読み飛ばす
            continue
        if current is not None and line.startswith("```"):
            current = None
            continue
        if current is not None:
            pat = line.strip()
            if pat and not pat.startswith("#"):
                rx = re.compile(pat, re.I)
                for bucket in current:
                    bucket.append(rx)
    return classes


def fence_scope(text: str | None) -> set[str] | None:
    """フェンスの ```ng:<class> の後ろに書いた文書の種類（`pr,text` や `*`）。書いていなければ None。"""
    if not text or not text.strip():
        return None
    return {t for t in re.split(r"[,、\s]+", text.strip()) if t}


def fence_scopes(path: Path) -> list[tuple[int, str, set[str]]]:
    """辞書のファイルにある、種類を書いたフェンスの (行番号, クラス, 種類の集まり)。書き間違いを見つけるために使う。"""
    out = []
    if not Path(path).exists():
        return out
    for i, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        m = FENCE_RE.match(line)
        if m and fence_scope(m.group(2)) is not None:
            out.append((i, m.group(1), fence_scope(m.group(2))))
    return out


# ---- 決まりの台帳（shared/rules.md） ------------------------------------------
SEVERITIES = ("block", "warning")
_RULES_CACHE: dict[str, tuple[dict, dict]] = {}


def _tables(text: str) -> list[list[list[str]]]:
    """Markdown の表を、行ごとのセルの並びにして返す（区切りの行は除く）。"""
    tables, cur = [], []
    for line in text.splitlines():
        if line.lstrip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
                cur.append(cells)
        elif cur:
            tables.append(cur)
            cur = []
    if cur:
        tables.append(cur)
    return tables


def load_rules(path: Path | None = None) -> tuple[dict[str, dict[str, str]], dict[str, dict]]:
    """決まりの台帳を読む。(文書の種類, 規則) を返す。

    文書の種類: 種類 → {列の名前: 値}。規則: 規則の名前 → {"severity": 既定の重さ, "cells": {種類: セル}, "state": 状態,
    "origin": 元の指摘, "active": 状態が「有効」か}。"""
    path = Path(path or RULES_FILE)
    key = str(path)
    if key in _RULES_CACHE:
        return _RULES_CACHE[key]
    doc_types: dict[str, dict[str, str]] = {}
    rules: dict[str, dict] = {}
    for table in _tables(path.read_text(encoding="utf-8")):
        head, rows = table[0], table[1:]
        if head[0] == "種類":
            for r in rows:
                doc_types[r[0].strip("`")] = dict(zip(head[1:], r[1:]))
        elif head[0] == "規則":
            for r in rows:
                row = dict(zip(head, r))
                name = row["規則"].strip("`")
                rules[name] = {"severity": row["重さ"], "state": row["状態"], "origin": row.get("元の指摘", ""),
                               "active": row["状態"].startswith("有効"),
                               "cells": {k: v for k, v in row.items()
                                         if k not in ("規則", "何を見るか", "語の出どころ", "重さ", "元の指摘", "状態")}}
    for name, r in rules.items():
        if r["severity"] not in SEVERITIES:
            raise ValueError(f"{path}: 規則 {name} の重さは block か warning: {r['severity']!r}")
        for t in r["cells"]:
            if t not in doc_types:
                raise ValueError(f"{path}: 規則の表の列 {t!r} が、文書の種類の表に無い")
    _RULES_CACHE[key] = (doc_types, rules)
    return doc_types, rules


def rules_for(doc_type: str, path: Path | None = None) -> dict[str, str]:
    """その種類の文書に効く規則 → 重さ。台帳のセルが ○（既定の重さ）か block・warning のものだけ。
    「独自」（その種類の検査が自分の数え方で見る）と「—」（効かない）、状態が「止めた」の規則は入らない。"""
    doc_types, rules = load_rules(path)
    if doc_type not in doc_types:
        raise ValueError(f"文書の種類 {doc_type!r} が台帳（{path or RULES_FILE}）に無い。あるのは: {'、'.join(doc_types)}")
    out = {}
    for name, r in rules.items():
        cell = r["cells"].get(doc_type, "—")
        if not r["active"]:
            continue
        if cell.startswith("○"):
            out[name] = r["severity"]
        elif cell.split("（")[0].strip() in SEVERITIES:
            out[name] = cell.split("（")[0].strip()
    return out


def default_severity(rule: str, path: Path | None = None) -> str | None:
    """規則の既定の重さ（台帳の「重さ」の列）。止めた規則と、台帳に無い規則は None。"""
    r = load_rules(path)[1].get(rule)
    return r["severity"] if r and r["active"] else None


def check_line(text: str, ng: dict[str, list[re.Pattern]], doc_type: str = "text") -> list[tuple[str, str, str]]:
    """1行（clean 済み）の語の検査。(重さ, 規則, 文) の並び。どの規則をどの重さで見るかは、決まりの台帳（shared/rules.md）の
    doc_type の列で決まる。台帳でその種類に効かない規則でも、辞書のフェンスにその種類を書いた語（ng の「クラス＋SCOPED」）は
    既定の重さで見る。"""
    active = rules_for(doc_type)
    out = []
    for cls, _, rule, what in WORD_CLASSES:
        sev = active.get(rule)
        pats = ng.get(cls, []) if sev else ng.get(cls + SCOPED, [])
        sev = sev or default_severity(rule)
        if not sev:
            continue
        for p in pats:
            m = p.search(text)
            if m:
                out.append((sev, rule, f"{what} `{m.group(0)}`"))
    for rx, rule, what in PHRASES:
        sev = active.get(rule)
        if not sev:
            continue
        m = rx.search(text)
        if m:
            out.append((sev, rule, f"{what} `{m.group(0)}`"))
    return out


def hedges(text: str, ng: dict[str, list[re.Pattern]]) -> list[str]:
    """ヘッジ・言い訳語（辞書の ng:hedge）。"""
    return [m.group(0) for p in ng.get("hedge", []) for m in [p.search(text)] if m]
