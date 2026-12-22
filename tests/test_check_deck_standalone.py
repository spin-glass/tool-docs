"""check_deck.sh が slide-reader に渡す文（_check/standalone/slide-NN.md）を今の qmd から書き出し直すことを確認する。

    python3 -m unittest discover -s tests -v
"""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("TOOL_SLIDES_NG_WORDS", os.path.join(tempfile.gettempdir(), "tool-slides-tests-no-user-ng.md"))
ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / ".claude/skills/slides/scripts"
sys.path.insert(0, str(SCRIPTS))
import lint_slides as lint  # noqa: E402


class CheckDeckRefreshesStandalone(unittest.TestCase):
    def test_standalone_written_before_accept(self):
        # 検収の記録を比べる前に、slide-reader に渡す文を書き出し直す（--quick の経路は除く）
        text = (SCRIPTS / "check_deck.sh").read_text(encoding="utf-8")
        full = text[text.index('echo "== render_check"\n'):]
        self.assertIn('lint_slides.py" --standalone "$QMD"', full)
        self.assertLess(full.index("--standalone"), full.index("--accept"))

    def test_rewrite_replaces_stale_text_and_keeps_reply(self):
        with tempfile.TemporaryDirectory() as tmp:
            deck_dir = Path(tmp) / "deck"
            deck_dir.mkdir()
            qmd = deck_dir / "index.qmd"
            shutil.copyfile(ROOT / "tests/fixtures/ghost_with_body.qmd", qmd)
            paths = lint.write_standalone(lint.parse_deck(qmd))
            self.assertTrue(paths)
            target = paths[-1]
            reply = target.with_name(target.stem + ".reader.md")
            reply.write_text("版: 00000000\n判定: 通じる\n", encoding="utf-8")
            before = target.read_text(encoding="utf-8")
            # qmd を直す（その枚の見える文の1行を変える）。書き出し直すと、直したあとの文になる
            src = qmd.read_text(encoding="utf-8")
            line = next(l.strip() for l in before.splitlines() if l.startswith("## ") and l.strip() in src)
            qmd.write_text(src.replace(line, line + "（直した）", 1), encoding="utf-8")
            again = lint.write_standalone(lint.parse_deck(qmd))
            self.assertIn("（直した）", again[-1].read_text(encoding="utf-8"))
            self.assertTrue(reply.is_file())


if __name__ == "__main__":
    unittest.main()
