"""図のデザインのレビュー（shared/figure_design.py）と、悪くなった直しを戻す判定（acceptance.regressed）。モデルは呼ばない。

    python3 -m unittest tests.test_figure_design -v
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for d in ("shared", "scripts", ".claude/skills/design-doc/scripts", ".claude/skills/slides/scripts"):
    sys.path.insert(0, str(ROOT / d))
import acceptance  # noqa: E402
import check_doc  # noqa: E402
import figure_cases  # noqa: E402
import figure_design as fd  # noqa: E402
import lint_slides  # noqa: E402

GOOD = "印=はい／位置=はい／そろい=はい／色=はい／飾り=はい"
SAY = "確かでないものだけ人が見る"
DOC = ("# 題\n\n## 1. 流れ\n\n<!-- takeaway: " + SAY + " -->\n\n```mermaid\nflowchart LR\n  A[受信] --> B[人が見る]\n```\n\n"
       "図1 確認の流れ\n\n確かでないものだけ人が見る。\n")


def reply(folder: Path, name: str, line: str) -> None:
    f = folder / name
    folder.mkdir(parents=True, exist_ok=True)
    f.write_text((f.read_text(encoding="utf-8") if f.exists() else "") + line + "\n", encoding="utf-8")


class Replies(unittest.TestCase):
    def test_items_and_reasons(self):
        f = Path(tempfile.mkdtemp()) / "r.md"
        f.write_text("doc-fig-02（版 1a2b3c4d）: 印=いいえ（橙の箱の意味が無い。「人が確認」と足す）／位置=はい／そろい=はい／色=いいえ（2つの意味）／飾り=はい\n"
                     "doc-fig-03（版 1a2b3c4e）: 印=はい／位置=はい\n", encoding="utf-8")
        got = fd.read_replies(f)
        self.assertEqual(list(got), [("doc-fig-02", "1a2b3c4d")], "5項目そろっていない行は読まない")
        items = got[("doc-fig-02", "1a2b3c4d")]
        self.assertEqual(items["印"], ("いいえ", "橙の箱の意味が無い。「人が確認」と足す"))
        self.assertEqual(fd.must_fix(items), ["印"])


class DocDesign(unittest.TestCase):
    def setUp(self):
        self.doc = Path(tempfile.mkdtemp()) / "doc.md"
        self.doc.write_text(DOC, encoding="utf-8")
        self.out = self.doc.parent / "_check/standalone"

    def head(self) -> str:
        u = check_doc.figure_units(self.doc)[0]
        return f"{u.stem}（版 {u.version}）"

    def test_request_then_result(self):
        warns, _ = check_doc.design(self.doc)
        self.assertIn("design-missing", warns[0])
        text = (self.out / "doc-design.md").read_text(encoding="utf-8")
        self.assertIn("絵の下に出る題: 図1 確認の流れ", text)
        self.assertNotIn(SAY, text, "言いたいことは渡さない")
        reply(self.out, "doc-design.reply.md", f"{self.head()}: {GOOD}")
        self.assertEqual(check_doc.design(self.doc)[0], [])

    def test_reference_items_are_not_warnings(self):
        reply(self.out, "doc-design.reply.md", f"{self.head()}: {GOOD.replace('色=はい', '色=いいえ（青が2つの意味）')}")
        warns, lines = check_doc.design(self.doc)
        self.assertEqual(warns, [])
        self.assertTrue(any("参考: 色（青が2つの意味）" in x for x in lines))

    def glance(self, answer: str, word: str) -> None:
        u = check_doc.figure_units(self.doc)[0]
        (self.out / f"{u.stem}.glance.md").write_text(f"図: {u.stem}（版 {u.version}）\nこの枚が言っていること: {answer}\n", encoding="utf-8")
        reply(self.out, "doc-match.reply.md", f"{u.stem}（版 {acceptance.match_version(u.takeaway, answer)}）: {word}｜")

    def test_a_fix_that_breaks_the_match_is_sent_back(self):
        """デザインの直しで、通っていた照合が通らなくなったら、直す前に戻すと出す。直す前のソースも残っている。"""
        self.out.mkdir(parents=True)
        self.glance(SAY, "はい")
        reply(self.out, "doc-design.reply.md", f"{self.head()}: {GOOD.replace('印=はい', '印=いいえ（色の意味が無い）')}")
        self.assertEqual(check_doc.accept_figures(self.doc)[0], [])
        self.assertIn("design-ng", check_doc.design(self.doc)[0][0])
        before = check_doc.figure_units(self.doc)[0]
        self.doc.write_text(DOC.replace("B[人が見る]", "B[確認]"), encoding="utf-8")            # 直した
        self.glance("受信したら確認する", "一部")
        reply(self.out, "doc-design.reply.md", f"{self.head()}: {GOOD}")
        warns = check_doc.accept_figures(self.doc)[0]
        back = [w for w in warns if "直す前に戻す" in w]
        self.assertEqual(len(back), 1)
        self.assertIn(before.version, back[0])
        kept = self.out / "before" / f"{before.stem}-{before.version}.txt"
        self.assertIn(str(kept), back[0])
        self.assertIn("B[人が見る]", kept.read_text(encoding="utf-8"))
        self.assertEqual(check_doc.design(self.doc)[0], [], "デザインは良くなっている")

    def test_a_fix_that_helps_is_kept(self):
        self.out.mkdir(parents=True)
        self.glance("何かは分からない", "いいえ")
        check_doc.accept_figures(self.doc)
        self.doc.write_text(DOC.replace("A[受信]", "A[確かでないもの]"), encoding="utf-8")
        self.glance(SAY, "はい")
        self.assertEqual(check_doc.accept_figures(self.doc)[0], [])


class SlideDesign(unittest.TestCase):
    def test_only_slides_with_figures(self):
        d = Path(tempfile.mkdtemp())
        (d / "index.qmd").write_text("---\ntitle: t\n---\n\n## 文だけ\n\n- 項目\n\n## 図\n\n```{python}\n#| output: asis\nprint(parts.stat(3))\n```\n", encoding="utf-8")
        warns, _ = lint_slides.design(lint_slides.parse_deck(d / "index.qmd"))
        self.assertIn(": 2枚目", warns[0])
        text = (d / "_check/standalone/slide-design.md").read_text(encoding="utf-8")
        self.assertIn("_check/slide-03.png", text)                      # 表紙が1枚目
        self.assertNotIn("slide-01", text)


class Recorded(unittest.TestCase):
    def test_recorded_replies_find_the_planted_defects(self):
        rec = json.loads((ROOT / "experiments/2026-12-29-figure-review/answers/design.json").read_text(encoding="utf-8"))
        self.assertEqual({v[0] for v in fd.ITEMS.values()}, {"mark", "near", "align", "color", "decoration"})
        for run in rec:
            f = Path(tempfile.mkdtemp()) / "r.md"
            f.write_text("\n".join(run.values()), encoding="utf-8")
            got = {k[0]: v for k, v in fd.read_replies(f).items()}
            for c in figure_cases.load_cases():
                items = got[f"slide-{c['n']:02d}" if c["kind"] == "slide" else f"doc-fig-{c['n']:02d}"]
                said = {fd.ITEMS[k][0] for k, (w, _) in items.items() if w == "いいえ"}
                with self.subTest(case=c["id"]):
                    self.assertLessEqual(set(c["expect"]["design"]), said)
                    if c["defect"] == "良い図":
                        self.assertEqual(fd.must_fix(items), [])


if __name__ == "__main__":
    unittest.main()
