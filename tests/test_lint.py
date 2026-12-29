"""lint_slides.py の検査が fixtures で期待どおりに出ることを確認する。

    python3 -m unittest discover -s tests -v
"""
import re
import subprocess
import sys
import tempfile
import os  # noqa: E402
# 利用者ごとの辞書（~/.config/tool-docs/ng_words.md）を読まない。手元の設定で結果を変えない（子のプロセスにも効く）
os.environ["TOOL_DOCS_NG_WORDS"] = os.path.join(tempfile.gettempdir(), "tool-docs-tests-no-user-ng.md")
os.environ.setdefault("TOOL_DOCS_RULE_LOG", "off")          # 規則の記録に、テストの検査を混ぜない
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / ".claude/skills/design-doc/scripts"))
sys.path.insert(0, str(ROOT / ".claude/skills/slides/scripts"))
import claims  # noqa: E402
import lint_slides as lint  # noqa: E402

NG = lint.load_ng_words(lint.NG_WORDS_FILE)   # 利用者ごとの辞書は足さない（手元の設定で結果を変えない）


def rules(name: str, severity: str) -> list[str]:
    deck = lint.parse_deck(ROOT / "tests/fixtures" / name)
    return [i.rule for i in lint.check_deck(deck, NG) if i.severity == severity]


class Fixtures(unittest.TestCase):
    def test_violations(self):
        blocks = rules("violations.qmd", "block")
        for rule in ("gate-missing", "title-label", "bullets", "placeholder", "title-taigen", "code-lines",
                     "budget", "body-chars", "title-length", "title-missing"):
            self.assertIn(rule, blocks)
        warnings = rules("violations.qmd", "warning")
        for rule in ("hedge", "hedge-density", "buzzword", "preface"):
            self.assertIn(rule, warnings)

    def test_bullets_counted_per_column(self):
        """列（.column）に分けた枚は列ごとに数える。左右で対比する型は合計すると必ず上限を超えるため。"""
        deck = lint.parse_deck(ROOT / "tests/fixtures/bullets_columns.qmd")
        hits = {i.slide.index: i for i in lint.check_deck(deck, NG) if i.rule == "bullets"}
        self.assertNotIn(1, hits)                       # 左3つ・右3つ（合計6つ）は出さない
        self.assertIn(2, hits)                          # 1つの列に6つは出す
        self.assertEqual(hits[2].severity, "block")
        self.assertIn("合計は7", hits[2].message)

    def test_ghost_body(self):
        self.assertEqual(rules("ghost_with_body.qmd", "block"), ["ghost-body"])

    def test_images(self):
        self.assertEqual(sorted(rules("image_checks.qmd", "block")), ["hand-count", "image-missing"])
        warnings = [r for r in rules("image_checks.qmd", "warning")
                    if r not in ("type-missing", "audience-detail", "purpose-missing", "takeaway-missing",
                                 "question-missing", "recap-missing")]   # 型は test_slide_types、画面の決まりは test_screen_rules で見る
        self.assertEqual(sorted(warnings), ["fig-alt", "image-absolute", "image-alt", "pick-rule"])

    def test_hand_counts_in_image_decks(self):
        deck = lint.parse_deck(ROOT / "tests/fixtures/hand_counts.qmd")
        found = [i for i in lint.check_deck(deck, NG) if i.rule == "hand-count"]
        self.assertEqual(len(found), 1)                      # インライン式・「1枚ずつ」「1枚目」・タイトルは見ない
        self.assertIn("10枚", found[0].message)

    def test_slide_types(self):
        deck = lint.parse_deck(ROOT / "tests/fixtures/slide_types.qmd")
        found = {(i.rule, i.slide.index) for i in lint.check_deck(deck, NG) if i.rule.startswith(("type-", "inline-"))}
        self.assertEqual(found, {("type-markup", 2), ("type-unknown", 3), ("type-multiple", 4),
                                 ("type-missing", 5), ("inline-style", 6)})
        self.assertEqual(sorted(rules("slide_types.qmd", "block")), ["type-multiple", "type-unknown"])
        self.assertIn("種類: pair", lint.title_list(deck))

    def test_undefined_classes_and_cell_fig_size(self):
        deck = lint.parse_deck(ROOT / "tests/fixtures/classes_and_fig_size.qmd")
        found = [(i.rule, i.slide.index, i.message) for i in lint.check_deck(deck, NG)
                 if i.rule in ("class-undefined", "cell-fig-size")]
        self.assertEqual([(r, n) for r, n, _ in found], [("class-undefined", 1), ("cell-fig-size", 2)])
        self.assertIn(".e4", found[0][2])
        self.assertNotIn(".e2", found[0][2])                   # theme/custom.scss にある
        self.assertNotIn("nostretch", found[0][2])             # Quarto の組み込み
        self.assertIn("figsize", found[1][2])

    def test_committed_decks_use_defined_classes(self):
        for qmd in lint.all_decks(ROOT):
            with self.subTest(deck=qmd.parent.name):
                issues = lint.check_deck(lint.parse_deck(qmd), NG)
                self.assertEqual([i.fmt(qmd) for i in issues if i.rule in ("class-undefined", "cell-fig-size")], [])

    def test_committed_decks_choose_types(self):
        for qmd in lint.all_decks(ROOT):
            with self.subTest(deck=qmd.parent.name):
                issues = lint.check_deck(lint.parse_deck(qmd), NG)
                self.assertEqual([i.fmt(qmd) for i in issues if i.rule.startswith("type-")], [])

    def test_decided_by_is_optional_meta(self):
        deck = lint.parse_deck(ROOT / "tests/fixtures/image_checks.qmd")
        self.assertIn("decided-by", deck.meta)
        self.assertIn("決めた人", lint.title_list(deck))



def deck_text(body: str, budget: int = 2, status: str = "approved", action: str = "試す") -> str:
    return (f"---\ntitle: t\n---\n\n<!-- audience: 試し -->\n<!-- action: {action} -->\n<!-- minutes: 3 -->\n"
            f"<!-- budget: {budget} -->\n<!-- status: {status} -->\n\n" + body)


TWO = "## 一つ目の枚は短い事実を述べる\n\n<!-- type: text -->\n\n- 事実\n\n## 二つ目の枚も短い事実を述べる\n\n<!-- type: text -->\n\n- 事実\n"


class Feedback(unittest.TestCase):
    """2026-10-05 の利用者の指摘: <style> を字数に数える、承認後の budget・タイトルの変更、選ぶ枚の図、標本の宣言。"""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def write(self, text: str) -> Path:
        path = self.dir / "index.qmd"
        path.write_text(text, encoding="utf-8")
        return path

    def rules(self, path: Path, severity: str, baseline=None) -> list[str]:
        return [i.rule for i in lint.check_deck(lint.parse_deck(path), NG, baseline) if i.severity == severity]

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.dir, check=True, capture_output=True)

    def test_style_blocks_are_not_body_text(self):
        css = "\n".join(f".reveal .pair > div:nth-child({n}) {{ border-left: 6px solid #b35900; padding-left: 24px; }}"
                        for n in range(12))
        path = self.write(deck_text(TWO.replace("- 事実\n\n## 二つ目", f"- 事実\n\n<style>\n{css}\n</style>\n\n## 二つ目", 1)))
        deck = lint.parse_deck(path)
        self.assertNotIn("body-chars", self.rules(path, "block"))
        self.assertEqual(len(deck.slides[0].raw_html), 14)                  # <style>〜</style> は本文に入れない
        self.assertEqual(len(deck.slides[0].body), 1)

    def test_budget_and_titles_changed_after_approval(self):
        path = self.write(deck_text(TWO))
        self.git("init", "-q")
        self.git("add", ".")
        self.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-qm", "approved")
        three = TWO + "## 三つ目の枚を後から足した\n\n<!-- type: text -->\n\n- 事実\n"
        path.write_text(deck_text(three, budget=3), encoding="utf-8")
        base = lint.approved_baseline(path)
        self.assertIsNotNone(base)
        self.assertIn("budget-changed", self.rules(path, "block", base))
        self.assertIn("approved-title-changed", self.rules(path, "warning", base))
        path.write_text(deck_text(three, budget=3) + "\n<!-- reapproved: 本人「3枚目を足してよい」 2026-10-05 -->\n",
                        encoding="utf-8")
        self.assertNotIn("budget-changed", self.rules(path, "block", base))      # 承認し直した記録があれば止めない
        self.assertNotIn("approved-title-changed", self.rules(path, "warning", base))
        path.write_text(deck_text(three, budget=3) + "\n<!-- reapproved: 承認済み -->\n", encoding="utf-8")
        self.assertIn("budget-changed", self.rules(path, "block", base))         # 本人の原文と日付が無い記録は見ない

    def test_choice_deck_needs_evidence_on_the_last_slide(self):
        body = TWO.replace("## 二つ目の枚も短い事実を述べる", "## 案Bを選ぶ")
        path = self.write(deck_text(body, action="案Aと案Bのどちらを採るか選ぶ"))
        self.assertIn("action-evidence", self.rules(path, "warning"))
        table = body.replace("## 案Bを選ぶ\n\n<!-- type: text -->\n\n- 事実",
                             "## 案Bを選ぶ\n\n<!-- type: table -->\n\n| 案 | 誤り |\n|---|---|\n| A | 9 |\n| B | 4 |")
        path.write_text(deck_text(table, action="案Aと案Bのどちらを採るか選ぶ"), encoding="utf-8")
        self.assertNotIn("action-evidence", self.rules(path, "warning"))
        path.write_text(deck_text(body, action="次の資料で試す"), encoding="utf-8")
        self.assertNotIn("action-evidence", self.rules(path, "warning"))   # 選ぶデッキでなければ見ない

    def test_denominator_is_declared_on_every_slide_with_numbers(self):
        body = ('## 人手で分類し直した写真では、誤りが9枚だった {denominator="人手で分類し直した写真"}\n\n'
                "<!-- type: text -->\n\n- 事実\n\n"
                "## 全体の写真では、誤りが30枚だった\n\n<!-- type: text -->\n\n- 事実\n\n"
                "## 日付と出典だけの枚は数字の枚に入れない\n\n<!-- type: text -->\n\n- 2026-09-30 に集計\n\n"
                "[出典: 調査 2024]{.source}\n")
        path = self.write(deck_text(body, budget=3))
        deck = lint.parse_deck(path)
        self.assertEqual(deck.slides[0].denominator, "人手で分類し直した写真")
        self.assertEqual(deck.slides[0].title, "人手で分類し直した写真では、誤りが9枚だった")
        issues = [i for i in lint.check_deck(deck, NG) if i.rule == "denominator-missing"]
        self.assertEqual([i.slide.index for i in issues], [2])
        self.assertIn("標本: 人手で分類し直した写真", lint.title_list(deck))


# 出典がこのリポジトリの外にある主張で、出典の側の都合だけで出る block：記録した版の後に出典が変わった、出典が手元に無い。
# 引用した文が今の出典から消えた（quote-not-found のもう一方）は、主張の根拠が変わったので含めない
OUTSIDE_RE = re.compile(r"行目 (\S+): (?:source-changed: \S+ は rev \S+ の後に\d+回変わった|quote-not-found: 出典のファイルが無い)")


def outside_rows(deck_dir: Path) -> dict[str, dict[str, str]]:
    """主張の表のうち、出典がこのリポジトリの外にある行（id → 行）。"""
    f = deck_dir / "claims.csv"
    rows = claims.load(f) if f.is_file() else []
    return {r["id"]: r for r in rows if (src := claims._source(r, deck_dir)) and ROOT not in src.resolve().parents}


def split_outside(deck_dir: Path, blocks: list[str]) -> tuple[list[str], list[str]]:
    """block を (このリポジトリで直すもの, 外の出典の側の都合で出たもの) に分ける。"""
    ids = outside_rows(deck_dir)
    out = [b for b in blocks if (m := OUTSIDE_RE.search(b)) and m.group(1) in ids]
    return [b for b in blocks if b not in out], out


class Decks(unittest.TestCase):
    def test_committed_decks_pass(self):
        # 外の出典（ほかのリポジトリのノートなど）が後から更新されただけでは落とさず、表示する。このリポジトリの変更が
        # 原因ではなく、更新のたびに落ちると、ほかの失敗に気づけなくなるため。lint はこれまでどおり block にするので、
        # そのデッキを直す・描画するときには止まり、出典の読み直しを求める
        for qmd in lint.all_decks(ROOT):
            with self.subTest(deck=qmd.parent.name):
                issues = lint.check_deck(lint.parse_deck(qmd), NG)
                own, outside = split_outside(qmd.parent, [i.fmt(qmd) for i in issues if i.severity == "block"])
                self.assertEqual(own, [])
                if outside:
                    print(f"\nNOTE {qmd.parent.name}: 外の出典が変わったか手元に無い（主張{len(outside)}件）。"
                          f"出典を読み直して、claims.csv の quote・claim・rev を確認する\n  {outside[0]}", file=sys.stderr)

    def test_quotes_match_the_recorded_version(self):
        # 記録した版（rev）の出典に、引用した文がある。版は変わらないので、出典が後から更新されても結果は同じ
        checked = 0
        for qmd in lint.all_decks(ROOT):
            for cid, r in outside_rows(qmd.parent).items():
                src = claims._source(r, qmd.parent)
                if not (r.get("rev") and r.get("quote") and src.is_file()):
                    continue
                with self.subTest(deck=qmd.parent.name, claim=cid):
                    got = claims._git(src, "show", f"{r['rev']}:./{src.name}")
                    self.assertEqual(got.returncode, 0, got.stderr)
                    self.assertIn(claims._norm(r["quote"]), claims._norm(got.stdout))
                    checked += 1
        if not checked:
            self.skipTest("外の出典が手元に無い")

    def test_only_outside_updates_are_set_aside(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, deck = Path(tmp) / "src", Path(tmp) / "deck"
            repo.mkdir()
            deck.mkdir()

            def git(*args: str) -> str:
                return subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@example.com", "-c", "user.name=t", *args],
                                      capture_output=True, text=True, check=True).stdout.strip()

            doc = repo / "note.md"
            doc.write_text("## 結論\n\n夜間の一括処理で足りる。\n", encoding="utf-8")
            git("init", "-q")
            git("add", "-A")
            git("commit", "-q", "-m", "初版")
            rev = git("rev-parse", "--short", "HEAD")
            table = deck / "claims.csv"

            def check(path: Path = doc, rev: str = rev) -> tuple[list[str], list[str]]:
                table.write_text("id,doc,section,claim,status,evidence,owner,target,note,path,rev,quote\n"
                                 f"C1,ノート,結論,夜間の一括処理で足りる,方針,,,deck,,{path},{rev},夜間の一括処理で足りる。\n", encoding="utf-8")
                return split_outside(deck, claims.validate(claims.load(table), deck))

            self.assertEqual(check(), ([], []))
            doc.write_text(doc.read_text(encoding="utf-8") + "\n## 追記\n\n条件を足す。\n", encoding="utf-8")
            git("commit", "-q", "-am", "追記")
            own, outside = check()                                       # 追記だけ：分けて表示する
            self.assertEqual((own, len(outside)), ([], 1))
            own, outside = check(path=repo / "missing.md")               # 出典が手元に無い：分けて表示する
            self.assertEqual((own, len(outside)), ([], 1))
            self.assertEqual(len(check(rev="0000000")[0]), 1)            # 記録した版が無い：落とす
            doc.write_text("## 結論\n\n専用枠を契約する。\n", encoding="utf-8")
            git("commit", "-q", "-am", "結論を変える")
            own, _ = check()                                             # 引用した文が消えた：落とす
            self.assertTrue(any("quote-not-found" in e for e in own), own)


class Helpers(unittest.TestCase):
    def test_zen_len(self):
        self.assertEqual(lint.zen_len("犬6枚"), 2.5)

    def test_quoted_words_are_not_hedges(self):
        deck = lint.parse_deck(ROOT / "decks/2026-09-30-ai-slides-verbosity/index.qmd")
        self.assertNotIn("hedge", [i.rule for i in lint.check_deck(deck, NG)])


if __name__ == "__main__":
    unittest.main()


class DocumentDensity(unittest.TestCase):
    """density: document のデッキだけ、本文の量の上限を緩め、タイトルの体言止めを許す。宣言の無いデッキは変えない。"""

    BODY = "\n".join(f"- 経理課が{i}日目に保留の項目を確認し、読み誤りを台帳に記録する" for i in range(7))

    def deck(self, density: str) -> list:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "index.qmd"
            p.write_text(f"---\ntitle: 架空\n{density}---\n\n<!-- audience: 経理部 -->\n<!-- action: 読んで承認する -->\n"
                         "<!-- minutes: 5 -->\n<!-- budget: 1 -->\n<!-- status: approved -->\n\n"
                         f"## 請求書の取り込みの手順\n\n<!-- type: text -->\n\n{self.BODY}\n", encoding="utf-8")
            return [(i.severity, i.rule) for i in lint.check_deck(lint.parse_deck(p), NG)]

    def test_default_is_unchanged(self):
        found = self.deck("title-style: sentence\n")
        self.assertIn(("block", "bullets"), found)
        self.assertIn(("block", "title-taigen"), found)

    def test_document_density_relaxes(self):
        found = self.deck("density: document\n")
        self.assertNotIn(("block", "bullets"), found)
        self.assertIn(("warning", "bullets"), found)            # 7つは目標6を超える
        self.assertNotIn(("block", "title-taigen"), found)

    def test_unknown_density_blocks(self):
        self.assertIn(("block", "density"), self.deck("density: dense\n"))


class StandaloneTexts(unittest.TestCase):
    """--standalone: 本編の各枚の見える文だけを1枚1ファイルに（ノート・コメント・コード・付録・表紙は入れない）。"""

    def test_writes_one_file_per_content_slide(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "index.qmd"
            p.write_text("---\ntitle: 架空\n---\n\n<!-- audience: 経理部長（OCR は知らない） -->\n<!-- action: 承認する -->\n"
                         "<!-- minutes: 5 -->\n<!-- budget: 2 -->\n<!-- status: approved -->\n\n## 表紙だけの枚\n\n"
                         "## 請求書は届いた日に OCR で読み取ります\n\n<!-- type: text -->\n\n- 保留の項目だけ経理課が確認する <!-- 内部メモ -->\n\n"
                         "![読み取りの流れ](flow.png)\n\n::: {.notes}\n話す文は入れない\n:::\n\n<!-- appendix -->\n\n## 付録\n\n- 付録は入れない\n",
                         encoding="utf-8")
            deck = lint.parse_deck(p)
            texts = lint.standalone_texts(deck)
            self.assertEqual([s.index for s, _ in texts], [2])              # 表紙と付録は出さない
            text = texts[0][1]
            self.assertIn("聴衆: 経理部長", text)
            self.assertIn("## 請求書は届いた日に OCR で読み取ります", text)
            self.assertIn("- 保留の項目だけ経理課が確認する", text)
            self.assertNotIn("内部メモ", text)
            self.assertNotIn("話す文", text)
            self.assertIn("[画像] 読み取りの流れ", text)
            paths = lint.write_standalone(deck)
            self.assertEqual([q.name for q in paths], ["slide-02.md"])
            self.assertEqual(paths[0].read_text(encoding="utf-8"), text)

    def test_standalone_tells_the_char_limits(self):
        """slide-reader が上限の中に収まる直し方を返せるよう、題と本文の今の字数と上限を頭に書く（受信箱 #32）。
        版（slide_version）は枚の中身だけで作るので、この行を足しても既存の返事は古い扱いにならない。"""
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "index.qmd"
            p.write_text("---\ntitle: 架空\n---\n\n<!-- audience: 経理部長 -->\n\n"
                         "## 読み取りの流れ {kicker=\"設計\"}\n\n- 保留だけ確認する\n", encoding="utf-8")
            deck = lint.parse_deck(p)
            s, text = lint.standalone_texts(deck)[0]
            self.assertIn("<!-- 字数: 題 全角7字／上限 20字・本文 全角", text)
            self.assertIn("／上限 250字", text)
            before = lint.slide_version(s)
            self.assertEqual(before, lint.slide_version(lint.parse_deck(p).slides[s.index - 1]))
            p.write_text(p.read_text(encoding="utf-8").replace("---\n\n", "density: document\ntitle-style: sentence\n---\n\n", 1),
                         encoding="utf-8")
            text = lint.standalone_texts(lint.parse_deck(p))[0][1]
            self.assertIn("題 全角7字／上限 40字", text)
            self.assertIn("／上限 500字", text)


class TitleStyle(unittest.TestCase):
    """title-style: short（既定）＝章ラベル＋短い見出し、sentence＝完全文のアクションタイトル。確認型は常に sentence。"""

    def deck(self, front: str, heading: str, extra_meta: str = "") -> list:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "index.qmd"
            p.write_text(f"---\ntitle: 架空\n{front}---\n\n<!-- audience: 経理部 -->\n<!-- action: 読んで承認する -->\n"
                         f"<!-- minutes: 5 -->\n<!-- budget: 1 -->\n<!-- status: approved -->\n{extra_meta}\n"
                         f"## {heading}\n\n<!-- type: text -->\n\n- 経理課が保留の項目を確認する\n", encoding="utf-8")
            deck = lint.parse_deck(p)
            return deck, [(i.severity, i.rule) for i in lint.check_deck(deck, NG)]

    def test_short_is_default_and_needs_kicker(self):
        deck, found = self.deck("", "観測と判定を分ける {kicker=\"設計\"}")
        self.assertEqual(deck.slides[0].kicker, "設計")
        self.assertEqual(deck.slides[0].title, "観測と判定を分ける")
        self.assertNotIn(("block", "title-taigen"), found)            # 体言止めは短い見出しの様式では可
        self.assertNotIn(("block", "kicker-missing"), found)
        # 章ラベルを使うデッキ（1枚でも kicker がある）は、宣言が無くても short。章ラベルの無い枚は block
        _, found = self.deck("", "観測と判定を分ける {kicker=\"設計\"}\n\n<!-- type: text -->\n\n- 事実\n\n## 修正を始める引き金")
        self.assertIn(("block", "kicker-missing"), found)
        self.assertNotIn(("warning", "title-style-undeclared"), found)

    def test_undeclared_deck_without_kickers_keeps_sentence(self):
        """既定が short に変わる前（eb0c6c1）からある、宣言も章ラベルも無いデッキは、上げる前と同じ判定に warning 1件だけ。"""
        _, found = self.deck("", "検査を1回にまとめると待ち時間が半分になる")
        self.assertNotIn(("block", "kicker-missing"), found)
        self.assertNotIn(("block", "title-length"), found)
        self.assertEqual(found.count(("warning", "title-style-undeclared")), 1)
        _, found = self.deck("", "観測と判定の2層")   # sentence の決まり（体言止めの block）は効く
        self.assertIn(("block", "title-taigen"), found)
        _, found = self.deck("title-style: short\n", "検査を1回にまとめると待ち時間が半分になる")   # 宣言すれば short
        self.assertIn(("block", "kicker-missing"), found)
        self.assertNotIn(("warning", "title-style-undeclared"), found)

    def test_undeclared_appendix_only_file_keeps_sentence(self):
        """付録だけの qmd（本編の枚が無い）も、宣言も章ラベルも無ければ sentence で見る（tool-notes-inbox #20）。"""
        _, found = self.deck("", "検査を1回にまとめると待ち時間が半分になる", "<!-- appendix -->")
        self.assertNotIn(("block", "title-length"), found)
        self.assertEqual(found.count(("warning", "title-style-undeclared")), 1)
        # 付録の枚に章ラベルがあれば、今までどおり short
        _, found = self.deck("", "検査を1回にまとめると待ち時間が半分になる {kicker=\"付録\"}", "<!-- appendix -->")
        self.assertIn(("block", "title-length"), found)
        self.assertNotIn(("warning", "title-style-undeclared"), found)

    def test_short_limits(self):
        _, found = self.deck("", "観測と判定を分けて記録し曖昧を状態として扱う設計 {kicker=\"設計\"}")
        self.assertIn(("block", "title-length"), found)
        _, found = self.deck("", "観測と判定を分ける {kicker=\"設計の要点とその根拠の章\"}")
        self.assertIn(("block", "kicker-length"), found)
        _, found = self.deck("", "設計について {kicker=\"設計\"}")
        self.assertIn(("block", "title-label"), found)

    def test_sentence_keeps_old_rules(self):
        _, found = self.deck("title-style: sentence\n", "観測と判定の2層")
        self.assertIn(("block", "title-taigen"), found)
        self.assertNotIn(("block", "kicker-missing"), found)
        _, found = self.deck("title-style: sentence   # 注記\n", "観測と判定を分けると、基準の変更が規則の再導出で済む")
        self.assertNotIn(("block", "title-style"), found)
        _, found = self.deck("title-style: long\n", "観測と判定を分ける {kicker=\"設計\"}")
        self.assertIn(("block", "title-style"), found)

    def test_title_list_and_standalone_show_kicker(self):
        deck, _ = self.deck("", "観測と判定を分ける {kicker=\"設計\"}")
        self.assertIn("設計｜観測と判定を分ける", lint.title_list(deck))
        self.assertIn("## 設計｜観測と判定を分ける", lint.standalone_texts(deck)[0][1])


class HookOwnership(unittest.TestCase):
    """Stop hook は、このセッションが書き換えたデッキだけを止める（同じ作業ツリーの他のセッションの書きかけで止めない）。"""

    def setUp(self):
        import json
        self.json = json
        self.tmp = Path(tempfile.mkdtemp())
        self.decks = []
        for name in ("a-mine", "b-edited", "c-read-only", "d-other"):
            d = self.tmp / "decks" / name
            d.mkdir(parents=True)
            (d / "index.qmd").write_text("x\n", encoding="utf-8")
            self.decks.append(d / "index.qmd")

    def transcript(self, uses: list[tuple[str, dict, str]]) -> Path:
        t = self.tmp / "t.jsonl"
        with t.open("w", encoding="utf-8") as f:
            for name, inp, cwd in uses:
                f.write(self.json.dumps({"type": "assistant", "cwd": cwd, "message": {"content": [
                    {"type": "tool_use", "name": name, "input": inp}]}}, ensure_ascii=False) + "\n")
        return t

    def test_only_decks_this_session_wrote(self):
        mine, edited, read_only, _ = (p.parent for p in self.decks)
        t = self.transcript([
            ("Bash", {"command": "python3 - <<'EOF'\np='index.qmd'; s=open(p).read()\nopen(p,'w').write(s)\nEOF"}, str(mine)),
            ("Edit", {"file_path": str(edited / "index.qmd"), "old_string": "x", "new_string": "y"}, str(self.tmp)),
            ("Bash", {"command": f"grep -n claims {read_only}/index.qmd; awk -F, 'NR>1{{print $1}}' {read_only}/claims.csv 2>/dev/null"},
             str(self.tmp)),
        ])
        got = lint.session_decks(t, self.decks)
        self.assertEqual([p.parent.name for p in got], ["a-mine", "b-edited"])

    def test_session_that_wrote_no_deck_checks_none(self):
        t = self.transcript([("Bash", {"command": "ls"}, str(self.tmp))])
        self.assertEqual(lint.session_decks(t, self.decks), [])

    def test_unreadable_or_unknown_transcript_checks_every_deck(self):
        self.assertIsNone(lint.session_decks(self.tmp / "missing.jsonl", self.decks))
        t = self.tmp / "other-format.jsonl"   # tool_use が1つも読めない（記録の形が変わった）
        t.write_text('{"type": "assistant", "text": "a-mine"}\n', encoding="utf-8")
        self.assertIsNone(lint.session_decks(t, self.decks))

    def test_second_call_on_the_same_stop_is_skipped(self):
        t = self.transcript([])
        session = f"test-{id(self)}"
        self.assertTrue(lint.first_run(session, str(t)))
        self.assertFalse(lint.first_run(session, str(t)))
        with t.open("a", encoding="utf-8") as f:
            f.write("{}\n")
        self.assertTrue(lint.first_run(session, str(t)))


class Motion(unittest.TestCase):
    """motion: true（既定）＝枚を開くと図解の部品が動く／false＝最終状態で出し、段階送りもしない（filters/motion.lua）。"""

    def deck(self, front: str, body: str = "- 経理課が保留の項目を確認する\n") -> tuple:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "index.qmd"
            p.write_text(f"---\ntitle: 架空\n{front}---\n\n<!-- audience: 経理部 -->\n<!-- action: 読んで承認する -->\n"
                         "<!-- minutes: 5 -->\n<!-- budget: 2 -->\n<!-- status: approved -->\n\n"
                         f"## 観測と判定を分ける {{kicker=\"設計\"}}\n\n<!-- type: text -->\n\n{body}", encoding="utf-8")
            deck = lint.parse_deck(p)
            return deck, [(i.severity, i.rule) for i in lint.check_deck(deck, NG)]

    def test_default_is_motion_on(self):
        deck, found = self.deck("")
        self.assertNotIn(("block", "motion"), found)
        self.assertIn("動き: あり", lint.title_list(deck))
        deck, found = self.deck("motion: false   # 配布するので\n")
        self.assertNotIn(("block", "motion"), found)
        self.assertIn("動き: なし", lint.title_list(deck))
        _, found = self.deck("motion: False\n")                     # YAML の真偽値は大文字でもよい
        self.assertNotIn(("block", "motion"), found)

    def test_unknown_value_blocks(self):
        _, found = self.deck("motion: off\n")                       # YAML 1.2（Quarto）では文字列になり、動きが止まらない
        self.assertIn(("block", "motion"), found)

    def test_steps_warn_only_when_motion_off(self):
        cell = "```{python}\n#| output: asis\nprint('<div class=\"fragment\" data-ig-step=\"1\">段</div>')\n```\n"
        _, found = self.deck("", cell)
        self.assertNotIn(("warning", "motion-steps"), found)
        _, found = self.deck("motion: false\n", cell)
        self.assertIn(("warning", "motion-steps"), found)
        _, found = self.deck("motion: false\n", "::: {.nonincremental}\n- 経理課が確認する\n:::\n")
        self.assertNotIn(("warning", "motion-steps"), found)
        _, found = self.deck("motion: false\nincremental: true\n")
        self.assertIn(("warning", "motion-steps"), found)


class UnusedNames(unittest.TestCase):
    """枚を外したあとも一次データを読む計算がセルに残り、データが動いて描画が止まった。"""

    def issues(self, cell: str, body: str = "- 事実\n"):
        d = Path(tempfile.mkdtemp())
        text = deck_text("```{python}\n#| include: false\n" + cell + "\n```\n\n"
                         "## 一つ目の枚は短い事実を述べる\n\n<!-- type: text -->\n\n" + body)
        (d / "index.qmd").write_text(text, encoding="utf-8")
        return [i for i in lint.check_deck(lint.parse_deck(d / "index.qmd"), NG) if i.rule == "unused-name"]

    def test_unused_assignment_and_function(self):
        found = self.issues("import json\nN = 3\nLEFT = json.loads('1')\ndef m(x):\n    return x")
        self.assertEqual(len(found), 1)
        self.assertIn("N、LEFT、m", found[0].message)
        self.assertEqual(found[0].severity, "warning")

    def test_used_in_cell_or_inline_is_quiet(self):
        self.assertEqual(self.issues("N = 3\nassert N == 3"), [])
        self.assertEqual(self.issues("N = 3", body="- 全部で `{python} N` 件\n"), [])
        self.assertEqual(self.issues("_tmp = 1"), [])

    def test_idioms_are_quiet(self):
        """組で受ける代入の使わない片方、読み込むだけで効く import、セルの設定の !expr は数えない。"""
        self.assertEqual(self.issues("import japanize_matplotlib\nfig, ax = (1, 2)\nprint(ax)"), [])
        self.assertEqual(self.issues("W = 6\n#| fig-width: !expr W"), [])


class FeedbackRules(unittest.TestCase):
    """利用者の指摘のまとめ（受信箱 #16）から足した検査。決まりが文書にあるだけでは繰り返されたもの。"""

    HEAD = ("---\ntitle: t\n---\n\n<!-- audience: 経理部 -->\n<!-- audience-knows: 先月の報告書 -->\n"
            "<!-- audience-cares: 締めが遅れないか -->\n<!-- audience-does: 確認する -->\n<!-- action: 確認する -->\n"
            "<!-- minutes: 3 -->\n<!-- budget: 2 -->\n<!-- status: approved -->\n{extra}\n")

    def found(self, body: str, extra: str = "", ng=None, head: str | None = None):
        d = Path(tempfile.mkdtemp())
        text = (head if head is not None else self.HEAD.format(extra=extra)) + body
        (d / "index.qmd").write_text(text, encoding="utf-8")
        return [(i.severity, i.rule) for i in lint.check_deck(lint.parse_deck(d / "index.qmd"), NG if ng is None else ng)]

    def slide(self, title: str, line: str) -> str:
        return f"## {title} {{kicker=\"結論\"}}\n\n<!-- type: text -->\n\n- {line}\n"

    def test_asking_the_reader_to_decide_is_blocked_unless_the_requester_said_so(self):
        body = self.slide("公開の日", "どちらにするかを決めてください")
        self.assertIn(("block", "asks-decision"), self.found(body))
        self.assertNotIn(("block", "asks-decision"), self.found(body, extra="<!-- asks: decide（依頼者「部長に決めてもらう」） -->"))
        self.assertNotIn(("block", "asks-decision"), self.found(self.slide("公開の日", "公開は6月の最後の週にする")))
        self.assertNotIn(("block", "asks-decision"), self.found(self.slide("書き方", "「決めてください」とは書かない")))   # 語の引用

    def test_references_the_audience_may_not_have_seen(self):
        self.assertIn(("warning", "audience-unseen"), self.found(self.slide("直す所", "前回の形で一部を直す")))
        self.assertIn(("warning", "audience-unseen"), self.found(self.slide("直す所", "4/10 の一覧から数えた")))
        self.assertNotIn(("warning", "audience-unseen"), self.found(self.slide("直す所", "注文の一覧の日付を直す")))

    def test_a_preface_that_describes_the_deck(self):
        """資料の中身を説明する前置き。決まりの文（style_guide.md）は前からあったが、同じ指摘が出た。"""
        hit = ("warning", "preface")
        self.assertIn(hit, self.found(self.slide("照合の流れ", "この資料は、請求書の受付から支払いまでの流れを説明します")))
        self.assertIn(hit, self.found(self.slide("照合の流れ", "本資料では4月の検査の結果を報告する。")))
        self.assertIn(hit, self.found(self.slide("照合の流れ", "この発表では3つの案を紹介します")))
        self.assertNotIn(hit, self.found(self.slide("照合の流れ", "請求書の受付から支払いまでは、3つの手順で進む")))
        self.assertNotIn(hit, self.found(self.slide("配る資料", "この資料は営業の担当者が顧客に説明する際に使う")))   # ほかの資料を指す文
        self.assertNotIn(hit, self.found(self.slide("書き方", "「この資料は〜を説明します」とは書かない")))            # 語の引用
        notes = self.slide("照合の流れ", "受付から支払いまでは3つの手順で進む") + "\n::: {.notes}\nこの資料は、照合の流れを説明します。\n:::\n"
        self.assertNotIn(hit, self.found(notes))                                                                     # 話す文は notes に書ける

    def test_coined_names_need_a_terms_line(self):
        body = self.slide("結果", "P群は表Bより誤りが少ない")
        self.assertIn(("warning", "coined-term"), self.found(body))
        self.assertNotIn(("warning", "coined-term"), self.found(body, extra="<!-- terms: P群＝経理部の月次の区分の名前、表B＝配った帳票の名前 -->"))
        self.assertNotIn(("warning", "coined-term"), self.found(self.slide("結果", "API の応答と CSV の列を直す")))

    def test_ratio_needs_a_count(self):
        self.assertIn(("warning", "ratio-without-count"), self.found(self.slide("結果", "誤りが30%減った")))
        self.assertNotIn(("warning", "ratio-without-count"), self.found(self.slide("結果", "誤りが200件中60件から42件へ、30%減った")))
        self.assertNotIn(("warning", "ratio-without-count"), self.found(self.slide("結果", "誤りが減った")))

    def test_audience_fields(self):
        head = self.HEAD.format(extra="").replace("<!-- audience-cares: 締めが遅れないか -->\n", "")
        self.assertIn(("warning", "audience-detail"), self.found(self.slide("結果", "誤りが減った"), head=head))
        self.assertNotIn(("warning", "audience-detail"), self.found(self.slide("結果", "誤りが減った")))

    def test_workplace_wording(self):
        """職場で使わない言い換え（tool-notes-inbox #22）。12語それぞれに1件、普通の使い方と「」の引用には出ない。"""
        for line in ["結果と照らす", "設定を確かめる", "失敗を知らせる", "受け口に送る", "錠をかける", "置き場に置く",
                     "溜まりが増える", "止まったら動き直す", "上げる先に連絡する", "持ち主に聞く", "失敗した分を流し直す",
                     "試験の画像を見る"]:
            with self.subTest(line=line):
                self.assertEqual(self.found(self.slide("運用", line)).count(("warning", "wording")), 1)
        for line in ["お知らせを出す", "置き場所を決める", "台帳と照らし合わせる", "施錠する", "データが溜まります",
                     "「確かめる」とは書かない", "設定を確認して通知する"]:
            with self.subTest(line=line):
                self.assertNotIn(("warning", "wording"), self.found(self.slide("運用", line)))
        d = Path(tempfile.mkdtemp())
        (d / "sheet.md").write_text("# 見出し\n保存先を確認する\n置き場に置く\n", encoding="utf-8")
        self.assertEqual([(i.rule, i.line) for i in lint.check_text(d / "sheet.md", NG)], [("wording", 3)])

    def test_user_dictionary_blocks_banned_words_and_text_mode_reads_any_file(self):
        d = Path(tempfile.mkdtemp())
        (d / "ng_words.md").write_text("```ng:banned\n使わない語\n```\n", encoding="utf-8")
        old = lint.USER_NG_FILE
        lint.USER_NG_FILE = d / "ng_words.md"
        try:
            ng = lint.load_ng_words()
        finally:
            lint.USER_NG_FILE = old
        self.assertIn("buzzword", ng)      # スキルの辞書に足される
        self.assertIn(("block", "banned-word"), self.found(self.slide("結果", "使わない語で書いた"), ng=ng))
        (d / "sheet.md").write_text("# 見出し\n使わない語がある\nこちらで決めます。前回の案のとおり\n", encoding="utf-8")
        rules = [(i.severity, i.rule, i.line) for i in lint.check_text(d / "sheet.md", ng)]
        self.assertEqual(rules, [("block", "banned-word", 2), ("warning", "tone", 3), ("warning", "audience-unseen", 3)])


class AudienceScope(unittest.TestCase):
    """聞き手が書き手のチームの外にいるデッキ（audience-scope: outside）だけ、出典の行の社内向けの出典を warning で出す（受信箱 #23）。"""

    HEAD, found, slide = FeedbackRules.HEAD, FeedbackRules.found, FeedbackRules.slide
    OUTSIDE = "<!-- audience-scope: outside -->"
    INTERNAL = ("要件定義 §2.2", "評価方法 §3", "REQ-03", "設計 D-01・S-12", "DOC-2030-013", "基本設計の3章",
                "12/3 の打ち合わせの資料", "3日の打合せ", "打ち合わせ（12月3日）", "2030-12-03 定例の議事録", "進捗会議 12/3",
                "2030年4月10日の運用チームとの打ち合わせ", "要件定義 §2.2（RFC 9110 を参照）", "Zhang et al., 2024；要件定義 §1.2")
    PUBLIC = ("Zhang et al., 2024 §3.2", "Kleppmann 2017 第5章", "arXiv:2401.12345 §4", "[仕様](https://example.com/spec) §4.7",
              "RFC 9110 §15.5、§15.6", "ISO/IEC 27001:2022", "ISO-8859-1", "JIS X 8341-3:2016", "NIST SP 800-53", "WCAG 2.2 §1.4.3",
              "出典はISO 8601", "CVE-2024-1234", "著作権法 §30", "令和6年版 情報通信白書 第3章", "規制改革推進会議（2030年5月10日）",
              "日銀の定例会見 10/30", "GPT-4 と CIFAR-10", "UTF-8、SHA-256、COVID-19", "写真: Open Images V7（CC-BY-4.0）",
              "出典：実験ログの集計（2週間）", "3日間の会議の記録", "`{python} f\"§{n}\"` 件")

    def hits(self, source: str, extra: str) -> list[tuple[str, str]]:
        return [f for f in self.found(self.slide("結果", f"誤りが減った\n\n{source}"), extra=extra) if f[1] == "source-internal"]

    def test_internal_sources_warn_only_when_outside(self):
        for ref in self.INTERNAL:
            for source in (f"[{ref}]{{.source}}", f"::: {{.source}}\n{ref}\n:::"):
                with self.subTest(source=source):
                    self.assertEqual(self.hits(source, self.OUTSIDE), [("warning", "source-internal")])
                    self.assertEqual(self.hits(source, ""), [])

    def test_sources_the_audience_can_open_are_quiet(self):
        for ref in self.PUBLIC:
            with self.subTest(source=ref):
                self.assertEqual(self.hits(f"[{ref}]{{.source}}", self.OUTSIDE), [])

    def test_only_the_visible_source_line_is_checked(self):
        for text in ("<!-- evidence: 要件定義 §2.2、12/3 の打ち合わせ -->", "::: {.notes}\n要件定義 §2.2\n:::", "本文の §2.2",
                     "::: {.source}\n<!-- 要件定義 §2.2 -->\n実験ログの集計\n:::"):
            with self.subTest(text=text):
                self.assertEqual(self.hits(text, self.OUTSIDE), [])
        cell = '```{python}\nMarkdown(f"[要件定義 §2.2、{n}件]{{.source}}")\n```'
        self.assertEqual(len(self.hits(cell, self.OUTSIDE)), 1)                    # コードのセルが組む出典の行
        self.assertEqual(len(self.hits("[[論文](https://example.com)、要件定義 §2.2]{.source}", self.OUTSIDE)), 1)

    def test_one_warning_per_slide_and_the_appendix_is_checked(self):
        body = self.slide("結果", "減った\n\n[要件定義 §2.2、REQ-03]{.source}\n\n[12/3 の打ち合わせ]{.source}")
        body += "\n<!-- appendix -->\n\n" + self.slide("補足の表", "内訳\n\n[REQ-04]{.source}")
        got = [f for f in self.found(body, extra=self.OUTSIDE) if f[1] == "source-internal"]
        self.assertEqual(len(got), 2)

    def test_unknown_value_blocks(self):
        body = self.slide("結果", "減った")
        self.assertIn(("block", "gate-scope"), self.found(body, extra="<!-- audience-scope: external -->"))
        self.assertNotIn(("block", "gate-scope"), self.found(body, extra=self.OUTSIDE))
        self.assertNotIn(("block", "gate-scope"), self.found(body))

    def test_standalone_tells_the_reader(self):
        for extra, want in ((self.OUTSIDE, True), ("", False)):
            d = Path(tempfile.mkdtemp())
            (d / "index.qmd").write_text(self.HEAD.format(extra=extra) + self.slide("結果", "減った"), encoding="utf-8")
            text = lint.standalone_texts(lint.parse_deck(d / "index.qmd"))[0][1]
            self.assertEqual("聴衆の範囲: outside（書き手のチームの外）" in text, want)

    def test_committed_decks_and_templates_are_unchanged(self):
        decks = [p for p in (ROOT / "decks").glob("*/*.qmd")]
        self.assertTrue(any(p.parent.name == "_template" for p in decks))
        for qmd in decks:
            with self.subTest(deck=qmd.parent.name):
                got = [i.rule for i in lint.check_deck(lint.parse_deck(qmd), NG)]
                self.assertEqual([r for r in got if r in ("source-internal", "gate-scope")], [])


class OutsideSample(unittest.TestCase):
    """外の聞き手に向けた架空のデッキ（tests/fixtures/outside）。機械の検査が見つけるのは出典の行だけで、残りは slide-reader が読む。"""

    QMD = ROOT / "tests/fixtures/outside/index.qmd"

    def issues(self, qmd: Path) -> list:
        return [i for i in lint.check_deck(lint.parse_deck(qmd), NG) if i.rule == "source-internal"]

    def test_internal_sources_are_found_on_two_slides(self):
        deck = lint.parse_deck(self.QMD)
        self.assertEqual([i.rule for i in lint.check_deck(deck, NG) if i.severity == "block"], [])
        lines = self.QMD.read_text(encoding="utf-8").splitlines()
        want = [n for n, line in enumerate(lines, 1) if line in ("[要件定義 §2.2、4月3日の打ち合わせの資料]{.source}", "[運用設計 §4.1]{.source}")]
        self.assertEqual(len(want), 2)
        self.assertEqual([i.line for i in self.issues(self.QMD)], want)

    def test_quiet_without_the_scope(self):
        with tempfile.TemporaryDirectory() as d:
            qmd = Path(d) / "index.qmd"
            qmd.write_text(self.QMD.read_text(encoding="utf-8").replace("<!-- audience-scope: outside -->", "<!-- 記録 -->"), encoding="utf-8")
            self.assertEqual(self.issues(qmd), [])

    def test_the_reader_gets_the_scope_and_the_reason_column(self):
        texts = [t for _, t in lint.standalone_texts(lint.parse_deck(self.QMD))]
        self.assertEqual(len(texts), 3)
        self.assertTrue(all("聴衆の範囲: outside（書き手のチームの外）" in t for t in texts))
        self.assertIn("REQ-03 のとおり", texts[2])


class FeedbackRules2(unittest.TestCase):
    """受信箱 #16 の残り: 図の中の文字・1枚の要素の数・持ち帰る一言・人名・頼みごと・問い・相手次第の日付・目的・作業の理由。"""

    HEAD = FeedbackRules.HEAD.replace("<!-- action:", "<!-- purpose: 締めの確認の手間を減らす -->\n<!-- action:")

    def found(self, body: str, extra: str = "", head: str | None = None, name: str = "index.qmd"):
        d = Path(tempfile.mkdtemp())
        (d / name).write_text((head if head is not None else self.HEAD.format(extra=extra)) + body, encoding="utf-8")
        return [(i.severity, i.rule) for i in lint.check_deck(lint.parse_deck(d / name), NG)]

    def slide(self, title: str, body: str, kicker: str = "結論", typ: str = "text") -> str:
        return (f"## {title} {{kicker=\"{kicker}\"}}\n\n<!-- type: {typ} -->\n<!-- takeaway: 一言 -->\n<!-- focus: 図 -->\n\n"
                f"{body}\n")

    def cell(self, code: str) -> str:
        return f"```{{python}}\n#| output: asis\n#| fig-alt: \"図\"\n{code}\n```\n"

    def test_text_inside_diagrams_is_counted(self):
        long = "\n".join(f"N{i}: \"これは箱に入れた長い説明の文である{i}\"" for i in range(4))
        found = self.found(self.slide("流れ", self.cell(f'print(parts.flow("""\n{long}\nN0 -> N1\n"""))'), typ="flow"))
        self.assertIn(("warning", "figure-text"), found)
        short = 'print(parts.flow("""\nA: 画像\nB: 観測\nA -> B: 問う\n"""))'
        self.assertNotIn(("warning", "figure-text"), self.found(self.slide("流れ", self.cell(short), typ="flow")))
        fig = lint.d2_figure('direction: right\nA: 画像\nB: "LLM に\\n問う" {class: go}\nA -> B: はい\nB -> C\n')
        self.assertEqual((sorted(fig.labels), fig.boxes), (sorted(["画像", "LLM に問う", "はい", "C"]), 3))
        # 格子の指定（grid-rows など）と、空きを埋める見えない箱は、図の箱・文字に数えない
        grid = lint.d2_figure('grid-rows: 2\ngrid-columns: 2\nhorizontal-gap: 90\nvertical-gap: 80\nA: 画像 {width: 200}\n'
                              'B: 観測\nx: "" {style: {fill: transparent; stroke: transparent}}\ny: "" {style.opacity: 0}\n'
                              'C: 結果 {class: out}\nA -> B: はい\nA -> C: いいえ\n')
        self.assertEqual((sorted(grid.labels), grid.boxes), (sorted(["画像", "観測", "結果", "はい", "いいえ"]), 3))
        arch = lint.archfig_figure("列間 0.6\n枠 prd 1-2,0 example-prod\n箱 api 1,0 cloud-run Cloud Run｜API [未作成]\n"
                                   "矢印 api > db 書き込み [点線]\n凡例 橙の点線＝まだ無いもの\n")
        self.assertEqual(arch.labels, ["example-prod", "Cloud Run", "API", "未作成", "書き込み", "橙の点線＝まだ無いもの"])

    def test_text_moved_into_cards_counts_toward_the_slide(self):
        body = "[" + "本文の文" * 50 + "]{.lead}\n\n" + self.cell(
            f'print(parts.cards([("見出し", "{"カードに移した説明の文" * 4}"), ("見出し2", "{"もう一つの説明の文" * 4}")]))')
        found = self.found(self.slide("移した文", body, typ="cards"))
        self.assertIn(("warning", "figure-chars"), found)
        self.assertNotIn(("block", "body-chars"), found)

    def test_elements_per_slide(self):
        many = "- 一\n- 二\n- 三\n\n| 列 | 値 |\n|---|---|\n| a | 1 |\n| b | 2 |\n| c | 3 |\n"
        self.assertIn(("warning", "elements"), self.found(self.slide("多い", many, typ="table")))
        pair = (":::: {.columns .pair}\n::: {.column width=\"44%\"}\n### 前\n\n一\n\n二\n\n三\n:::\n"
                "::: {.column width=\"44%\"}\n### 後\n\n一\n\n二\n\n三\n:::\n::::\n")
        self.assertNotIn(("warning", "elements"), self.found(self.slide("前後", "[主張]{.lead}\n\n" + pair, typ="pair")))
        outcome = "::: {.outcome .accent}\n満たす\n\n切り替える\n:::\n::: {.outcome}\n満たさない\n\n続ける\n:::\n- 一\n- 二\n"
        self.assertNotIn(("warning", "elements"), self.found(self.slide("条件", outcome, typ="outcome")))   # 条件と扱いの組は1つ

    def test_takeaway_and_focus(self):
        body = "## 結果 {kicker=\"結論\"}\n\n<!-- type: text -->\n\n- 誤りが減った\n"
        self.assertIn(("warning", "takeaway-missing"), self.found(body))
        self.assertNotIn(("warning", "takeaway-missing"), self.found(self.slide("結果", "- 誤りが減った")))
        longer = self.slide("結果", "- 誤りが減った").replace("一言", "誤りが減ったのでこの方式に切り替えて来月から全件に広げる")
        self.assertIn(("warning", "takeaway-length"), self.found(longer))
        d = Path(tempfile.mkdtemp())
        (d / "index.qmd").write_text(self.HEAD.format(extra="") + self.slide("結果", "- 誤りが減った"), encoding="utf-8")
        listing = lint.title_list(lint.parse_deck(d / "index.qmd"))
        self.assertIn("一言: 一言", listing)
        self.assertIn("目的: 締めの確認の手間を減らす", listing)

    def test_names_requests_questions_and_dates(self):
        self.assertIn(("warning", "person-name"), self.found(self.slide("担当", "- 田中さんが確認する")))
        self.assertNotIn(("warning", "person-name"), self.found(self.slide("担当", "- お客さんの声を集める")))
        self.assertIn(("warning", "request"), self.found(self.slide("依頼", "- 確認をお願いします")))
        self.assertIn(("warning", "question"), self.found(self.slide("問い", "- 新しい版に切り替えるか？")))
        self.assertNotIn(("warning", "question"), self.found(self.slide("問い", "- 「切り替えるか？」とは書かない")))
        self.assertIn(("warning", "date-depends"), self.found(self.slide("日程", "- レビュー次第で12/20までに終える")))
        self.assertNotIn(("warning", "date-depends"), self.found(self.slide("日程", "- 12/20までに公開する")))

    def test_purpose(self):
        self.assertNotIn(("warning", "purpose-missing"), self.found(self.slide("結果", "- 誤りが減った")))
        self.assertIn(("warning", "purpose-missing"), self.found(self.slide("結果", "- 誤りが減った"), head=FeedbackRules.HEAD.format(extra="")))

    def test_work_items_need_reasons(self):
        sched = self.cell('_ = schedule.draw("""\n年 2030\n期間 4/1-4/22\nMust 4/1-4/5 画面の設計\nShould 4/8-4/12 一覧｜画面の後に要る\n""")')
        found = self.found(self.slide("日程", sched, kicker="計画", typ="timeline"))
        self.assertIn(("warning", "step-reason"), found)
        steps = 'print(parts.steps([("集める", "記録を集める"), ("直す", "誤りを直す")]))'
        self.assertIn(("warning", "step-reason"), self.found(self.slide("進め方", self.cell(steps), kicker="手順", typ="cards")))
        self.assertNotIn(("warning", "step-reason"), self.found(self.slide("要点", self.cell(steps), kicker="結論", typ="cards")))
        why = 'print(parts.steps([("集める", "記録を集める", "直す前に件数を知る"), ("直す", "誤りを直す", "集めた順に")]))'
        self.assertNotIn(("warning", "step-reason"), self.found(self.slide("進め方", self.cell(why), kicker="手順", typ="cards")))

    def test_standalone_gets_every_audience_field(self):
        d = Path(tempfile.mkdtemp())
        (d / "index.qmd").write_text(self.HEAD.format(extra="") + self.slide("結果", "- 誤りが減った"), encoding="utf-8")
        text = lint.standalone_texts(lint.parse_deck(d / "index.qmd"))[0][1]
        for want in ("聴衆: 経理部", "聴衆が見たもの・使う語: 先月の報告書", "聴衆の関心: 締めが遅れないか",
                     "聴衆がこの資料ですること: 確認する", "聴衆の目的: 締めの確認の手間を減らす"):
            self.assertIn(want, text)
        self.assertNotIn("一言", text)          # 持ち帰る一言は読み手に渡さない（読み手の言い直しと比べるため）


class AliasMix(unittest.TestCase):
    """1枚の中で、同じものを指す呼び名の組の語が2つ以上出たら warning（受信箱 #40）。"""

    HEAD, found, slide = FeedbackRules2.HEAD, FeedbackRules2.found, FeedbackRules2.slide

    def test_title_and_table_header_names_differ(self):
        body = "| | 旧方式 | 新方式 |\n|---|---|---|\n| 誤り率 | 3% | 1% |\n"
        self.assertIn(("warning", "alias-mix"), self.found(self.slide("新しい読み取りが現行を上回った", body)))

    def test_same_name_passes(self):
        body = "| | 現行 | 新方式 |\n|---|---|---|\n| 誤り率 | 3% | 1% |\n"
        self.assertNotIn(("warning", "alias-mix"), self.found(self.slide("新方式が現行を上回った", body)))

    def test_each_slide_is_separate(self):
        # 別の枚で別の呼び名を使っても、この検査は出さない（1枚の中だけを見る）
        two = self.slide("現行の誤り率", "- 月40件の保留") + "\n" + self.slide("旧方式の手順", "- 3つの手順")
        self.assertNotIn(("warning", "alias-mix"), self.found(two))


class TakeawayInTable(unittest.TestCase):
    """持ち帰る一言の数が表の中にしか無ければ warning（受信箱 #41）。"""

    HEAD, found = FeedbackRules2.HEAD, FeedbackRules2.found
    TABLE = "| 月 | 保留 | 誤り率 |\n|---|---|---|\n| 4月 | 40件 | 3.2% |\n| 5月 | 12件 | 1.1% |\n"

    def slide(self, body: str, takeaway: str = "保留が12件に減った") -> str:
        return (f"## 保留の件数 {{kicker=\"結果\"}}\n\n<!-- type: table -->\n<!-- takeaway: {takeaway} -->\n"
                f"<!-- focus: 大きな数字 -->\n\n{body}\n")

    def test_number_only_in_table(self):
        self.assertIn(("warning", "takeaway-in-table"), self.found(self.slide(self.TABLE)))

    def test_number_outside_table_passes(self):
        body = "[12件]{.big}\n\n" + self.TABLE
        self.assertNotIn(("warning", "takeaway-in-table"), self.found(self.slide(body)))

    def test_no_number_or_no_table_passes(self):
        self.assertNotIn(("warning", "takeaway-in-table"), self.found(self.slide(self.TABLE, takeaway="保留が減った")))
        self.assertNotIn(("warning", "takeaway-in-table"), self.found(self.slide("- 5月の保留は12件")))
        # 一言の数が枚のどこにも無い（コードで埋める数など）なら出さない
        self.assertNotIn(("warning", "takeaway-in-table"), self.found(self.slide(self.TABLE, takeaway="保留が7割減った")))


class Acceptance(unittest.TestCase):
    """検収の記録（受信箱 #16 の1-5・2-4）と、作り込みを時間に合わせる pace（10）。"""

    HEAD = FeedbackRules2.HEAD.format(extra="")

    def deck(self, body: str, head: str | None = None) -> Path:
        d = Path(tempfile.mkdtemp())
        (d / "index.qmd").write_text((head or self.HEAD) + body, encoding="utf-8")
        return d / "index.qmd"

    def two(self) -> str:
        s = FeedbackRules2.slide
        return s(None, "結果", "- 誤りが減った") + "\n::: notes\nノート\n:::\n" + s(None, "次", "- 来月に広げる")

    def test_version_ignores_notes(self):
        path = self.deck(self.two())
        v = [lint.slide_version(s) for s in lint.parse_deck(path).slides]
        path.write_text(path.read_text(encoding="utf-8").replace("ノート", "直したノート"), encoding="utf-8")
        self.assertEqual(v, [lint.slide_version(s) for s in lint.parse_deck(path).slides])
        path.write_text(path.read_text(encoding="utf-8").replace("誤りが減った", "誤りが半分になった"), encoding="utf-8")
        self.assertNotEqual(v[0], lint.slide_version(lint.parse_deck(path).slides[0]))
        self.assertEqual(v[1], lint.slide_version(lint.parse_deck(path).slides[1]))

    def test_replies_are_checked_against_the_current_slides(self):
        path = self.deck(self.two())
        deck = lint.parse_deck(path)
        lint.write_standalone(deck)
        warns, _ = lint.acceptance(deck)
        self.assertTrue(any("slide-reader の返事が無い枚: 1・2" in w for w in warns))
        self.assertTrue(any("PNG だけを見た読み手（slide-glance）の返事が無い枚: 1・2" in w for w in warns))
        out = path.parent / "_check" / "standalone"
        for s in deck.slides:
            v = lint.slide_version(s)
            (out / f"slide-{s.index:02d}.reader.md").write_text(f"枚: slide-{s.index:02d}（版 {v}）\n判定: 通じる\n", encoding="utf-8")
            (out / f"slide-{s.index:02d}.glance.md").write_text(
                f"枚: slide-{s.index:02d}（版 {v}）\n最初に目が行く所: 箇条\nこの枚が言っていること: 誤りが減った\n"
                "一言との照合: 一致\n", encoding="utf-8")
        warns, lines = lint.acceptance(deck)
        self.assertEqual(warns, [])
        self.assertIn("1枚目 一言「一言」／PNG だけの読み手「誤りが減った」", "\n".join(lines))
        lint.write_standalone(deck)                                    # 書き出し直しても返事は消さない
        self.assertEqual(lint.acceptance(deck)[0], [])
        (out / "slide-02.reader.md").write_text("枚: slide-02（版 00000000）\n判定: 通じる\n", encoding="utf-8")
        (out / "slide-01.glance.md").write_text((out / "slide-01.glance.md").read_text(encoding="utf-8")
                                                .replace("一致", "食い違い（図は件数を言う）"), encoding="utf-8")
        warns = lint.acceptance(deck)[0]
        self.assertTrue(any("今の枚より古い（版が違う" in w and ": 2" in w for w in warns))
        self.assertTrue(any("食い違い" in w and "1（食い違い" in w for w in warns))
        text = lint.standalone_texts(deck)[0][1]
        self.assertTrue(text.startswith(f"<!-- 枚: slide-01・版: {lint.slide_version(deck.slides[0])} -->"))

    def test_changed_slides_against_head(self):
        path = self.deck(self.two())
        git = lambda *a: subprocess.run(["git", *a], cwd=path.parent, check=True, capture_output=True)
        git("init", "-q")
        git("add", ".")
        git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-qm", "x")
        self.assertEqual(lint.changed_slides(lint.parse_deck(path)), [])
        path.write_text(path.read_text(encoding="utf-8").replace("来月に広げる", "再来月に広げる"), encoding="utf-8")
        self.assertEqual(lint.changed_slides(lint.parse_deck(path)), [3])      # 表紙が1枚目なので2枚目は slide-03.png

    def test_quick_pace_stops_only_on_a_few_blocks(self):
        lint_py = str(ROOT / ".claude/skills/slides/scripts/lint_slides.py")
        over = self.two() + FeedbackRules2.slide(None, "三枚目", "- 予算を超えた枚")    # budget 2 を超える（block）
        path = self.deck(over)
        run = lambda *a: subprocess.run([sys.executable, lint_py, *a, str(path)], capture_output=True, text=True).returncode
        self.assertEqual(run(), 2)
        self.assertEqual(run("--quick"), 0)
        path.write_text(path.read_text(encoding="utf-8").replace("<!-- status: approved -->",
                                                                  "<!-- status: approved -->\n<!-- pace: quick -->"), encoding="utf-8")
        self.assertEqual(run(), 0)
        self.assertEqual(run("--full"), 2)
        path.write_text(path.read_text(encoding="utf-8").replace("予算を超えた枚", "TODO"), encoding="utf-8")
        self.assertEqual(run(), 2)                                                   # placeholder は急ぎでも止める
        bad = self.deck(self.two(), head=self.HEAD.replace("<!-- status: approved -->", "<!-- status: approved -->\n<!-- pace: soon -->"))
        self.assertIn("gate-pace", [i.rule for i in lint.check_deck(lint.parse_deck(bad), NG)])

    def test_stop_hook_follows_the_pace(self):
        import json
        import uuid
        root = Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        d = root / "decks" / "x"
        d.mkdir(parents=True)
        over = self.two() + FeedbackRules2.slide(None, "三枚目", "- 予算を超えた枚")
        quick = self.HEAD.replace("<!-- status: approved -->", "<!-- status: approved -->\n<!-- pace: quick -->")
        lint_py = str(ROOT / ".claude/skills/slides/scripts/lint_slides.py")

        def hook(text: str) -> str:
            (d / "index.qmd").write_text(text, encoding="utf-8")
            data = json.dumps({"cwd": str(root), "session_id": uuid.uuid4().hex})
            return subprocess.run([sys.executable, lint_py, "--hook"], input=data, capture_output=True, text=True).stdout

        self.assertIn('"decision": "block"', hook(self.HEAD + over))
        self.assertEqual(hook(quick + over), "")                                   # 急ぎでは budget で止めない
        self.assertIn("placeholder", hook(quick + over.replace("予算を超えた枚", "TODO")))


class CheckDeckArgs(unittest.TestCase):
    """check_deck.sh の引数の組み合わせ（描画の前に止まるもの）。"""

    def test_only_with_pdf_stops_before_lint(self):
        sh = ROOT / ".claude/skills/slides/scripts/check_deck.sh"
        for args in (["--only", "5", "--pdf"], ["--pdf", "--only=5", "--quick"]):
            out = subprocess.run(["bash", str(sh), str(ROOT / "decks/_template_confirm"), *args],
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(out.returncode, 1, args)
            self.assertIn("--only と --pdf は一緒に使えない", out.stderr)
            self.assertIn("--pdf", out.stderr.splitlines()[-1] if out.stderr else "")
            self.assertNotIn("== lint", out.stdout)   # lint も描画も走らせない


def _chrome():
    import shutil
    for c in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Chromium.app/Contents/MacOS/Chromium"):
        if os.access(c, os.X_OK):
            return c
    return shutil.which("google-chrome") or shutil.which("chromium")


class RenderQuartoFailure(unittest.TestCase):
    """render_check.sh が quarto render の失敗を黙って終えず、理由を出す（受信箱 #36。前は --quiet が理由も消していた）。"""

    @unittest.skipUnless(_chrome(), "Chrome が無い")
    def test_failure_shows_quarto_output(self):
        import os
        for script, want in (('echo "架空のエラー: 書き込めない" >&2; exit 3', "架空のエラー: 書き込めない"),
                             ("exit 1", "出力なし")):
            with tempfile.TemporaryDirectory() as d:
                bin_ = Path(d) / "bin"
                bin_.mkdir()
                fake = bin_ / "quarto"
                fake.write_text(f"#!/bin/bash\n{script}\n", encoding="utf-8")
                fake.chmod(0o755)
                deck = Path(d) / "deck"
                deck.mkdir()
                (deck / "index.qmd").write_text("---\ntitle: 架空\n---\n\n## 枚\n\n本文\n", encoding="utf-8")
                env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "SLIDES_NO_FETCH": "1"}
                out = subprocess.run(["bash", str(ROOT / ".claude/skills/slides/scripts/render_check.sh"), str(deck / "index.qmd")],
                                     capture_output=True, text=True, timeout=60, env=env)
                self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
                self.assertIn("quarto render が失敗した", out.stderr)
                self.assertIn(want, out.stderr)


class RenderRightEdge(unittest.TestCase):
    """render_check.sh が、要素の枠ではなく中の文字で右端の越えを測り、越えた要素を名前つきで出す。"""

    def test_layout_measures_text_range(self):
        sh = (ROOT / ".claude/skills/slides/scripts/render_check.sh").read_text(encoding="utf-8")
        self.assertIn("selectNodeContents", sh)
        self.assertIn("'リード'", sh)
        self.assertIn("文字が右端を越えている", sh)

    @unittest.skipUnless(__import__("shutil").which("quarto") and _chrome(), "quarto か Chrome が無い")
    def test_unbreakable_lead_is_reported(self):
        import shutil
        deck = ROOT / "tests/fixtures/render_right_edge"
        try:
            out = subprocess.run(["bash", str(ROOT / ".claude/skills/slides/scripts/render_check.sh"), str(deck)],
                                 capture_output=True, text=True, timeout=300)
            self.assertEqual(out.returncode, 0, out.stderr[-2000:])
            warns = [l for l in out.stdout.splitlines() if "右端" in l and l.startswith("WARNING")]
            self.assertEqual(len(warns), 1, out.stdout[-2000:])
            self.assertIn("スライド3", warns[0])     # 題の枚・折り返す日本語のリードの枚は出ない
            self.assertIn("リード", warns[0])
        finally:
            shutil.rmtree(deck / "_check", ignore_errors=True)
            for p in deck.glob("index.html"):
                p.unlink()
            shutil.rmtree(deck / "index_files", ignore_errors=True)
