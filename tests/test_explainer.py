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

os.environ["TOOL_DOCS_NG_WORDS"] = os.path.join(tempfile.gettempdir(), "tool-docs-tests-no-user-ng.md")
os.environ.setdefault("TOOL_DOCS_RULE_LOG", "off")          # 規則の記録に、テストの検査を混ぜない
ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / ".claude/skills/explainer/scripts"
sys.path[:0] = [str(SCRIPTS), str(ROOT / "shared")]
import asr  # noqa: E402
import check_script  # noqa: E402
import script_from_deck  # noqa: E402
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


class Acceptance(unittest.TestCase):
    def test_scenes_are_checked_like_slides(self):
        with tempfile.TemporaryDirectory() as d:
            dst = Path(d) / SAMPLE.name
            dst.mkdir()
            for f in ("script.md", "timeline.json"):
                shutil.copy(SAMPLE / f, dst / f)
            s = scriptmd.parse(dst / "script.md")
            shots = check_script.scene_shots(s)
            self.assertEqual([n for n, _ in shots], [f"scene-{i:02d}" for i in range(1, 6)])
            tl = json.loads((dst / "timeline.json").read_text(encoding="utf-8"))
            self.assertTrue(all(sec < sc["end"] for (_, sec), sc in zip(shots, tl["scenes"])))
            check_script.write_standalone(s)
            text = (dst / "_check/standalone/scene-02.md").read_text(encoding="utf-8")
            self.assertIn("## 判断の順番", text)
            self.assertIn("まずクリック率の差が有意か。", text)          # 合図の印は外す
            self.assertNotIn("一言", text)                              # 骨子は読み手に見せない
            warns, _ = check_script.accept(s)
            self.assertTrue(any("slide-reader の返事が無い場面: hook・flow・rank・steps・recap" in w for w in warns))
            png = dst / "_check/scene-01.png"
            png.write_bytes(b"png-1")
            u = check_script.scene_units(s)[0]
            out = dst / "_check/standalone"
            (out / "scene-01.reader.md").write_text(f"場面 scene-01（版 {u.version}）\n判定: 通じる\n", encoding="utf-8")
            (out / "scene-01.glance.md").write_text(f"版 {u.glance_version}\nこの枚が言っていること: 3段で判断する\n"
                                                    "一言との照合: 一致\n", encoding="utf-8")
            warns, lines = check_script.accept(s)
            self.assertFalse(any("hook" in w for w in warns))
            self.assertIn("場面1 hook 一言「判断は3つの段で見る」／PNG だけの読み手「3段で判断する」", "\n".join(lines))
            png.write_bytes(b"png-2")                                   # 場面の絵を直したら見せ直す
            warns, _ = check_script.accept(s)
            self.assertTrue(any("返事が今の場面より古い場面: hook" in w for w in warns))

    def test_asr_differences(self):
        self.assertEqual(asr.norm("有意でなければ、Aのまま。"), "有意でなければaのまま")
        self.assertEqual(asr.diffs(asr.norm("次に粗利。"), asr.norm("次にあらり。")), ["粗利→あらり"])


class FromDeck(unittest.TestCase):
    def test_draft_from_the_sample_deck(self):
        with tempfile.TemporaryDirectory() as d:
            dst = Path(d) / "v"
            out = subprocess.run([sys.executable, str(SCRIPTS / "script_from_deck.py"),
                                  str(ROOT / "decks/2026-12-14-model-switch/index.qmd"), str(dst)], capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr)
            s = scriptmd.parse(dst / "script.md")
            self.assertEqual(s.status, "ghost")
            self.assertEqual([sc.id for sc in s.scenes], [f"slide0{i}" for i in range(1, 6)])
            self.assertEqual([sc.label for sc in s.scenes], ["問い", "判断の順番", "評価と実測", "数字で判断", "まとめ"])
            self.assertEqual(s.scenes[0].fields["形"][1], "問い")
            self.assertEqual(s.scenes[-1].fields["形"][1], "まとめ")
            self.assertEqual(s.scenes[1].fields["一言"][1], "有意か、1割以上か、コストの順に止まる")   # 枚の takeaway
            self.assertTrue(all(not sc.sentences for sc in s.scenes))                        # ノートの文はコメントの中
            text = (dst / "script.md").read_text(encoding="utf-8")
            self.assertIn("- s02_2: まずクリック率の差が有意か。", text)                         # （クリック）を外して文に分ける
            self.assertNotIn("クリック）", text)
            self.assertIn("source: decks/2026-12-14-model-switch/index.qmd @ ", text)
            got = {(i.severity, i.rule) for i in check_script.check_script(s, NG)}
            self.assertNotIn(("block", "ghost-body"), got)
            self.assertIn(("block", "placeholder"), got)          # 問いと動画の長さは本人と決める
            self.assertIn(("block", "gate-minutes"), got)
            # 書いた台本は上書きしない（雛形のままなら上書きする）
            again = subprocess.run([sys.executable, str(SCRIPTS / "script_from_deck.py"),
                                    str(ROOT / "decks/2026-12-14-model-switch/index.qmd"), str(dst)], capture_output=True, text=True)
            self.assertEqual(again.returncode, 2)

    def test_inline_code_in_titles(self):
        s = script_from_deck.draft(ROOT / "decks/2026-10-25-gsap-demo/index.qmd")
        self.assertIn("オフライン評価で1位の…は、実測では…に抜かれた", s)
        self.assertNotIn("{python}", s)

    def test_sentences(self):
        notes = [(1, "（クリック）まず差を見ます。（クリック）次に区間。"), (2, "最後にコスト！")]
        self.assertEqual(script_from_deck.sentences(notes), ["まず差を見ます。", "次に区間。", "最後にコスト！"])


class Skill(unittest.TestCase):
    def test_check_video_script(self):
        sh = SCRIPTS / "check_video.sh"
        self.assertTrue(os.access(sh, os.X_OK))
        self.assertEqual(subprocess.run(["sh", "-n", str(sh)], capture_output=True).returncode, 0)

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
            self.assertIn("  v_2026_12_20_x_y,\n  ...LOCAL,\n];", reg)   # 外の動画（LOCAL）は最後のまま
            self.assertIn('id: "2026-12-20-x-y"', (v / "2026-12-20-x-y/index.tsx").read_text(encoding="utf-8"))
            self.assertNotEqual(subprocess.run(["node", "scripts/new.mjs", "bad"], cwd=v, capture_output=True).returncode, 0)


if __name__ == "__main__":
    unittest.main()
