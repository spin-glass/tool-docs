"""決まりの台帳（shared/rules.md）と、各検査の実際の動きが合っていることを、事例（fixtures/rule_cases.md）で見る。

    python3 -m unittest tests.test_rule_cases -v
"""
import os
import re
import sys
import tempfile
# 利用者ごとの辞書（~/.config/tool-slides/ng_words.md）を読まない。手元の設定で結果を変えない
os.environ["TOOL_SLIDES_NG_WORDS"] = os.path.join(tempfile.gettempdir(), "tool-slides-tests-no-user-ng.md")
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for d in ("shared", ".claude/skills/slides/scripts", ".claude/skills/design-doc/scripts", ".claude/skills/explainer/scripts",
          ".claude/skills/doc-rules/scripts"):
    sys.path.insert(0, str(ROOT / d))
import textcheck  # noqa: E402
import lint_slides as lint  # noqa: E402
import verbosity  # noqa: E402
import check_script  # noqa: E402
import scriptmd  # noqa: E402
import check_text  # noqa: E402

CASES = ROOT / "tests/fixtures/rule_cases.md"
USER = ROOT / "tests/fixtures/user_ng_words.md"
DOC_TYPES, RULES = textcheck.load_rules()


def ng_for(doc_type: str) -> dict:
    """その種類の文書の辞書：正本の辞書＋（設計書は ng_doc.md）＋テスト用の利用者の辞書。"""
    files = [textcheck.NG_WORDS_FILE, USER]
    if doc_type == "design-doc":
        files.insert(1, verbosity.NG_FILES[1])
    ng: dict = {}
    for f in files:
        for cls, pats in textcheck.load_ng_words(f, doc_type=doc_type).items():
            ng.setdefault(cls, []).extend(pats)
    return ng


SLIDES_HEAD = ("---\ntitle: t\n---\n\n<!-- audience: 経理部 -->\n<!-- audience-knows: 先月の報告書 -->\n"
               "<!-- audience-cares: 締めが遅れないか -->\n<!-- audience-does: 確認する -->\n<!-- action: 確認する -->\n"
               "<!-- minutes: 3 -->\n<!-- budget: 2 -->\n<!-- status: approved -->\n\n")
SCRIPT_HEAD = ("---\naudience: 経理の担当者。仕訳は知っている\naction: 締めの前に照合の結果を確認する\nminutes: 1.5\n"
               "voice: ja-JP-NanamiNeural\nstatus: approved\ndecided-by: 本人「これで」 2026-12-14\n---\n")


def slides_rules(sentence: str) -> list[tuple[str, str]]:
    d = Path(tempfile.mkdtemp())
    (d / "index.qmd").write_text(SLIDES_HEAD + f"## 運用の見直し {{kicker=\"結論\"}}\n\n<!-- type: text -->\n\n- {sentence}\n",
                                 encoding="utf-8")
    return [(i.severity, i.rule) for i in lint.check_deck(lint.parse_deck(d / "index.qmd"), ng_for("slides"))]


def design_rules(sentence: str, where: str = "段落") -> list[tuple[str, str]]:
    """設計書の段落・表のセル・見出しのどれかに1文を置いて検査する。"""
    body = {"段落": f"## 1. 日次\n\n{sentence}\n",
            "表のセル": f"## 1. 日次\n\n| 項目 | 内容 |\n|---|---|\n| 日次 | {sentence} |\n",
            "見出し": f"## 1. {sentence.rstrip('。')}\n\n経理課が毎日20分で確認する。\n"}[where]
    d = Path(tempfile.mkdtemp())
    (d / "doc.md").write_text(f"# 運用\n\n{body}", encoding="utf-8")
    findings, _, _ = verbosity.analyze(d / "doc.md", ng_for("design-doc"), siblings=False)
    return [(f.severity, f.rule) for f in findings]


def design_cell(sentence: str) -> list[tuple[str, str]]:
    return design_rules(sentence, "表のセル")


def design_heading(sentence: str) -> list[tuple[str, str]]:
    return design_rules(sentence, "見出し")


def script_rules(sentence: str) -> list[tuple[str, str]]:
    d = Path(tempfile.mkdtemp())
    text = SCRIPT_HEAD + f"\n## hook：問い\n問い: 締めは遅れないか\n形: 問い\n一言: 照合で遅れは減る\n\n- h1: {sentence}\n"
    (d / "script.md").write_text(text, encoding="utf-8")
    return [(i.severity, i.rule) for i in check_script.check_script(scriptmd.parse(d / "script.md"), ng_for("script"), None)]


def text_rules(sentence: str) -> list[tuple[str, str]]:
    d = Path(tempfile.mkdtemp())
    (d / "sheet.md").write_text(sentence + "\n", encoding="utf-8")
    return [(i.severity, i.rule) for i in lint.check_text(d / "sheet.md", ng_for("text"))]


PR_TITLE = "一覧の並び順を受付日の新しい順にする"
PR_BODY = "## 何を変えたか\n\n{sentence}\n\n## 確認したこと\n\nテストを実行し、42件が通った。\n"


def pr_rules(sentence: str) -> list[tuple[str, str]]:
    return [(f.severity, f.rule) for f in check_text.check_pr(PR_TITLE, PR_BODY.format(sentence=sentence), ng_for("pr"))]


def pr_title(sentence: str) -> list[tuple[str, str]]:
    body = PR_BODY.format(sentence="一覧の並び順を、受付日の新しい順にした。")
    return [(f.severity, f.rule) for f in check_text.check_pr(sentence.rstrip("。"), body, ng_for("pr"))]


# 文書の種類 → その種類の本物の検査で、1文から出た (重さ, 規則) を返す関数の並び（文を置く場所ごと）。
# 種類を足したら、ここにも足す
ADAPTERS = {"slides": [slides_rules], "design-doc": [design_rules, design_cell, design_heading],
            "script": [script_rules], "pr": [pr_rules, pr_title], "text": [text_rules]}


def load_cases() -> list[dict]:
    tables = [t for t in textcheck._tables(CASES.read_text(encoding="utf-8")) if t[0][0] == "規則"]
    head, rows = tables[0][0], tables[0][1:]
    return [dict(zip(("rule", "types", "before", "after", "origin"), r)) for r in rows]


def case_types(case: dict) -> list[str]:
    if case["types"].strip() == "*":
        return [t for t in DOC_TYPES if case["rule"] in textcheck.rules_for(t)]
    return [t.strip() for t in re.split(r"[,、]", case["types"]) if t.strip()]


class Registry(unittest.TestCase):
    def test_every_doc_type_has_a_checker_under_test(self):
        """台帳に文書の種類を足したら、その種類の検査をここの ADAPTERS に足す（事例で見られるように）。"""
        self.assertEqual(sorted(DOC_TYPES), sorted(ADAPTERS))

    def test_word_classes_match_the_registry(self):
        """textcheck.py の辞書のクラスと正規表現の規則が台帳にあり、既定の重さが同じ。"""
        for _, sev, rule, _ in textcheck.WORD_CLASSES:
            self.assertEqual(RULES[rule]["severity"], sev, rule)
        for _, rule, _ in textcheck.PHRASES:
            self.assertIn(rule, RULES)

    def test_cases_cover_every_cell_that_applies(self):
        """台帳で効くと書いた (規則, 種類) には、事例が1つ以上ある。"""
        covered = {(c["rule"], t) for c in load_cases() for t in case_types(c)}
        missing = [(rule, t) for t in DOC_TYPES for rule in textcheck.rules_for(t) if (rule, t) not in covered]
        self.assertEqual(missing, [], f"事例（{CASES.name}）が無い: {missing}")

    def test_before_is_detected_and_after_is_clean(self):
        """直す前の文は、その種類の検査で、台帳の重さでその規則が出る。直した後の文は、台帳の規則が1つも出ない。"""
        cases = load_cases()
        self.assertGreaterEqual(len(cases), 10)
        for c in cases:
            for t in case_types(c):
                for check in ADAPTERS[t]:
                    with self.subTest(rule=c["rule"], doc_type=t, where=check.__name__, before=c["before"]):
                        want = textcheck.rules_for(t)[c["rule"]]
                        self.assertIn((want, c["rule"]), check(c["before"]))
                        after = [(s, r) for s, r in check(c["after"]) if r in RULES]
                        self.assertEqual(after, [], f"直した後の文から出た: {c['after']}")

    def test_cells_that_do_not_apply_stay_silent(self):
        """台帳で「—」の (規則, 種類) は、ほかの種類で検出する文を書いても出ない（設計書の「上からの言い方」など）。"""
        for c in load_cases():
            for t in DOC_TYPES:
                cell = RULES[c["rule"]]["cells"].get(t, "—")
                if cell.startswith("—"):
                    for check in ADAPTERS[t]:
                        with self.subTest(rule=c["rule"], doc_type=t, where=check.__name__):
                            self.assertNotIn(c["rule"], [r for _, r in check(c["before"])])


class Dictionary(unittest.TestCase):
    def test_fence_scope(self):
        self.assertIsNone(textcheck.fence_scope(None))
        self.assertEqual(textcheck.fence_scope("pr, text"), {"pr", "text"})
        self.assertEqual(textcheck.fence_scope("*"), {"*"})

    def test_scoped_words_apply_only_to_their_doc_type(self):
        """囲みに種類を書いた語は、その種類の文書だけに効く。`*` は全部。書かない囲みは今までどおり。"""
        line = "返事だけの禁句と、全部の禁句と、公開しない社名がある。"
        self.assertEqual(sorted(r for _, r in text_rules(line)), ["banned-word", "banned-word"])
        # PR Description は、台帳では「使わないと決めた語」が効かない種類。pr か * と書いた語だけが block になる
        self.assertEqual([x for x in pr_rules("使わない語と、" + line) if x[1] == "banned-word"],
                         [("block", "banned-word"), ("block", "banned-word")])
        self.assertEqual([r for _, r in slides_rules(line) if r == "banned-word"], ["banned-word"])   # `*` の語だけ
        self.assertEqual([r for _, r in design_rules(line) if r == "banned-word"], ["banned-word"])

    def test_scoped_fences_are_skipped_without_a_doc_type(self):
        """種類を渡さない読み方（古い呼び出し）では、種類を書いた囲みは `*` だけを読む。"""
        ng = textcheck.load_ng_words(USER)
        self.assertEqual([p.pattern for p in ng["banned"]], ["使わない語", "全部の禁句"])

    def test_repo_dictionaries_use_known_doc_types(self):
        for f in (textcheck.NG_WORDS_FILE, verbosity.NG_FILES[1], USER):
            for ln, cls, scope in textcheck.fence_scopes(f):
                self.assertEqual(scope - set(DOC_TYPES) - {"*"}, set(), f"{f}:{ln} の ng:{cls} に、台帳に無い種類")


class RegistryFile(unittest.TestCase):
    def tearDown(self):
        textcheck.RULES_FILE = ROOT / "shared" / "rules.md"

    def rules_file(self, text: str) -> Path:
        p = Path(tempfile.mkdtemp()) / "rules.md"
        p.write_text(text, encoding="utf-8")
        return p

    def test_a_stopped_rule_is_not_applied(self):
        """状態を「止めた（日付と理由）」にした規則は、どの種類にも効かない。行は残す。"""
        text = (ROOT / "shared/rules.md").read_text(encoding="utf-8")
        row = next(line for line in text.splitlines() if line.startswith("| wording |"))
        stopped = row.rsplit("| 有効 |", 1)[0] + "| 止めた（2026-12-22 例） |"
        textcheck.RULES_FILE = self.rules_file(text.replace(row, stopped))
        ng = ng_for("text")
        self.assertEqual(textcheck.check_line("月次の集計を請求データと照らす。", ng, "text"), [])
        self.assertIn(("warning", "buzzword"), [(s, r) for s, r, _ in textcheck.check_line("シナジーを生む。", ng, "text")])

    def test_unknown_doc_type_is_an_error(self):
        with self.assertRaises(ValueError):
            textcheck.rules_for("no-such-type")

    def test_a_column_that_is_not_a_doc_type_is_an_error(self):
        text = (ROOT / "shared/rules.md").read_text(encoding="utf-8").replace("| slides | design-doc |", "| slides | memo |", 1)
        with self.assertRaises(ValueError):
            textcheck.load_rules(self.rules_file(text))


if __name__ == "__main__":
    unittest.main()
