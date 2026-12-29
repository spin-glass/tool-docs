"""図の見本（tests/fixtures/figure_cases/）と、評価のスクリプト（scripts/figure_cases.py）。モデルも描画も呼ばない。

    python3 -m unittest tests.test_figure_cases -v
"""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import figure_cases as fc  # noqa: E402

CASES = fc.load_cases()
DESIGN_ITEMS = {"mark", "near", "align", "color", "decoration"}


class Cases(unittest.TestCase):
    def test_twelve_cases_cover_the_defects(self):
        self.assertGreaterEqual(len(CASES), 12)
        self.assertEqual(len({c["id"] for c in CASES}), len(CASES))
        defects = [c["defect"] for c in CASES]
        self.assertGreaterEqual(defects.count("良い図"), 3)
        for word in ("語を箱に並べただけ", "印の意味", "どの図形のものか", "本文に無い数値", "本文に無い矢印", "そろっていない", "境目"):
            self.assertTrue(any(word in d for d in defects), word)
        self.assertEqual({c["kind"] for c in CASES}, {"slide", "mermaid"})

    def test_expectations_are_well_formed(self):
        for c in CASES:
            with self.subTest(case=c["id"]):
                self.assertTrue(c["takeaway"] and c["body"])
                self.assertIn(c["expect"]["match"], (True, False, None))
                self.assertIn(c["expect"]["facts"], (True, False, None))
                self.assertLessEqual(set(c["expect"]["design"]), DESIGN_ITEMS)
                if c["defect"] == "良い図":
                    self.assertEqual((c["expect"]["match"], c["expect"]["facts"], c["expect"]["design"]), (True, True, []))
                else:
                    self.assertTrue(c["why"], "欠陥の説明が無い")

    def test_every_case_has_its_figure(self):
        qmd = (fc.CASES_DIR / "slides/index.qmd").read_text(encoding="utf-8")
        blocks = fc.mermaid_blocks((fc.CASES_DIR / "doc.md").read_text(encoding="utf-8"))
        n = {"slide": len(re.findall(r"^## ", qmd, re.M)), "mermaid": len(blocks)}
        for kind, total in n.items():
            self.assertEqual(sorted(c["n"] for c in CASES if c["kind"] == kind), list(range(1, total + 1)))


class MatchPairs(unittest.TestCase):
    def test_four_of_each_kind(self):
        pairs = fc.load_pairs()
        self.assertEqual({k: sum(p["expect"] == k for p in pairs) for k in ("はい", "一部", "いいえ")}, {"はい": 4, "一部": 4, "いいえ": 4})
        text = fc.match_request(pairs)
        self.assertEqual(len(re.findall(r"^## pair-\d\d（版 [0-9a-f]{8}）$", text, re.M)), 12)
        self.assertNotIn("different", text)

    def test_recorded_replies_meet_the_bar(self):
        """記録した照合役の返事が、12組のうち11組以上で期待どおり。合否（はい か それ以外か）は全部合う。"""
        rec = json.loads((ROOT / "experiments/2026-12-29-figure-review/answers/match.json").read_text(encoding="utf-8"))
        for i, reply in enumerate(rec, 1):
            f = Path(tempfile.mkdtemp()) / "r.md"
            f.write_text(reply, encoding="utf-8")
            got = fc.acceptance.read_matches(f)
            words = [(p["expect"], got[(p["id"], fc.acceptance.match_version(p["takeaway"], p["answer"]))][0]) for p in fc.load_pairs()]
            with self.subTest(run=i):
                self.assertGreaterEqual(sum(a == b for a, b in words), 11)
                self.assertTrue(all((a == "はい") == (b == "はい") for a, b in words))


class Runner(unittest.TestCase):
    def test_reader_gets_no_hint(self):
        """読み手に渡す文に、見本の名前・言いたいこと・本文・欠陥の名前が入らない。"""
        for c in CASES:
            text = fc.request("glance", c, Path("/tmp/png") / f"{fc.blind_name(c['id'])}.png")
            for secret in (c["takeaway"], c["body"], c["defect"], f"/{c['id']}"):
                self.assertNotIn(secret, text)
        self.assertEqual(len({fc.blind_name(c["id"]) for c in CASES}), len(CASES))

    def test_agent_prompt_is_the_agent_file(self):
        p = fc.agent_prompt("slide-glance")
        self.assertTrue(p.startswith("あなたは"))
        self.assertNotIn("tools: Read", p)

    def test_too_many_calls_are_refused(self):
        with self.assertRaises(SystemExit):
            fc.run("glance", Path("/nonexistent"), "opus", 99, 1, set())

    def test_run_saves_each_answer(self):
        out = Path(tempfile.mkdtemp())
        with mock.patch.object(fc, "call", return_value={"result": "この枚が言っていること: 2日に縮む"}) as m:
            self.assertEqual(fc.run("glance", out, "opus", 2, 2, {"s1"}), 0)
        self.assertEqual(m.call_count, 2)
        t = fc.answer_file(out, "glance", "s1", 2).read_text(encoding="utf-8")
        self.assertEqual(fc.field(t, "この枚が言っていること"), "2日に縮む")

    def test_recorded_answers_match_the_cases(self):
        rec = json.loads((ROOT / "experiments/2026-12-29-figure-review/answers/glance.json").read_text(encoding="utf-8"))
        self.assertEqual(set(rec), {c["id"] for c in CASES})
        self.assertTrue(all(len(v) == 3 for v in rec.values()))


if __name__ == "__main__":
    unittest.main()
