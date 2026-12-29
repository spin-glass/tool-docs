"""規則の記録（shared/rulelog.py）と集計（scripts/rule_report.py）。

    python3 -m unittest tests.test_rulelog -v
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "shared"), str(ROOT / "scripts")]
import rule_report  # noqa: E402
import rulelog  # noqa: E402

LINT = ROOT / ".claude/skills/slides/scripts/lint_slides.py"
BAD = "---\ntitle: t\n---\n\n## 受け口の見直し\n\n- 秘密の案件名を担当へ知らせる\n"


def rows(kind: str, rule: str, left: int, gone: int, sev: str = "warning") -> list[dict]:
    out = []
    for i in range(left + gone):
        out.append({"t": "2026-01-01T00:00", "type": kind, "doc": f"d{i}", "block": {}, "warning": {}, sev: {rule: 2}})
        if i >= left:
            out.append({"t": "2026-01-01T00:10", "type": kind, "doc": f"d{i}", "block": {}, "warning": {}})
    return out


class Record(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.log = self.dir / "state/hits.jsonl"
        for m in (mock.patch.dict(os.environ, {"TOOL_DOCS_RULE_LOG": str(self.log)}), mock.patch.object(rulelog, "_temporary", return_value=False)):
            m.start()
            self.addCleanup(m.stop)

    def test_fixed_rule_is_counted_as_gone(self):
        doc = self.dir / "案件X" / "index.qmd"
        rulelog.record("slides", doc, [("warning", "wording"), ("warning", "wording"), ("block", "placeholder")])
        rulelog.record("slides", doc, [("warning", "wording")])
        s = rulelog.summary(rulelog.read(self.log))
        self.assertEqual(s[("slides", "placeholder")], {"docs": 1, "gone": 1, "left": 0, "warning": 0})
        self.assertEqual(s[("slides", "wording")], {"docs": 1, "gone": 0, "left": 1, "warning": 1})

    def test_log_has_no_text_or_names(self):
        doc = self.dir / "秘密の案件" / "index.qmd"
        rulelog.record("slides", doc, [("warning", "wording")])
        rulelog.record("pr", Path("/tmp/x.md"), [], key="pr:秘密の題")
        text = self.log.read_text(encoding="utf-8")
        for secret in ("秘密", "index", str(self.dir)):
            self.assertNotIn(secret, text)
        self.assertEqual({tuple(sorted(json.loads(l))) for l in text.splitlines()}, {("block", "doc", "t", "type", "warning")})

    def test_templates_and_tests_are_not_recorded(self):
        for p in (ROOT / "decks/_template/index.qmd", ROOT / "tests/fixtures/violations.qmd"):
            rulelog.record("slides", p, [("warning", "wording")])
        self.assertFalse(self.log.exists())

    def test_finished_documents_are_not_recorded(self):
        """コミット済みで変更の無い文書は数えない。直し始めたら数える。"""
        git = lambda *a: subprocess.run(["git", "-C", str(self.dir), "-c", "user.name=t", "-c", "user.email=t@example.com", *a],  # noqa: E731
                                        check=True, capture_output=True)
        doc = self.dir / "index.qmd"
        doc.write_text("1", encoding="utf-8")
        git("init", "-q")
        rulelog.record("slides", doc, [("warning", "wording")])
        self.assertEqual(len(rulelog.read(self.log)), 1, "まだコミットしていない文書は数える")
        git("add", "index.qmd")
        git("commit", "-qm", "x")
        rulelog.record("slides", doc, [("warning", "wording")])
        self.assertEqual(len(rulelog.read(self.log)), 1)
        doc.write_text("2", encoding="utf-8")
        rulelog.record("slides", doc, [])
        self.assertEqual(len(rulelog.read(self.log)), 2)

    def test_big_log_is_rotated(self):
        with mock.patch.object(rulelog, "MAX_BYTES", 10):
            for i in range(3):
                rulelog.record("slides", self.dir / f"{i}.qmd", [("warning", "wording")])
        self.assertEqual(len(rulelog.read(self.log)), 2)        # 1つ前と今の分だけが残る

    def test_broken_lines_are_ignored(self):
        self.log.parent.mkdir(parents=True)
        self.log.write_text('こわれた行\n{"t": 1}\n', encoding="utf-8")
        self.assertEqual(rulelog.read(self.log), [])


class Checker(unittest.TestCase):
    def run_lint(self, log: str) -> tuple[int, str]:
        d = Path(tempfile.mkdtemp())
        (d / "index.qmd").write_text(BAD, encoding="utf-8")
        env = {**os.environ, "TOOL_DOCS_RULE_LOG": log}
        r = subprocess.run([sys.executable, str(LINT), str(d / "index.qmd")], capture_output=True, text=True, env=env)
        return r.returncode, r.stdout.replace(str(d), "") + r.stderr

    def test_unwritable_log_does_not_change_the_result(self):
        """記録が書けない場所でも、検査の出力と終了コードは変わらない。"""
        blocker = Path(tempfile.mkdtemp()) / "file"
        blocker.write_text("x", encoding="utf-8")
        with mock.patch.object(rulelog, "_temporary", return_value=False), \
                mock.patch.dict(os.environ, {"TOOL_DOCS_RULE_LOG": str(blocker / "sub/hits.jsonl")}):
            rulelog.record("slides", Path("/x/y.qmd"), [("warning", "wording")])          # 例外を出さない
        self.assertEqual(self.run_lint("off"), self.run_lint(str(blocker / "sub/hits.jsonl")))

    def test_temporary_files_are_not_recorded(self):
        log = Path(tempfile.mkdtemp()) / "hits.jsonl"
        self.run_lint(str(log))
        self.assertFalse(log.exists())


class Report(unittest.TestCase):
    def stop(self, *a, **k) -> list[str]:
        return rule_report.to_stop(rulelog.summary(rows(*a, **k)))

    def test_stop_needs_ten_documents_and_over_thirty_percent_left(self):
        self.assertEqual(len(self.stop("slides", "tone", left=4, gone=6)), 1)
        self.assertIn("10の文書で出て、4に残ったまま（40%）", self.stop("slides", "tone", left=4, gone=6)[0])
        self.assertEqual(self.stop("slides", "tone", left=3, gone=7), [])
        self.assertEqual(self.stop("slides", "tone", left=9, gone=0), [])
        self.assertEqual(self.stop("slides", "tone", left=10, gone=0, sev="block"), [], "block は止める候補にしない")

    def test_strengthen_when_the_same_point_came_twice(self):
        base = {"severity": "warning", "active": True}
        got = rule_report.to_strengthen({"a": {**base, "origin": "受信箱 #16・#40"}, "b": {**base, "origin": "受信箱 #22"},
                                         "c": {**base, "origin": "受信箱 #1・#2", "severity": "block"}, "d": {**base, "origin": "受信箱 #16・#16"}})
        self.assertEqual(len(got), 1)
        self.assertIn("a: 同じ趣旨の指摘が2回（#16・#40）", got[0])

    def test_quiet_when_there_is_nothing(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch.object(rule_report, "to_strengthen", return_value=[]):
            self.assertEqual(rule_report.main(["--log", str(Path(tempfile.mkdtemp()) / "none.jsonl")]), 0)
        self.assertEqual(len(out.getvalue().splitlines()), 1)
        self.assertIn("候補なし", out.getvalue())


if __name__ == "__main__":
    unittest.main()
