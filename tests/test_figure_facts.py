"""図の中身と本文の照合（shared/figure_facts.py・check_doc.py --facts・lint_slides.py --facts）。モデルは呼ばない。

    python3 -m unittest tests.test_figure_facts -v
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for d in ("shared", "scripts", ".claude/skills/design-doc/scripts", ".claude/skills/slides/scripts"):
    sys.path.insert(0, str(ROOT / d))
import check_doc  # noqa: E402
import figure_cases  # noqa: E402
import figure_facts as ff  # noqa: E402
import lint_slides  # noqa: E402

FENCE = "```"


class Parts(unittest.TestCase):
    def test_mermaid_branches_joins_and_labels(self):
        boxes, arrows = ff.mermaid_parts("""flowchart LR
  %% 注釈
  A[取り込み] --> B{失敗した？}
  B -->|いいえ| C[完了]
  B -- はい --> D["1回だけ<br>再実行"]
  D -.-> C
  classDef gate fill:#fff""")
        self.assertEqual(boxes, ["「取り込み」", "「失敗した？」", "「完了」", "「1回だけ／再実行」"])
        self.assertEqual(arrows, ["「取り込み」→「失敗した？」", "「失敗した？」→「完了」（文字「いいえ」）",
                                  "「失敗した？」→「1回だけ／再実行」（文字「はい」）", "「1回だけ／再実行」→「完了」"])

    def test_mermaid_groups_chains_and_directions(self):
        boxes, arrows = ff.mermaid_parts("""flowchart TB
  subgraph S1 [夜間の処理]
    A(["受信"]) --- B((変換)) ==> C[集計]
  end
  A & B --> D[配信]:::human
  D <--> E[(台帳)]
  X ~~~ Y""")
        self.assertIn("囲み「夜間の処理」", boxes)
        self.assertEqual(arrows, ["「受信」—（向き無し）「変換」", "「変換」→「集計」", "「受信」→「配信」", "「変換」→「配信」", "「配信」↔「台帳」"])

    def test_other_mermaid_kinds_are_left_as_source(self):
        self.assertEqual(ff.mermaid_parts("gantt\n  title 工程\n  受信 :a, 2026-01-01, 3d"), ([], []))

    def test_d2(self):
        boxes, arrows = ff.d2_parts("""
direction: right
read: 請求書を読み取る
judge: 確か？ {shape: diamond}
night: 夜間 {
  a: 受信
  b: 変換
  a -> b: 毎時
}
read -> judge -> night.a: はい
judge <- night.b
judge.style.fill: red""")
        self.assertEqual(boxes, ["「請求書を読み取る」", "「確か？」", "「夜間」", "「受信」", "「変換」"])
        self.assertEqual(arrows, ["「受信」→「変換」（文字「毎時」）", "「請求書を読み取る」→「確か？」（文字「はい」）",
                                  "「確か？」→「受信」（文字「はい」）", "「確か？」←「変換」"])

    def test_agrees_with_the_shape_check_on_repo_figures(self):
        """図の形の検査（flowchart_graph）が数えた辺を、一覧が落とさない。"""
        for f in ("tests/fixtures/design/ok.md", "tests/fixtures/figure_cases/doc.md",
                  "decks/2026-10-01-invoice-ocr-confirm/design/operations.md"):
            for ln, body in check_doc.parse(ROOT / f)[2]:
                if not body.strip() or "flowchart" not in body:
                    continue
                with self.subTest(file=f, line=ln):
                    self.assertGreaterEqual(len(ff.mermaid_parts(body)[1]), len(check_doc.flowchart_graph(body)[1]))


def doc(body: str = "請求書は経理が受け取り、営業へ回す。") -> Path:
    p = Path(tempfile.mkdtemp()) / "doc.md"
    p.write_text(f"# 題\n\n## 1. 受け渡し\n\n{FENCE}mermaid\nflowchart LR\n  A[経理] --> B[営業]\n{FENCE}\n\n図1 受け渡し\n\n{body}\n\n"
                 "## 2. 別の章\n\n別の章の文。\n", encoding="utf-8")
    return p


class DocFacts(unittest.TestCase):
    def test_request_has_the_parts_and_only_its_chapter(self):
        p = doc()
        warns, lines = check_doc.facts(p)
        self.assertIn("facts-missing", warns[0])
        text = (p.parent / "_check/standalone/doc-facts.md").read_text(encoding="utf-8")
        for want in ("## doc-fig-01（版 ", "- 「経理」→「営業」", "> 請求書は経理が受け取り、営業へ回す。", str(p)):
            self.assertIn(want, text)
        self.assertNotIn("別の章の文", text)

    def test_reply_decides_and_goes_stale_when_text_changes(self):
        p = doc()
        check_doc.facts(p)
        out = p.parent / "_check/standalone"
        head = [l for l in (out / "doc-facts.md").read_text(encoding="utf-8").splitlines() if l.startswith("## ")][0][3:]
        (out / "doc-facts.reply.md").write_text(f"{head}: OK｜\n", encoding="utf-8")
        self.assertEqual(check_doc.facts(p)[0], [])
        self.assertFalse((out / "doc-facts.md").exists())
        (out / "doc-facts.reply.md").write_text(f"{head}: NG｜向き: 逆になっている\n", encoding="utf-8")
        self.assertIn("facts-ng", check_doc.facts(p)[0][0])
        self.assertIn("向き: 逆になっている", check_doc.facts(p)[0][0])
        p.write_text(p.read_text(encoding="utf-8").replace("営業へ回す", "総務へ回す"), encoding="utf-8")
        self.assertIn("facts-missing", check_doc.facts(p)[0][0])

    def test_claims_of_the_chapter_are_included(self):
        p = doc("請求書は経理が受け取り、営業へ回す。\n\n<!-- claims: C2 -->")
        (p.parent / "claims.csv").write_text("id,doc,section,claim,status,evidence,owner,target,note\n"
                                             "C1,設計,§1,別の章の主張,決定,原文,経理課,both,\nC2,設計,§1,営業は翌日までに確認する,想定,原文,営業,both,\n", encoding="utf-8")
        check_doc.facts(p)
        text = (p.parent / "_check/standalone/doc-facts.md").read_text(encoding="utf-8")
        self.assertIn("> 主張の表 C2（想定）: 営業は翌日までに確認する", text)
        self.assertNotIn("別の章の主張", text)
        self.assertIn(ff.RULES["design-doc"], text)

    def test_document_without_figures(self):
        p = Path(tempfile.mkdtemp()) / "x.md"
        p.write_text("# 題\n\n## 1. 文だけ\n\n文。\n", encoding="utf-8")
        self.assertEqual(check_doc.facts(p)[0], [])


class SlideFacts(unittest.TestCase):
    def test_flow_gives_parts_and_charts_give_the_code(self):
        d = Path(tempfile.mkdtemp())
        (d / "index.qmd").write_text((ROOT / "tests/fixtures/figure_cases/slides/index.qmd").read_text(encoding="utf-8"), encoding="utf-8")
        warns, _ = lint_slides.facts(lint_slides.parse_deck(d / "index.qmd"))
        text = (d / "_check/standalone/slide-facts.md").read_text(encoding="utf-8")
        self.assertIn("facts-missing", warns[0])
        self.assertIn(ff.RULES["slides"], text)
        self.assertIn("- 「担当者が確認」→「登録」", text)
        self.assertIn('parts.bars(["窓口", "Web", "アプリ"]', text)
        self.assertIn("> 予約の受付を窓口から Web に移した。", text)            # ノートも照合の相手に入る
        self.assertNotIn("import parts", text)                                   # 図を描かないセルは入れない


class Recorded(unittest.TestCase):
    def test_cases_and_recorded_replies(self):
        """見本は合わない5枚・合う5枚。記録した返事は、見逃し1枚まで・誤って落とすのは1枚まで。"""
        cases = figure_cases.load_cases(figure_cases.CASES_DIR / "facts_cases.json")
        self.assertEqual([sum(c["expect"] == k for c in cases) for k in ("OK", "NG")], [5, 5])
        rec = json.loads((ROOT / "experiments/2026-12-29-figure-review/answers/facts.json").read_text(encoding="utf-8"))
        for run in rec:
            f = Path(tempfile.mkdtemp()) / "r.md"
            f.write_text("\n".join(run.values()), encoding="utf-8")
            got = {k[0]: v[0] for k, v in ff.read_replies(f).items()}
            self.assertGreaterEqual(sum(got[c["id"]] == "NG" for c in cases if c["expect"] == "NG"), 4)
            self.assertLessEqual(sum(got[c["id"]] == "NG" for c in cases if c["expect"] == "OK"), 1)


if __name__ == "__main__":
    unittest.main()
