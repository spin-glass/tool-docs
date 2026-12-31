"""doc-rules スキル（スライド・設計書・解説動画のほかの文書）の検査：PR Description の形と語、gh pr create の前のフック、
スキルをリンクするスクリプト。例は架空のもの。

    python3 -m unittest tests.test_doc_rules -v
"""
import json
import os
import subprocess
import sys
import tempfile
# 利用者ごとの辞書（~/.config/tool-docs/ng_words.md）を読まない。手元の設定で結果を変えない（子のプロセスにも効く）
os.environ["TOOL_DOCS_NG_WORDS"] = os.path.join(tempfile.gettempdir(), "tool-docs-tests-no-user-ng.md")
os.environ.setdefault("TOOL_DOCS_RULE_LOG", "off")          # 規則の記録に、テストの検査を混ぜない
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / ".claude/skills/doc-rules/scripts"
for d in ("shared", ".claude/skills/slides/scripts", ".claude/skills/doc-rules/scripts"):
    sys.path.insert(0, str(ROOT / d))
import textcheck  # noqa: E402
import lint_slides as lint  # noqa: E402
import check_text  # noqa: E402
import pr_hook  # noqa: E402

NG = textcheck.load_ng_words(textcheck.NG_WORDS_FILE, doc_type="pr")
GOOD_TITLE = "一覧の並び順を受付日の新しい順にする"
GOOD = """## 何を変えたか

請求書の一覧の並び順を、受付日の新しい順にした。今までは受付番号の順だった。

## なぜ

経理課が毎朝いちばん新しい請求書から処理する。受付番号の順では、月をまたぐと新しいものが下に来ていた。

## 確認したこと

- `make test` を実行し、42件が通った
- 一覧の画面で、12月の請求書が11月より上に出ることを見た

## 確認していないこと

- 1万件を超える一覧での表示の速さ

## 影響と戻し方

並び順だけが変わる。戻すときはこの PR を revert する。
"""


def rules(body: str, title: str | None = GOOD_TITLE, ng=NG) -> list[tuple[str, str]]:
    return [(f.severity, f.rule) for f in check_text.check_pr(title, body, ng)]


class PullRequest(unittest.TestCase):
    def test_good_description_is_clean(self):
        self.assertEqual(rules(GOOD), [])

    def test_empty_body_is_blocked(self):
        self.assertEqual(rules(""), [("block", "pr-empty")])
        self.assertEqual(rules("<!-- ここに説明を書く -->\n\n"), [("block", "pr-empty")])

    def test_heading_without_content(self):
        """見出しだけの節。下の段の見出しが続くもの（節の中に小節がある）は出さない。"""
        body = GOOD.replace("- 1万件を超える一覧での表示の速さ\n", "")
        found = check_text.check_pr(GOOD_TITLE, body, NG)
        self.assertEqual([(f.rule, f.line) for f in found], [("pr-empty-section", 14)])
        nested = "## 何を変えたか\n\n### 画面\n\n並び順を変えた。テストは通った。\n"
        self.assertEqual(rules(nested), [])
        self.assertIn(("warning", "pr-empty-section"), rules("## 何を変えたか\n\n並び順を変えた。テストは通った。\n\n## メモ\n"))

    def test_missing_verification(self):
        self.assertEqual(rules("請求書の一覧の並び順を、受付日の新しい順にした。\n"), [("warning", "pr-verify")])
        self.assertEqual(rules("請求書の一覧の並び順を、受付日の新しい順にした。画面で動作を見た。\n"), [])

    def test_vague_title(self):
        for title in ("修正", "fix", "Update", "slides: 修正", "fix(lint): 対応", "[WIP] wip", "Fix bug."):
            with self.subTest(title=title):
                self.assertIn(("warning", "pr-title-vague"), rules(GOOD, title))
        for title in (GOOD_TITLE, "slides: 見出しの字数の上限を40字にする", "Fix the sort order of the invoice list"):
            with self.subTest(title=title):
                self.assertEqual(rules(GOOD, title), [])
        self.assertEqual(rules(GOOD, None), [])            # 題を渡さなければ題は見ない（gh pr edit --body だけ、など）

    def test_wording_in_title_and_body(self):
        """職場で使わない言い方は、題でも本文でも warning。直した文は出ない（受信箱 #22）。"""
        self.assertEqual(rules(GOOD.replace("処理する", "確かめる")), [("warning", "wording")])
        self.assertEqual(rules(GOOD, "取り込みの失敗を担当者に知らせる"), [("warning", "wording")])
        self.assertEqual(rules(GOOD, "取り込みの失敗を担当者に通知する"), [])

    def test_code_urls_and_comments_are_not_checked(self):
        """コードの囲み・インラインコード・URL・HTML のコメントの中の語は見ない。"""
        body = GOOD + ("\n```sh\n# TODO 置き場を確かめる\nmake check\n```\n\n設定の名前は `置き場` のまま。\n"
                       "<!-- TODO: レビューの前に消す。受け口 -->\n参考 https://example.com/知らせ/TODO\n")
        self.assertEqual(rules(body), [])
        self.assertEqual(rules(GOOD + "\n残りは TODO として持つ。\n"), [("warning", "placeholder")])

    def test_messages_say_how_to_fix(self):
        found = check_text.check_pr(GOOD_TITLE, GOOD.replace("処理する", "確かめる"), NG)
        self.assertIn("普通の言い方にする", found[0].message)
        self.assertEqual(found[0].fmt("body.md").split()[:2], ["WARNING", "body.md:7"])
        title = check_text.check_pr("修正", GOOD, NG)[0]
        self.assertTrue(title.fmt("body.md").startswith("WARNING body.md:題 pr-title-vague:"))

    def test_user_words_reach_pull_requests_only_when_scoped(self):
        """利用者の辞書の語は、囲みに pr か * と書いたものだけが PR Description に効く（block）。"""
        ng = textcheck.load_ng_words(None, user=ROOT / "tests/fixtures/user_ng_words.md", doc_type="pr")
        body = GOOD + "\n使わない語、返事だけの禁句、公開しない社名、全部の禁句。\n"
        self.assertEqual(rules(body, ng=ng), [("block", "banned-word"), ("block", "banned-word")])
        self.assertEqual(rules(body), [])


class CommandLine(unittest.TestCase):
    def run_cli(self, *args: str, stdin: str | None = None):
        return subprocess.run([sys.executable, str(SCRIPTS / "check_text.py"), *args], input=stdin, capture_output=True, text=True)

    def test_exit_code_and_output(self):
        d = Path(tempfile.mkdtemp())
        (d / "ok.md").write_text(GOOD, encoding="utf-8")
        r = self.run_cli("--type", "pr", "--title", GOOD_TITLE, str(d / "ok.md"))
        self.assertEqual((r.returncode, r.stdout.count("\n")), (0, 1), r.stdout + r.stderr)
        self.assertIn("block 0 / warning 0", r.stdout)
        r = self.run_cli("--type", "pr", "--title", "修正", "-", stdin="")
        self.assertEqual(r.returncode, 2)
        self.assertIn("BLOCK   （標準入力）:1 pr-empty", r.stdout)
        self.assertIn("WARNING （標準入力）:題 pr-title-vague", r.stdout)

    def test_plain_text_matches_lint_text(self):
        """--type を付けなければ、そのほかの文として語の検査だけ（lint_slides.py --text と同じ規則と行）。"""
        d = Path(tempfile.mkdtemp())
        (d / "sheet.md").write_text("# 見出し\n\n集計を請求データと照らす。\nこちらで決めます。\n", encoding="utf-8")
        ng = textcheck.load_ng_words(textcheck.NG_WORDS_FILE, doc_type="text")
        mine = [(f.severity, f.line, f.rule) for f in check_text.check("text", (d / "sheet.md").read_text(encoding="utf-8"), None, ng)]
        theirs = [(i.severity, i.line, i.rule) for i in lint.check_text(d / "sheet.md", ng)]
        self.assertEqual(sorted(mine), sorted(theirs))
        self.assertEqual(sorted(r for _, _, r in mine), ["tone", "wording"])


class Hook(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        pr_hook.SEEN_DIR = self.dir / "seen"
        (self.dir / "ok.md").write_text(GOOD, encoding="utf-8")
        (self.dir / "bad.md").write_text("受け口の置き場を変えた。\n", encoding="utf-8")

    def decide(self, command: str, session: str = "s1") -> tuple[int, str]:
        return pr_hook.decide({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(self.dir), "session_id": session})

    def test_other_commands_pass(self):
        for cmd in ("ls -la", "git push -u origin feat/x", "gh pr view 12", "gh pr list", "echo 'gh pr created'"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.decide(cmd), (0, ""))
        self.assertEqual(pr_hook.decide({"tool_name": "Edit", "tool_input": {"file_path": "x"}}), (0, ""))

    def test_good_description_passes(self):
        self.assertEqual(self.decide(f'gh pr create --title "{GOOD_TITLE}" --body-file ok.md'), (0, ""))
        self.assertEqual(self.decide(f'git push && gh pr create -t "{GOOD_TITLE}" -F {self.dir}/ok.md --base main'), (0, ""))

    def test_block_always_stops(self):
        for _ in range(2):
            code, msg = self.decide('gh pr create --title "一覧を直す" --body ""')
            self.assertEqual(code, 2)
            self.assertIn("pr-empty", msg)

    def test_warnings_stop_once_per_body(self):
        cmd = f'gh pr create --title "{GOOD_TITLE}" --body-file bad.md'
        code, msg = self.decide(cmd)
        self.assertEqual(code, 2)
        self.assertIn("wording", msg)
        self.assertIn("もう一度実行すれば通る", msg)
        self.assertEqual(self.decide(cmd), (0, ""))                    # 同じ題と本文の2回目は通す
        self.assertEqual(self.decide(cmd, session="s2")[0], 2)         # 別のセッションでは、また1回目
        (self.dir / "bad.md").write_text("受け口の置き場を変えた。テストは通った。\n", encoding="utf-8")
        self.assertEqual(self.decide(cmd)[0], 2)                       # 本文を変えたら、また1回目

    def test_heredoc_body_with_quotes(self):
        cmd = ("git push -u origin x && gh pr create --title \"一覧を直す\" --body \"$(cat <<'EOF'\n## 概要\n\n"
               "受け口を \"新しい\" 置き場へ移した。it's done\n\nEOF\n)\"")
        code, msg = self.decide(cmd)
        self.assertEqual(code, 2)
        self.assertIn("`受け口`", msg)
        self.assertIn("`置き場`", msg)

    def test_edit_is_checked_when_it_has_a_body(self):
        self.assertEqual(self.decide("gh pr edit 12 --body-file bad.md")[0], 2)
        self.assertEqual(self.decide("gh pr edit 12 --add-label bug"), (0, ""))
        self.assertEqual(self.decide('gh pr edit 12 --title "修正"'), (0, ""))       # 題だけの変更は見ない

    def test_relative_body_file_after_cd(self):
        """`cd <フォルダ> && gh pr create --body-file 本文.md` の相対パスは、cd の先から読む（フックの cwd はセッションの場所）。"""
        sub = self.dir / "repo with space"
        sub.mkdir()
        (sub / "body.md").write_text("", encoding="utf-8")
        for cd in (f'cd "{sub}"', f"cd '{sub}'", "cd 'repo with space'"):
            with self.subTest(cd=cd):
                code, msg = self.decide(f'{cd} && git push -q && gh pr create --title "一覧を直す" --body-file body.md')
                self.assertEqual(code, 2, msg)
                self.assertIn("pr-empty", msg)
        self.assertEqual(self.decide('cd "$REPO" && gh pr create --title "一覧を直す" --body-file body.md'), (0, ""))

    def test_unreadable_forms_pass(self):
        for cmd in ("gh pr create --fill", "gh pr create --web", 'gh pr create --title "$T" --body "$BODY"',
                    "gh pr create --title x --body-file -", "gh pr create --title x --body-file no-such-file.md"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.decide(cmd), (0, ""))

    def test_script_reads_json_and_fails_open(self):
        hook = str(SCRIPTS / "pr_hook.py")
        env = dict(os.environ, TMPDIR=str(self.dir))
        data = {"tool_name": "Bash", "tool_input": {"command": 'gh pr create --title "一覧を直す" --body ""'}, "cwd": str(self.dir)}
        r = subprocess.run([sys.executable, hook], input=json.dumps(data), capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 2)
        self.assertIn("BLOCK   PR:1 pr-empty", r.stderr)
        r = subprocess.run([sys.executable, hook], input="これは JSON ではない", capture_output=True, text=True, env=env)
        self.assertEqual((r.returncode, r.stderr), (0, ""))


class Skill(unittest.TestCase):
    def test_skill_lists_every_doc_type_it_checks(self):
        """台帳の種類のうち、このスキルの検査が見るもの（pr・text）は、SKILL.md の表に行がある。"""
        text = (ROOT / ".claude/skills/doc-rules/SKILL.md").read_text(encoding="utf-8")
        doc_types = textcheck.load_rules()[0]
        for t, row in doc_types.items():
            if "check_text.py" in row["検査"]:
                self.assertIn(f"| `{t}` |", text, t)
        self.assertIn("references/pr.md", text)
        self.assertTrue((ROOT / ".claude/skills/doc-rules/references/pr.md").is_file())

    def test_hook_in_frontmatter_points_to_the_script(self):
        text = (ROOT / ".claude/skills/doc-rules/SKILL.md").read_text(encoding="utf-8")
        front = text.split("---")[1]
        self.assertIn("PreToolUse", front)
        self.assertIn("doc-rules/scripts/pr_hook.py", front)


class LinkScript(unittest.TestCase):
    def run_link(self, home: Path, *args: str):
        env = dict(os.environ, CLAUDE_HOME=str(home))
        return subprocess.run(["bash", str(ROOT / "scripts/link_skills.sh"), *args], capture_output=True, text=True, env=env)

    def test_links_are_created_once_and_conflicts_are_left_alone(self):
        home = Path(tempfile.mkdtemp())
        r = self.run_link(home, "--list")
        self.assertIn("未リンク  skills/doc-rules", r.stdout)
        self.assertFalse((home / "skills").exists())                   # --list は何も変えない
        r = self.run_link(home, "doc-rules", "slide-reader")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((home / "skills/doc-rules").resolve(), (ROOT / ".claude/skills/doc-rules").resolve())
        self.assertTrue((home / "agents/slide-reader.md").is_symlink())
        self.assertFalse((home / "skills/slides").exists())            # 名前を指定したものだけ
        self.assertIn("そのまま  skills/doc-rules", self.run_link(home, "doc-rules").stdout)
        (home / "skills/slides").mkdir()
        r = self.run_link(home)
        self.assertEqual(r.returncode, 1)
        self.assertIn("別のものがある  skills/slides", r.stdout)
        self.assertFalse((home / "skills/slides").is_symlink())
        self.assertTrue((home / "skills/design-doc").is_symlink())

    def test_links_from_before_the_rename_are_reported_and_left_alone(self):
        """改名前（tool-slides）のフォルダを指すリンクと、tool-slides という名前のリンクは、表示するだけで触らない。"""
        home = Path(tempfile.mkdtemp())
        (home / "skills").mkdir()
        (home / "agents").mkdir()
        old_dir = "/nonexistent/dev/tool/tool-slides/.claude"
        (home / "skills/slides").symlink_to(f"{old_dir}/skills/slides")              # 改名前のフォルダを指す（切れている）
        (home / "agents/slide-reader.md").symlink_to(f"{old_dir}/agents/slide-reader.md")
        (home / "skills/tool-slides").symlink_to(ROOT / ".claude/skills/slides")     # 名前が改名前
        (home / "skills/other").symlink_to("/nonexistent/elsewhere/other")           # 関係のないリンクは出さない
        for args in (("--list",), ()):
            r = self.run_link(home, *args)
            self.assertIn(f"改名前のリンク  skills/slides → {old_dir}/skills/slides", r.stdout)
            self.assertIn("改名前のリンク  agents/slide-reader.md → ", r.stdout)
            self.assertIn("改名前のリンク  skills/tool-slides → ", r.stdout)
            self.assertNotIn("skills/other", r.stdout)
            self.assertEqual(os.readlink(home / "skills/slides"), f"{old_dir}/skills/slides")   # 触らない
            self.assertTrue((home / "skills/tool-slides").is_symlink())
        self.assertNotIn("改名前のリンク", self.run_link(Path(tempfile.mkdtemp())).stdout)


if __name__ == "__main__":
    unittest.main()
