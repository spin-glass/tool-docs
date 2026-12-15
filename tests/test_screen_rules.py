"""映して話すスライドの画面の決まり（shared/screen_rules.md）：lint の warning と、図解の部品（parts.interval・question・step・
flow の stops）と、いまどこか（filters/progress.lua）を確かめる。

    .venv/bin/python -m unittest tests.test_screen_rules -v
"""
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["TOOL_SLIDES_NG_WORDS"] = os.path.join(tempfile.gettempdir(), "tool-slides-tests-no-user-ng.md")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / ".claude/skills/slides/scripts"))
import lint_slides as lint  # noqa: E402
import parts  # noqa: E402

NG = lint.load_ng_words(lint.NG_WORDS_FILE)
HEAD = """---
title: "t"
{extra}
---

<!-- audience: 経理部長 -->
<!-- action: 知っておく -->
<!-- minutes: 5 -->
<!-- budget: 4 -->
<!-- status: approved -->
"""


def rules(body: str, extra: str = "") -> list[str]:
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "index.qmd"
        p.write_text(HEAD.format(extra=extra) + body, encoding="utf-8")
        return [i.rule for i in lint.check_screen_rules(lint.parse_deck(p))]


GOOD = """
## 締めは遅れないか {kicker="問い"}

本文。

## 照合の流れ {kicker="流れ"}

本文。

::: notes
1文目。2文目。3文目。
:::

```{python}
#| output: asis
print(parts.flow("A -> B", stops=[1]))
```

## 3つを順に見る {kicker="まとめ"}

本文。
"""


class Lint(unittest.TestCase):
    def test_good(self):
        self.assertEqual(rules(GOOD), [])

    def test_question_and_recap(self):
        got = rules(GOOD.replace('## 締めは遅れないか {kicker="問い"}', '## 締めは遅れない {kicker="結論"}')
                    .replace('{kicker="まとめ"}', '{kicker="次"}'))
        self.assertEqual(sorted(got), ["question-missing", "recap-missing"])
        self.assertEqual(rules(GOOD.replace("## 締めは遅れないか {kicker=\"問い\"}", "## 締めは遅れないか？")), [])

    def test_no_steps(self):
        self.assertIn("no-steps", rules(GOOD.replace('stops=[1]', '')))
        self.assertEqual(rules(GOOD.replace('stops=[1]', '').replace("1文目。2文目。", "1文目。")), [])

    def test_interval_and_maker_note(self):
        body = GOOD.replace("本文。\n\n## 照合の流れ", "差は −571〜+137万円/月。\n\n::: {.source}\n並び替えは GSAP Flip\n:::\n\n## 照合の流れ")
        self.assertNotEqual(body, GOOD)
        self.assertEqual(sorted(rules(body)), ["interval-text", "maker-note"])

    def test_only_talk_decks(self):
        bad = GOOD.replace('## 締めは遅れないか {kicker="問い"}', '## 締めは遅れない {kicker="結論"}').replace('stops=[1]', '')
        for extra in ("motion: false", "density: document"):
            self.assertEqual(rules(bad, extra), [], extra)

    def test_gsap_demo_is_flagged(self):
        # 比較用の動画のもとになったデッキ（作り方のメモ・話すあいだ変わらない流れ図・文字の区間）が拾われる
        deck = lint.parse_deck(ROOT / "decks/2026-10-25-gsap-demo/index.qmd")
        got = {i.rule for i in lint.check_screen_rules(deck)}
        self.assertTrue({"no-steps", "maker-note", "interval-text"} <= got, got)


class Parts(unittest.TestCase):
    def test_interval(self):
        h = parts.interval(-571, 137, axis=(-600, 200), ticks=[-600, 0, 200], unit="万円/月")
        self.assertIn('class="zero"', h)                       # 0 の赤い線
        self.assertIn(">−571<", h)
        self.assertIn(">+137<", h)
        self.assertIn('aria-label="−571〜+137万円/月 の区間"', h)
        self.assertIn('class="zero"', parts.interval(10, 20))                  # 既定の幅は 0 を含む（0 から離れているかを見せる）
        self.assertNotIn('class="zero"', parts.interval(10, 20, axis=(5, 25)))   # 0 を含まない数直線には引かない
        with self.assertRaises(ValueError):
            parts.interval(3, 1)

    def test_question_and_step(self):
        h = parts.question("新しいモデルを、\n【全ユーザー】に出していいか", ["差は有意？", "伸び？"])
        self.assertIn('<span class="hl">全ユーザー</span>', h)
        self.assertEqual(h.count('class="ig-chip"'), 2)
        self.assertIn('aria-label="新しいモデルを、全ユーザーに出していいか"', h)
        self.assertEqual(parts.step(2, "<b>x</b>"), '<div class="fragment" data-ig-step="2">\n<b>x</b>\n</div>\n')
        # 空行があると pandoc が raw HTML を閉じ、次の枚を前の枚の中に入れる（実測 2026-12-14）
        h = parts.focus(parts.step(1, parts.stat(11, unit="%", label="差")), parts.step(2, parts.interval(-5, 3)))
        self.assertTrue(h.startswith('<div class="ig-focus">'))
        self.assertNotRegex(h, r"\n[ \t]*\n")

    def test_flow_stops_markup(self):
        # D2 を描かずに、stops の印だけを確かめる（描くのは node が要る。見本のデッキの描画で確かめる）
        src = Path(parts.__file__).read_text(encoding="utf-8")
        self.assertIn('data-ig-stops=', src)
        self.assertIn('data-ig-draw=', src)

    @unittest.skipUnless((ROOT / "tools/d2/node_modules/@terrastruct/d2").is_dir(), "tools/d2 で npm ci が要る")
    def test_flow_text_px_and_label_mask(self):
        # 画面の決まり4（1280×720 で27px）: text_px で拡大の上限を変え、render_check が比べる印（data-ig-text）を付ける
        body = 'grid-rows: 2\ngrid-columns: 1\nA: 問い\nB: 結果 {class: out}\nA -> B: いいえ\n'
        with tempfile.TemporaryDirectory() as d:
            h = parts.flow(body, cache_dir=d)
            h27 = parts.flow(body, cache_dir=d, text_px=27)
        vb = float(re.search(r'viewBox="0 0 ([\d.]+)', h).group(1))
        self.assertIn(f"--ig-max:{vb * 0.8:.0f}px", h)          # 既定は24px（30px の0.8倍）
        self.assertNotIn("data-ig-text", h)
        self.assertIn(f"--ig-max:{vb * 0.9:.0f}px", h27)
        self.assertIn('data-ig-text="27"', h27)
        # 縦にまっすぐ引いた線の「いいえ」: 文字の下の線を消す切り抜きに高さが入る（D2 は仮名の高さを 0 と測る）
        self.assertNotRegex(h, r'<rect [^>]*height="0" fill="black"')
        self.assertRegex(h, r'<rect [^>]*height="26\.88" fill="black"')
        with self.assertRaises(ValueError):
            parts.flow(body, cache_dir=d, text_px=0)


class Theme(unittest.TestCase):
    def test_motion_and_filters(self):
        js = (ROOT / "theme/motion-gsap.html").read_text(encoding="utf-8")
        for name in ("drawSteps", "focusSteps", "refocus", "clearFocus", ".ig-interval .iv", ".ig-chip"):
            self.assertIn(name, js)
        q = (ROOT / "_quarto.yml").read_text(encoding="utf-8")
        filters = re.findall(r"filters/([\w-]+)\.lua", q)
        self.assertLess(filters.index("progress"), filters.index("strip-comments"))   # 付録の印を読むので先
        self.assertLess(filters.index("progress"), filters.index("kicker"))           # 番号は kicker.lua が描く
        css = (ROOT / "theme/infographic.scss").read_text(encoding="utf-8")
        for cls in (".ig-past", ".ig-now", ".ig-interval", ".ig-question", ".ig-progress", ".kn"):
            self.assertIn(cls, css)


if __name__ == "__main__":
    unittest.main()
