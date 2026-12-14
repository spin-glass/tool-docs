"""explainer スキル（解説動画の台本 script.md・検査・声の時刻・雛形）を確かめる。

    .venv/bin/python -m unittest tests.test_explainer -v
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["TOOL_SLIDES_NG_WORDS"] = os.path.join(tempfile.gettempdir(), "tool-slides-tests-no-user-ng.md")
ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / ".claude/skills/explainer/scripts"
sys.path[:0] = [str(SCRIPTS), str(ROOT / "shared")]
import check_script  # noqa: E402
import scriptmd  # noqa: E402
import textcheck  # noqa: E402
import tts  # noqa: E402

NG = textcheck.load_ng_words(textcheck.NG_WORDS_FILE)
SAMPLE = ROOT / "videos/2026-12-14-model-switch"
HEAD = """---
audience: 経理の担当者。仕訳は知っている
action: 締めの前に照合の結果を確認する
minutes: 1.5
voice: ja-JP-NanamiNeural
status: {status}
decided-by: 本人「これで」 2026-12-14
---
"""


def rules(text: str, baseline: str | None = None, status: str = "approved") -> list[tuple[str, str]]:
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "script.md"
        p.write_text(HEAD.format(status=status) + text, encoding="utf-8")
        base = scriptmd.parse(p, HEAD.format(status="approved") + baseline) if baseline is not None else None
        return [(i.severity, i.rule) for i in check_script.check_script(scriptmd.parse(p), NG, base)
                if i.rule != "timeline-missing"]   # 声を作る前の台本（timeline.json は test_timeline_stale で見る）


OK = """
## hook：問い
問い: 締めは遅れないか
形: 問い
一言: 照合で遅れは減る

- h1: 締めは、[遅れない]{hook_q}でしょうか。

## recap：まとめ
問い: 何を持ち帰るか
形: まとめ
一言: 照合の結果を先に見る

- r1: 締めの前に、[照合の結果]{recap_1}を見ます。
"""


class Parse(unittest.TestCase):
    def test_sample(self):
        s = scriptmd.parse(SAMPLE / "script.md")
        self.assertEqual([sc.id for sc in s.scenes], ["hook", "flow", "rank", "steps", "recap"])
        self.assertEqual(sum(len(sc.sentences) for sc in s.scenes), 16)
        n = scriptmd.narration(s)
        sid, idx, word = n["cues"]["flow_keepA"]
        text = next(x.text for sc in s.scenes for x in sc.sentences if x.id == sid)
        self.assertEqual((sid, text[idx:idx + len(word)]), ("s3", "Aのまま"))
        self.assertNotIn("[", text)
        self.assertEqual(s.scenes[1].hold, 1.6)

    def test_cue_offset_counts_spoken_text(self):
        s = scriptmd.parse_sentence("a", "[有意なら]{yes}次に[伸び]{q2}が", 1)
        self.assertEqual(s.text, "有意なら次に伸びが")
        self.assertEqual([(c.name, c.offset) for c in s.cues], [("yes", 0), ("q2", 6)])

    def test_word_time(self):
        words = [{"t": 0.1, "d": 0.2, "w": "まず"}, {"t": 0.4, "d": 0.3, "w": "クリック"}, {"t": 0.8, "d": 0.2, "w": "率"}]
        self.assertEqual(tts.word_time("まずクリック率", words, 2), 0.4)
        self.assertEqual(tts.word_time("まずクリック率", words, 6), 0.8)


class Check(unittest.TestCase):
    def test_committed_scripts_pass(self):
        for p in check_script.all_scripts(ROOT):
            with self.subTest(p.parent.name):
                issues = check_script.check_script(scriptmd.parse(p), NG)
                self.assertEqual([i.fmt(p) for i in issues if i.severity == "block"], [])
                self.assertEqual([i.rule for i in issues if i.rule.startswith("timeline")], [])

    def test_ok(self):
        self.assertEqual(rules(OK), [])

    def test_gate(self):
        got = rules(OK.replace("", ""), status="draft")
        self.assertIn(("block", "gate-status"), got)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "script.md"
            p.write_text("---\naudience: TODO\n---\n" + OK, encoding="utf-8")
            got = [(i.severity, i.rule) for i in check_script.check_script(scriptmd.parse(p), NG)]
        self.assertGreaterEqual(got.count(("block", "gate-missing")), 4)   # action・minutes・voice・status が無い、audience が未確定

    def test_ghost_body_and_missing_sentences(self):
        self.assertIn(("block", "ghost-body"), rules(OK, status="ghost"))
        outline_only = "\n".join(line for line in OK.splitlines() if not line.startswith("- "))
        self.assertEqual(rules(outline_only, status="ghost"), [])
        self.assertIn(("block", "sentence-missing"), rules(outline_only))

    def test_names_must_not_repeat(self):
        got = rules(OK.replace("{recap_1}", "{hook_q}").replace("- r1:", "- h1:").replace("## recap", "## hook"))
        for r in ("cue-duplicate", "sentence-id", "scene-id"):
            self.assertIn(("block", r), got)

    def test_screen_rules(self):
        got = rules(OK.replace("形: 問い", "形: 流れ").replace("形: まとめ", "形: 並び"))
        self.assertIn(("warning", "question-missing"), got)
        self.assertIn(("warning", "recap-missing"), got)
        three = OK.replace("- h1: 締めは、[遅れない]{hook_q}でしょうか。", "- h1: 締めは遅れます。\n- h2: 照合を足します。\n- h3: 減ります。")
        self.assertIn(("warning", "cue-missing"), rules(three))
        long = OK.replace("を見ます。", "を見て、" + "仕訳の数と金額と取引先の名前" * 2 + "を確認します。")
        self.assertIn(("warning", "sentence-long"), rules(long))

    def test_words_use_the_slides_dictionary(self):
        got = rules(OK.replace("照合の結果]{recap_1}を見ます", "照合の結果]{recap_1}を確かめます。どちらにするか決めてください"))
        self.assertIn(("warning", "wording"), got)
        self.assertIn(("warning", "asks-decision"), got)

    def test_approved_outline_changed(self):
        changed = OK.replace("一言: 照合の結果を先に見る", "一言: 照合の結果だけを見る")
        self.assertIn(("warning", "approved-outline-changed"), rules(changed, baseline=OK))
        again = changed + "\n<!-- reapproved: 本人「一言を直して」 2026-12-15 -->\n"
        self.assertNotIn(("warning", "approved-outline-changed"), rules(again, baseline=OK))

    def test_timeline_stale(self):
        with tempfile.TemporaryDirectory() as d:
            dst = Path(d) / SAMPLE.name
            dst.mkdir()
            for f in ("script.md", "timeline.json"):
                shutil.copy(SAMPLE / f, dst / f)
            s = scriptmd.parse(dst / "script.md")
            self.assertEqual(check_script.timeline_issues(s), [])
            p = dst / "script.md"
            p.write_text(p.read_text(encoding="utf-8").replace("上から順に見ます。", "上から順に見ていきます。"), encoding="utf-8")
            self.assertEqual([i.rule for i in check_script.timeline_issues(scriptmd.parse(p))], ["timeline-stale"])

    def test_hook_blocks_a_changed_script(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            v = repo / "videos/2026-12-15-x"
            v.mkdir(parents=True)
            (v / "script.md").write_text(HEAD.format(status="ghost") + OK, encoding="utf-8")   # 承認の前に文を書いた
            out = subprocess.run([sys.executable, str(SCRIPTS / "check_script.py"), "--hook"], cwd=repo,
                                 input=json.dumps({"cwd": str(repo), "session_id": "test-explainer-hook"}),
                                 capture_output=True, text=True, timeout=60)
            res = json.loads(out.stdout)
            self.assertEqual(res["decision"], "block")
            self.assertIn("ghost-body", res["reason"])
            (v / "script.md").write_text(HEAD.format(status="approved") + OK, encoding="utf-8")
            out = subprocess.run([sys.executable, str(SCRIPTS / "check_script.py"), "--hook"], cwd=repo,
                                 input=json.dumps({"cwd": str(repo), "session_id": "test-explainer-hook"}),
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(out.stdout.strip(), "")


class Skill(unittest.TestCase):
    def test_skill_points_to_shared_rules(self):
        text = (ROOT / ".claude/skills/explainer/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("shared/screen_rules.md", text)
        self.assertIn("explainer/scripts/check_script.py", text)
        self.assertIn("--hook", text)
        for p in ("shared/screen_rules.md", "videos/README.md", ".claude/skills/explainer/references/script_format.md"):
            self.assertTrue((ROOT / p).is_file(), p)

    @unittest.skipUnless(shutil.which("node"), "node が無い")
    def test_new_copies_template_and_registers(self):
        with tempfile.TemporaryDirectory() as d:
            v = Path(d) / "videos"
            shutil.copytree(ROOT / "videos/_template", v / "_template")
            (v / "scripts").mkdir()
            (v / "src").mkdir()
            shutil.copy(ROOT / "videos/scripts/new.mjs", v / "scripts/new.mjs")
            shutil.copy(ROOT / "videos/src/videos.ts", v / "src/videos.ts")
            out = subprocess.run(["node", "scripts/new.mjs", "2026-12-20-x-y"], cwd=v, capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr)
            reg = (v / "src/videos.ts").read_text(encoding="utf-8")
            self.assertIn('import v_2026_12_20_x_y from "../2026-12-20-x-y";', reg)
            self.assertIn("  v_2026_12_20_x_y,\n];", reg)
            self.assertIn('id: "2026-12-20-x-y"', (v / "2026-12-20-x-y/index.tsx").read_text(encoding="utf-8"))
            self.assertNotEqual(subprocess.run(["node", "scripts/new.mjs", "bad"], cwd=v, capture_output=True).returncode, 0)


if __name__ == "__main__":
    unittest.main()
