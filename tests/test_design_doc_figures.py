"""設計書の図の検収（check_doc.py --accept）。モデルも描画も呼ばない。

    python3 -m unittest tests.test_design_doc_figures -v
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / ".claude/skills/design-doc/scripts"))
import check_doc  # noqa: E402

OK = (ROOT / "tests/fixtures/design/ok.md").read_text(encoding="utf-8")
FENCE = "```mermaid"
SAY = "<!-- takeaway: 確かでないものだけ人が見る -->\n<!-- focus: ひし形 -->\n\n"


def write(text: str) -> Path:
    p = Path(tempfile.mkdtemp()) / "doc.md"
    p.write_text(text, encoding="utf-8")
    return p


class FigureUnits(unittest.TestCase):
    def test_takeaway_is_read_from_the_comment_above(self):
        units = check_doc.figure_units(write(OK.replace(FENCE, SAY + FENCE, 1)))
        self.assertEqual(len(units), OK.count(FENCE))
        self.assertEqual((units[0].takeaway, units[0].focus, units[0].stem), ("確かでないものだけ人が見る", "ひし形", "doc-fig-01"))
        self.assertIsNone(units[1].takeaway)

    def test_text_between_breaks_the_link(self):
        units = check_doc.figure_units(write(OK.replace(FENCE, SAY + "間の段落。\n\n" + FENCE, 1)))
        self.assertIsNone(units[0].takeaway)

    def test_appendix_figures_are_skipped_but_keep_the_number(self):
        fig = f"{FENCE}\nflowchart LR\n  A --> B\n```\n"
        units = check_doc.figure_units(write(f"# 題\n\n## 付録A 用語\n\n{fig}\n## 1. 流れ\n\n{fig}"))
        self.assertEqual([u.stem for u in units], ["doc-fig-02"])

    def test_comment_does_not_change_the_check(self):
        """言いたいことのコメントを足しても、検査の結果（規則と文言）は変わらない。"""
        a = [(i.severity, i.rule, i.message) for i in check_doc.check_document(write(OK))]
        b = [(i.severity, i.rule, i.message) for i in check_doc.check_document(write(OK.replace(FENCE, SAY + FENCE)))]
        self.assertEqual(a, b)


class Accept(unittest.TestCase):
    def test_figures_without_takeaway_are_only_noted(self):
        warns, lines = check_doc.accept_figures(write(OK))
        self.assertEqual(warns, [])
        self.assertIn("言いたいことの無い図", lines[0])

    def test_edited_figure_asks_for_a_new_look(self):
        text = OK.replace(FENCE, SAY + FENCE, 1)
        p = write(text)
        u = check_doc.figure_units(p)[0]
        out = p.parent / "_check/standalone"
        self.assertIn("返事が無い図: 図1", check_doc.accept_figures(p)[0][0])
        out.mkdir(parents=True)
        (out / "doc-fig-01.glance.md").write_text(f"図: doc-fig-01（版 {u.version}）\nこの枚が言っていること: 確かでないものだけ人が見る\n", encoding="utf-8")
        v = check_doc.acceptance.match_version(u.takeaway, "確かでないものだけ人が見る")
        (out / "doc-match.reply.md").write_text(f"doc-fig-01（版 {v}）: はい｜\n", encoding="utf-8")
        self.assertEqual(check_doc.accept_figures(p)[0], [])
        body = check_doc.parse(p)[2][0][1]
        p.write_text(text.replace(body, body + "\n  Z[足した箱]", 1), encoding="utf-8")
        self.assertIn("今の図より古い", check_doc.accept_figures(p)[0][0])


if __name__ == "__main__":
    unittest.main()
