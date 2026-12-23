"""shared/（スライドと解説動画で共有する仕組み）を確かめる。語の検査・前段の項目・検収の記録が、スライドの lint と
同じ結果を返し、動画の単位（場面）でも使えること。

    .venv/bin/python -m unittest tests.test_shared -v
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["TOOL_DOCS_NG_WORDS"] = os.path.join(tempfile.gettempdir(), "tool-docs-tests-no-user-ng.md")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "shared"))
sys.path.insert(0, str(ROOT / ".claude/skills/slides/scripts"))
import acceptance  # noqa: E402
import brand  # noqa: E402
import brief  # noqa: E402
import lint_slides as lint  # noqa: E402
import textcheck  # noqa: E402

NG = textcheck.load_ng_words(textcheck.NG_WORDS_FILE)


class UserDictionary(unittest.TestCase):
    """利用者ごとの辞書とフォントの保存先。新しい名前（tool-docs）を先に見て、無ければ改名前（tool-slides）を使う。"""

    def ng_file(self, home: Path, **env: str) -> Path:
        with mock.patch.dict(os.environ, {"HOME": str(home), **env}):
            for k in ("TOOL_DOCS_NG_WORDS", "TOOL_SLIDES_NG_WORDS"):
                if k not in env:
                    os.environ.pop(k, None)
            return textcheck.user_ng_file()

    def test_new_place_first_then_old(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            new, old = (home / ".config" / n / "ng_words.md" for n in ("tool-docs", "tool-slides"))
            self.assertEqual(self.ng_file(home), new)                      # どちらも無い：新しい場所
            old.parent.mkdir(parents=True)
            old.write_text("```ng:banned\nダミー語\n```\n", encoding="utf-8")
            self.assertEqual(self.ng_file(home), old)                      # 改名前の場所だけ
            self.assertEqual(self.ng_file(home, TOOL_SLIDES_NG_WORDS="/x/old.md"), Path("/x/old.md"))
            new.parent.mkdir(parents=True)
            new.write_text("", encoding="utf-8")
            self.assertEqual(self.ng_file(home), new)                      # 両方ある：新しい場所
            self.assertEqual(self.ng_file(home, TOOL_SLIDES_NG_WORDS="/x/old.md"), Path("/x/old.md"))
            self.assertEqual(self.ng_file(home, TOOL_SLIDES_NG_WORDS="/x/old.md", TOOL_DOCS_NG_WORDS="/x/new.md"), Path("/x/new.md"))

    def test_old_place_still_blocks_in_the_checker(self):
        # 改名前の辞書しか無い端末で、検査のコマンドがその語を止める
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            ng = home / ".config" / "tool-slides" / "ng_words.md"
            ng.parent.mkdir(parents=True)
            ng.write_text("```ng:banned\nダミー語\n```\n", encoding="utf-8")
            doc = home / "a.md"
            doc.write_text("この文にはダミー語が入っている。\n", encoding="utf-8")
            env = {k: v for k, v in os.environ.items() if k not in ("TOOL_DOCS_NG_WORDS", "TOOL_SLIDES_NG_WORDS")}
            r = subprocess.run([sys.executable, str(ROOT / ".claude/skills/slides/scripts/lint_slides.py"), "--text", str(doc)],
                               capture_output=True, text=True, env={**env, "HOME": str(home)})
            self.assertIn("banned-word", r.stdout + r.stderr)
            self.assertNotEqual(r.returncode, 0)

    def test_font_cache_reuses_the_old_folder(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"HOME": d}):
            new, old = (Path(d) / ".cache" / n for n in ("tool-docs", "tool-slides"))
            self.assertEqual(brand.cache_dir(), new)
            old.mkdir(parents=True)
            self.assertEqual(brand.cache_dir(), old)
            new.mkdir()
            self.assertEqual(brand.cache_dir(), new)


class TextCheck(unittest.TestCase):
    def test_lint_uses_the_shared_checks(self):
        self.assertIs(lint.zen_len, textcheck.zen_len)
        self.assertIs(lint.strip_md, textcheck.strip_md)
        self.assertEqual(lint.NG_WORDS_FILE, textcheck.NG_WORDS_FILE)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "sheet.md"
            lines = ["前回の資料のとおり、どちらにするか決めてください。", "P群は「どちらにするか」と言った。", "普通の文。"]
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")
            got = [(i.severity, i.line, i.rule) for i in lint.check_text(p, NG)]
            want = [(sev, ln, rule) for ln, raw in enumerate(lines, 1)
                    for sev, rule, _ in textcheck.check_line(textcheck.clean(raw), NG)]
            self.assertEqual(sorted(got), sorted(want))
            rules = {r for _, _, r in got}
            self.assertTrue({"asks-decision", "audience-unseen", "coined-term"} <= rules)
            self.assertNotIn(("warning", 2, "asks-decision"), got)       # 「」の中は引用として見ない

    def test_user_dictionary_is_added(self):
        with tempfile.TemporaryDirectory() as d:
            user = Path(d) / "ng.md"
            user.write_text("```ng:banned\n使わない語\n```\n", encoding="utf-8")
            ng = textcheck.load_ng_words(None, user=user)
            self.assertIn(("block", "banned-word", "使わないと決めた語 `使わない語`"), textcheck.check_line("使わない語がある", ng))
            self.assertEqual(textcheck.check_line("使わない語がある", NG), [])


class Brief(unittest.TestCase):
    MISSING = "`{key}:` がない"

    def test_missing_placeholder_minutes_status(self):
        meta = {"audience": (2, "経理部長"), "action": (3, "TODO"), "minutes": (4, "1.5"), "status": (5, "draft")}
        got = brief.check(meta, ("audience", "action", "minutes", "status", "voice"), NG, self.MISSING)
        rules = [(r, ln) for _, ln, r, _ in got]
        self.assertIn(("gate-missing", 1), rules)             # voice が無い
        self.assertIn(("gate-missing", 3), rules)             # action が未確定
        self.assertIn(("gate-minutes", 4), rules)             # スライドの minutes は整数
        self.assertIn(("gate-status", 5), rules)
        self.assertIn("`voice:` がない", [m for _, _, _, m in got])
        rules = [r for _, _, r, _ in brief.check(meta, (), NG, self.MISSING, minutes_integer=False)]
        self.assertNotIn("gate-minutes", rules)              # 動画の長さは 1.5 分を許す

    def test_audience_scope_is_read_from_any_document(self):
        self.assertEqual(brief.audience_scope("# 題\n\n<!-- audience-scope: outside -->\n"), "outside")
        self.assertEqual(brief.audience_scope("# 題\n\n<!-- audience: 経理部 -->\n"), "")

    def test_reapprovals_need_words_and_date(self):
        text = "<!-- reapproved: 本人「場面を足して」 2026-12-14 -->\n<!-- reapproved: OK -->"
        self.assertEqual(brief.reapprovals(text), {"本人「場面を足して」 2026-12-14"})


class Acceptance(unittest.TestCase):
    def test_scene_units(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            v = acceptance.version("問い", "新しいモデルを出すか")
            units = [acceptance.Unit("hook", "場面1 hook", "scene-01", v, "全員に出していいかを問う", "大きな問い"),
                     acceptance.Unit("flow", "場面2 flow", "scene-02", acceptance.version("流れ"), "順に3つ見る", None)]
            acceptance.write_texts(out, "scene", [("scene-01", "a"), ("scene-02", "b")])
            warns, _ = acceptance.compare(units, out, unit="場面", stem_pattern="scene-NN")
            self.assertTrue(any("slide-reader の返事が無い場面: hook・flow" in w for w in warns))
            (out / "scene-01.reader.md").write_text(f"枚: scene-01（版 {v}）\n判定: 通じる\n", encoding="utf-8")
            (out / "scene-01.glance.md").write_text(f"版 {v}\nこの枚が言っていること: 全員に出すか\n一言との照合: 一致\n",
                                                    encoding="utf-8")
            acceptance.write_texts(out, "scene", [("scene-01", "a2")])     # 書き直しても返事は残す
            self.assertFalse((out / "scene-02.md").exists())
            warns, lines = acceptance.compare(units, out, unit="場面", stem_pattern="scene-NN")
            self.assertFalse(any("hook" in w for w in warns))
            self.assertIn("場面1 hook 一言「全員に出していいかを問う」／PNG だけの読み手「全員に出すか」", "\n".join(lines))
            self.assertIn("scene-NN.reader.md", lines[0])


if __name__ == "__main__":
    unittest.main()
