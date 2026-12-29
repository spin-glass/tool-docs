#!/usr/bin/env python3
"""check_text.py — スライド・設計書・解説動画のほかの文書の検査。標準ライブラリのみ。

  python3 check_text.py --type pr --title "題" body.md   # PR Description（題と本文）
  python3 check_text.py --type pr -                       # 本文を標準入力から
  python3 check_text.py notes.md                          # そのほかの文（語の検査だけ。lint_slides.py --text と同じ）

どの言葉の規則をどの重さで見るかは、決まりの台帳（shared/rules.md）の、その種類の列で決まる。
PR Description では、形も見る（決まりは references/pr.md）。
  block:   本文が空（pr-empty）、利用者の辞書に pr か * と書いた語（banned-word）
  warning: 職場で使わない言い方（wording）、未確定の記述（placeholder）、見出しだけで中身の無い節（pr-empty-section）、
           確認したことの記述が無い（pr-verify）、中身の無い題（pr-title-vague）
コードの囲みとインラインコード・URL・HTML のコメントは、語の検査から外す。終了コードは block があれば 2、無ければ 0。
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

# 共有する仕組み（<repo>/shared/）。スキルはコピーせず、リポジトリへのリンクで入れる
_SHARED = Path(__file__).resolve().parents[4] / "shared"
if not (_SHARED / "textcheck.py").is_file():
    sys.exit(f"shared/ が見つからない: {_SHARED}（スキルはコピーせず、リポジトリへのリンクで入れる）")
sys.path.insert(0, str(_SHARED))
import rulelog  # noqa: E402
import textcheck  # noqa: E402

TITLE_LINE = 0          # 題の指摘は 0 行目として持つ（出力では「題」と書く）
HINTS = {"wording": textcheck.WORDING_HINT,
         "placeholder": "決まっていなければ本文から外すか、分かっていることだけを書く",
         "banned-word": "別の語で言う（利用者の辞書で、この種類の文書に使わないと決めた語）"}
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
HEADING_RE = re.compile(r"^(#{1,6})\s+\S")
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
URL_RE = re.compile(r"https?://\S+")
VERIFY_RE = re.compile(r"確認|テスト|検証|動作|試し|再現|test|verif|checked|\bQA\b", re.I)
PREFIX_RE = re.compile(r"^\s*(?:\[[^\]]*\]\s*)?(?:[A-Za-z][\w./-]*(?:\([^)]*\))?!?[:：]\s*)?")
VAGUE_TITLES = {"修正", "更新", "対応", "変更", "追加", "調整", "微修正", "バグ修正", "リファクタリング", "リファクタ",
                "fix", "fixes", "update", "updates", "wip", "changes", "misc", "refactor", "cleanup", "bugfix", "fix bug"}


@dataclass
class Finding:
    severity: str   # block / warning
    line: int       # 本文の行（題は TITLE_LINE）
    rule: str
    message: str

    def fmt(self, path: str) -> str:
        where = f"{path}:題" if self.line == TITLE_LINE else f"{path}:{self.line}"
        return f"{self.severity.upper():7} {where} {self.rule}: {self.message}"


def prose_lines(text: str) -> list[tuple[int, str]]:
    """本文のうち、語の検査にかける行（行番号, 文）。コードの囲み・HTML のコメントの中は空にし、インラインコードと URL を外す。"""
    out: list[tuple[int, str]] = []
    fence: str | None = None
    in_comment = False
    for i, raw in enumerate(text.splitlines(), 1):
        m = FENCE_RE.match(raw)
        if fence:
            if m and raw.strip().startswith(fence) and raw.strip().strip(fence[0]) == "":
                fence = None
            out.append((i, ""))
            continue
        if m:
            fence = m.group(1)
            out.append((i, ""))
            continue
        line = raw
        if in_comment:
            if "-->" in line:
                line, in_comment = line.split("-->", 1)[1], False
            else:
                out.append((i, ""))
                continue
        line = re.sub(r"<!--.*?-->", "", line)
        if "<!--" in line:
            line, in_comment = line.split("<!--", 1)[0], True
        out.append((i, URL_RE.sub("", INLINE_CODE_RE.sub("", line))))
    return out


def word_findings(line: int, text: str, ng: dict, doc_type: str) -> list[Finding]:
    out = []
    for sev, rule, msg in textcheck.check_line(textcheck.clean(text), ng, doc_type):
        out.append(Finding(sev, line, rule, f"{msg}。{HINTS[rule]}" if rule in HINTS else msg))
    return out


def check_plain(text: str, ng: dict, doc_type: str = "text") -> list[Finding]:
    """そのほかの文：語の検査だけ（lint_slides.py --text と同じ見方。コードの囲みも見る）。"""
    out: list[Finding] = []
    for i, raw in enumerate(text.splitlines(), 1):
        out.extend(word_findings(i, raw, ng, doc_type))
    return out


def empty_sections(lines: list[tuple[int, str]], raw_lines: list[str]) -> list[int]:
    """見出しの下に中身が無い節の、見出しの行番号。次の中身の前に、同じか上の段の見出しか文書の終わりが来るもの。"""
    heads = [(i, len(m.group(1))) for i, t in lines for m in [HEADING_RE.match(t)] if m]
    out = []
    for k, (ln, level) in enumerate(heads):
        nxt = heads[k + 1] if k + 1 < len(heads) else None
        end = nxt[0] if nxt else len(raw_lines) + 1
        body = [raw_lines[j - 1] for j in range(ln + 1, end)]
        has_content = any(re.sub(r"<!--.*?-->", "", b).strip() for b in body)
        if not has_content and (nxt is None or nxt[1] <= level):
            out.append(ln)
    return out


def check_pr(title: str | None, body: str, ng: dict) -> list[Finding]:
    """PR Description の題と本文。形（空・中身の無い節・確認の記述・題）と、台帳の pr の列の言葉の規則。"""
    out: list[Finding] = []
    lines = prose_lines(body)
    raw_lines = body.splitlines()
    if title is not None:
        core = PREFIX_RE.sub("", title, count=1).strip(" 。.、")
        if core.lower() in VAGUE_TITLES or len(core) <= 2:
            out.append(Finding("warning", TITLE_LINE, "pr-title-vague",
                               f"題が何を変えたかを言っていない（{title.strip()!r}）。変えたことを1文で書く（「一覧の並び順を受付日の新しい順にする」）"))
        out.extend(word_findings(TITLE_LINE, title, ng, "pr"))
    if not any(t.strip() for _, t in lines) and not any(FENCE_RE.match(r) for r in raw_lines):
        out.append(Finding("block", 1, "pr-empty", "本文が空。何を変えたか・なぜ・確認したこと・確認していないこと・影響を書く（references/pr.md）"))
        return out
    for ln in empty_sections(lines, raw_lines):
        out.append(Finding("warning", ln, "pr-empty-section",
                           f"見出し「{raw_lines[ln - 1].lstrip('#').strip()}」の下に中身が無い。書くことが無ければ節ごと消すか「なし」と書く"))
    if not VERIFY_RE.search("\n".join(t for _, t in lines)):
        out.append(Finding("warning", 1, "pr-verify",
                           "確認したことの記述が見つからない。実行したコマンドや見た画面とその結果、確認していないこと（無ければ「なし」）を書く"))
    for ln, t in lines:
        if t.strip():
            out.extend(word_findings(ln, t, ng, "pr"))
    return out


def check(doc_type: str, text: str, title: str | None, ng: dict) -> list[Finding]:
    found = check_pr(title, text, ng) if doc_type == "pr" else check_plain(text, ng, doc_type)
    return sorted(found, key=lambda f: (f.severity != "block", f.line))


def dictionary_notes(doc_types: dict) -> list[str]:
    """利用者ごとの辞書の囲みに、台帳に無い種類が書かれていたら表示する（書き間違いでその語が効かなくなるため）。"""
    notes = []
    for ln, cls, scope in textcheck.fence_scopes(textcheck.USER_NG_FILE):
        unknown = scope - set(doc_types) - {"*"}
        if unknown:
            notes.append(f"NOTE    {textcheck.USER_NG_FILE}:{ln} ng:{cls} の種類 {'、'.join(sorted(unknown))} は台帳に無い。"
                         f"あるのは {'、'.join(doc_types)} と *")
    return notes


def main(argv: list[str] | None = None) -> int:
    doc_types = textcheck.load_rules()[0]
    generic = [t for t in doc_types if t in ("pr", "text")]
    ap = argparse.ArgumentParser(description="スライド・設計書・解説動画のほかの文書の検査")
    ap.add_argument("--type", default="text", choices=generic, help="文書の種類（既定は text）")
    ap.add_argument("--title", help="PR の題（--type pr のとき）")
    ap.add_argument("files", nargs="+", help="見るファイル。- は標準入力")
    args = ap.parse_args(argv)
    ng = textcheck.load_ng_words(doc_type=args.type)
    for note in dictionary_notes(doc_types):
        print(note)
    worst = 0
    for f in args.files:
        text = sys.stdin.read() if f == "-" else Path(f).read_text(encoding="utf-8", errors="replace")
        name = "（標準入力）" if f == "-" else f
        found = check(args.type, text, args.title, ng)
        # PR の本文は一時フォルダに書くことが多いので、題で見分ける（題そのものは残らない）
        rulelog.record(args.type, None if f == "-" else Path(f), ((x.severity, x.rule) for x in found),
                       key=f"pr:{args.title}" if args.type == "pr" and args.title else None)
        for x in found:
            print(x.fmt(name))
        nb = sum(x.severity == "block" for x in found)
        what = "PR Description の形と語の検査。中身が正しいかは見ない" if args.type == "pr" else "語の検査だけ。文の意味・構成は見ない"
        print(f"-- {name}: block {nb} / warning {len(found) - nb}（{what}）")
        worst = 2 if nb else worst
    return worst


if __name__ == "__main__":
    sys.exit(main())
