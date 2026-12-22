"""このリポジトリ自身の文（スキルの文・検査が出す文言・README）に、職場で使わない言い方が入っていないことを見る。

AI はスキルの文と検査の文言を読んで、そのまま文書に写す。1回直しただけでは、あとから足した文に同じ言い方がまた入る
（2026-12-11 に直したあと、2026-12-22 の時点で23か所に戻っていた）。語を例として挙げる行は、語を「」で囲む。

    python3 -m unittest tests.test_own_wording -v
"""
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "shared"))
import textcheck  # noqa: E402

# 見ないもの：辞書そのもの、ほかの人が書いたスキル（原本のまま置く）、テストと見本（わざと悪い例を書く）、作ったデッキと実験の記録
SKIP = re.compile(r"^(tests/|decks/|experiments/|_freeze/|_output/|videos/(?!README\.md$)|"
                  r"\.claude/skills/(japanese-tech-writing|cognitive-rhythm-writing|argument-gap-edit|measurement-integrity)/)"
                  r"|/ng_words\.md$")
INLINE_CODE_RE = re.compile(r"`[^`]*`")


def own_files() -> list[str]:
    r = subprocess.run(["git", "ls-files", "*.md", "*.py", "*.sh"], cwd=ROOT, capture_output=True, text=True)
    files = r.stdout.split() if r.returncode == 0 else [str(p.relative_to(ROOT)) for ext in ("md", "py", "sh") for p in ROOT.rglob(f"*.{ext}")]
    return sorted(f for f in files if not SKIP.search(f))


class OwnWording(unittest.TestCase):
    def test_skill_text_and_messages_use_ordinary_words(self):
        patterns = textcheck.load_ng_words(textcheck.NG_WORDS_FILE)["wording"]
        self.assertEqual(textcheck.rules_for("text").get("wording"), "warning")     # 台帳で止めたら、このテストも外す
        files = own_files()
        self.assertGreater(len(files), 40)
        hits = []
        for f in files:
            for i, raw in enumerate((ROOT / f).read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                t = INLINE_CODE_RE.sub("", textcheck.QUOTE_RE.sub("", raw))
                hits += [f"{f}:{i} `{m.group(0)}`" for p in patterns for m in [p.search(t)] if m]
        self.assertEqual(hits, [], "職場で使わない言い方（辞書の wording）。" + textcheck.WORDING_HINT
                         + "。語を例として挙げる行は、語を「」で囲む")


if __name__ == "__main__":
    unittest.main()
