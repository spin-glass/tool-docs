"""図の決まりの表（shared/rules.md「図の決まり」）が、実際の検査・担当と合っていることを見る。

    python3 -m unittest tests.test_figure_rules -v
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "shared"))
import textcheck  # noqa: E402

HEAD = "図の確認"
WHO = {"機械", "読み手", "照合", "事実の照合", "デザイン"}
TYPES = ("slides", "design-doc", "script")
STEPS = "見る順番と、直す回数"


def figure_table(text: str) -> list[dict[str, str]]:
    for table in textcheck._tables(text):
        if table[0][0] == HEAD:
            return [dict(zip(table[0], r)) for r in table[1:]]
    return []


def names(cell: str) -> list[str]:
    return re.findall(r"`([^`]+)`", cell)


def find(name: str) -> Path | None:
    """検査か担当のファイル（shared/・スキルの scripts/・.claude/agents/）。"""
    hits = [p for d in ("shared", ".claude/agents", ".claude/skills") for p in (ROOT / d).rglob(name) if "node_modules" not in p.parts]
    return hits[0] if len(hits) == 1 else None


class FigureRules(unittest.TestCase):
    def setUp(self):
        self.rows = figure_table((ROOT / "shared/rules.md").read_text(encoding="utf-8"))

    def test_every_row_names_one_reviewer_and_a_type(self):
        self.assertGreaterEqual(len(self.rows), 10)
        for r in self.rows:
            with self.subTest(row=r[HEAD]):
                self.assertIn(r["だれが見るか"], WHO)
                self.assertRegex(r["重さ"], r"^(block|warning)")
                self.assertTrue(r["状態"].startswith(("有効", "止めた")))
                self.assertTrue(any(r[t] != "—" for t in TYPES), "どの種類にも効かない行")

    def test_names_exist_in_the_checker(self):
        for r in self.rows:
            files = names(r["検査・担当"])
            self.assertTrue(files, r)
            for f in files:
                self.assertIsNotNone(find(f), f"{f} が見つからないか、同じ名前が2つある")
            text = "\n".join(find(f).read_text(encoding="utf-8") for f in files)
            self.assertTrue(names(r["名前"]), r)
            for n in names(r["名前"]):
                with self.subTest(row=r[HEAD], name=n):
                    self.assertIn(n, text)

    def test_mermaid_rules_are_all_listed(self):
        code = (ROOT / ".claude/skills/design-doc/scripts/check_doc.py").read_text(encoding="utf-8")
        used = set(re.findall(r"\"(mermaid-(?!png\b)[a-z-]+)\"", code))
        listed = {n for r in self.rows for n in names(r["名前"])}
        self.assertGreater(len(used), 5)
        self.assertEqual(used - listed, set(), "check_doc.py にあるのに、図の決まりの表に無い")

    def test_table_does_not_change_word_rules(self):
        """言葉の決まりの読み取りに、図の表の行が混ざらない。"""
        _, rules = textcheck.load_rules()
        self.assertFalse({n for r in self.rows for n in names(r["名前"])} & set(rules))

    def test_skills_point_to_the_order(self):
        """直す回数の上限は1か所に書き、3つのスキルの手順がそこを指す。"""
        for f in (".claude/skills/slides/SKILL.md", ".claude/skills/explainer/SKILL.md",
                  ".claude/skills/design-doc/references/phases.md"):
            self.assertIn(STEPS, (ROOT / f).read_text(encoding="utf-8"), f)
        self.assertIn(f"### {STEPS}", (ROOT / "shared/rules.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
