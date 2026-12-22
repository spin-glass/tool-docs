"""スキルの文の行数の上限。決まりが増えても、文書を書くときに読む量を増やさないために見る（shared/rules.md「読む量を増やさない」）。

    python3 -m unittest tests.test_skill_size -v
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / ".claude/skills"
SKILL_LINES = 160                     # どのスキルも SKILL.md はここまで（公式の目安は、常に読む文で200行まで）
SKILL_LINES_BY_NAME = {"doc-rules": 80, "design-doc": 120, "explainer": 120}
TYPE_GUIDE_LINES = 60                 # doc-rules の種類ごとの決まり（references/<種類>.md）
HOW = ("SKILL.md は手順と要点だけにする。細目と理由は references/ へ移す。機械で見られる決まりは検査にして、"
       "直し方は検査の出力に書く（shared/rules.md「読む量を増やさない」）")


def lines(path: Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines())


class SkillSize(unittest.TestCase):
    def test_skill_md_stays_short(self):
        skills = sorted(p.parent.name for p in SKILLS.glob("*/SKILL.md"))
        self.assertIn("doc-rules", skills)
        for name in skills:
            with self.subTest(skill=name):
                limit = SKILL_LINES_BY_NAME.get(name, SKILL_LINES)
                n = lines(SKILLS / name / "SKILL.md")
                self.assertLessEqual(n, limit, f"{name}/SKILL.md が{n}行（上限{limit}行）。{HOW}")

    def test_type_guides_stay_short(self):
        guides = sorted((SKILLS / "doc-rules/references").glob("*.md"))
        self.assertTrue(guides)
        for g in guides:
            with self.subTest(guide=g.name):
                n = lines(g)
                self.assertLessEqual(n, TYPE_GUIDE_LINES, f"doc-rules/references/{g.name} が{n}行（上限{TYPE_GUIDE_LINES}行）。"
                                                         "決まりを足す前に、検査にできるものを検査へ移す")


if __name__ == "__main__":
    unittest.main()
