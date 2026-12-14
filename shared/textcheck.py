"""textcheck.py — 文の語の検査。スライド（lint_slides.py）・設計書（check_doc.py）・解説動画の台本（check_script.py）で共有する。
標準ライブラリのみ。

辞書の正本は .claude/skills/slides/references/ng_words.md（```ng:<class> のフェンスに1行1正規表現）。そこへ利用者ごとの辞書
（既定は ~/.config/tool-slides/ng_words.md、環境変数 TOOL_SLIDES_NG_WORDS で替えられる）を足す。
利用者が「この語を使わない」と決めた語は、利用者ごとの辞書の ```ng:banned に1行足す（block になる）。

    import textcheck
    ng = textcheck.load_ng_words()
    for severity, rule, message in textcheck.check_line(textcheck.clean(行), ng): ...
"""
from __future__ import annotations

import os
import re
import unicodedata
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
NG_WORDS_FILE = REPO / ".claude" / "skills" / "slides" / "references" / "ng_words.md"
USER_NG_FILE = Path(os.environ.get("TOOL_SLIDES_NG_WORDS") or Path.home() / ".config" / "tool-slides" / "ng_words.md")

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

# 辞書のクラス → (重さ, 規則の名前, 何か)
WORD_CLASSES = (("banned", "block", "banned-word", "使わないと決めた語"),
                ("placeholder", "block", "placeholder", "未確定の記述"),
                ("tone", "warning", "tone", "上からの言い方"),
                ("buzzword", "warning", "buzzword", "中身のない語"),
                ("wording", "warning", "wording", "職場で使わない言い方"))
PHRASES = ((ASK_DECIDE_RE, "asks-decision", "読み手に決めさせる言い方"),
           (BACKREF_RE, "audience-unseen", "聞き手が見たか分からない資料への参照"),
           (COINED_RE, "coined-term", "作り手が付けた呼び名に見える語"))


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


def load_ng_words(path: Path | None = None, user: Path | None = None) -> dict[str, list[re.Pattern]]:
    """```ng:<class> フェンス内を1行1正規表現として読む。path を渡さなければ、正本の辞書に利用者ごとの辞書（user、既定は
    USER_NG_FILE）を足して返す。"""
    if path is None:
        classes = load_ng_words(NG_WORDS_FILE)
        for cls, pats in load_ng_words(user or USER_NG_FILE).items():
            classes.setdefault(cls, []).extend(pats)
        return classes
    classes: dict[str, list[re.Pattern]] = {}
    if not Path(path).exists():
        return classes
    current = None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        m = re.match(r"^```ng:(\w+)\s*$", line)
        if m:
            current = classes.setdefault(m.group(1), [])
            continue
        if current is not None and line.startswith("```"):
            current = None
            continue
        if current is not None:
            pat = line.strip()
            if pat and not pat.startswith("#"):
                current.append(re.compile(pat, re.I))
    return classes


def check_line(text: str, ng: dict[str, list[re.Pattern]]) -> list[tuple[str, str, str]]:
    """1行（clean 済み）の語の検査。(重さ, 規則, 文) の並び。見るのは、使わないと決めた語・未確定の記述・上からの言い方・
    中身のない語・職場で使わない言い方・読み手に決めさせる言い方・見たか分からない資料への参照・作り手が付けた呼び名。"""
    out = []
    for cls, sev, rule, what in WORD_CLASSES:
        for p in ng.get(cls, []):
            m = p.search(text)
            if m:
                out.append((sev, rule, f"{what} `{m.group(0)}`"))
    for rx, rule, what in PHRASES:
        m = rx.search(text)
        if m:
            out.append(("warning", rule, f"{what} `{m.group(0)}`"))
    return out


def hedges(text: str, ng: dict[str, list[re.Pattern]]) -> list[str]:
    """ヘッジ・言い訳語（辞書の ng:hedge）。"""
    return [m.group(0) for p in ng.get("hedge", []) for m in [p.search(text)] if m]
