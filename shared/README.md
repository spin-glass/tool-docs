# shared — スライドと解説動画で共有する仕組み

同じ決まりを2か所で持たないために、`slides`（Quarto）・`design-doc`・`explainer`（Remotion の解説動画）が同じものを使う。
スクリプトは `Path(__file__).resolve()` からこのフォルダを探すので、スキルは `~/.claude/skills/` へリンクで入れる（コピーすると見つからない）。

| 仕組み | 正本 | スライド | 解説動画 |
|---|---|---|---|
| 色・書体 | `_brand.yml` → `.claude/skills/slides/scripts/brand.py`（他のリポジトリが呼ぶので置き場所は据え置き） | テーマの `$brand-*`、`parts.py`・`figs.py`・`imgfig.py` | `brand.py --json` → `videos/src/brand.json`、`brand.py --font` → `videos/public/fonts/` |
| 語の検査（使わない語・未確定の記述・上からの言い方・中身のない語・職場で使わない言い方・決めさせる言い方・見たか分からない資料・作り手の呼び名） | `shared/textcheck.py`＋辞書 `.claude/skills/slides/references/ng_words.md`＋利用者ごとの辞書 | `lint_slides.py`（枚の本文と `--text`）、`check_doc.py` | 台本の文の検査 |
| どの規則がどの種類の文書に、どの重さで効くか（決まりの台帳） | `shared/rules.md`（`textcheck.rules_for` が読む）。事例は `tests/fixtures/rule_cases.md` | 列 `slides`・`design-doc`・`text` | 列 `script` |
| 図の語・数値・矢印が本文にあるかの照合（箱と矢印は機械で一覧にする） | `shared/figure_facts.py`＋`.claude/agents/figure-facts.md` | `lint_slides.py --facts`・`check_doc.py --facts` | — |
| 図のデザインのレビュー（5項目。直すのは印と位置だけ）と、悪くなった直しを戻す判定 | `shared/figure_design.py`＋`.claude/agents/figure-design.md`、`acceptance.regressed` | `lint_slides.py --design`・`check_doc.py --design` | 戻す判定だけ |
| 図の確認を何を・だれが見るかと、直す回数の上限 | `shared/rules.md`「図の決まり」（`tests/test_figure_rules.py` が実際の検査と比べる） | 列 `slides`・`design-doc` | 列 `script` |
| 作る前に決める項目（聞き手・してほしいこと・長さ・骨子の承認と承認し直し） | `shared/brief.py` | デッキの頭の `<!-- audience: … -->` | 台本 `script.md` の先頭の YAML |
| 検収の記録（別のコンテキストの読み手の返事を、今の版と比べる。言いたいこととの照合も別の担当） | `shared/acceptance.py`＋`.claude/agents/slide-reader.md`・`slide-glance.md`・`takeaway-match.md` | 1枚＝1単位（`_check/standalone/slide-NN.*`）。設計書は1つの図＝1単位（`check_doc.py --accept`） | 1場面＝1単位 |
| 規則ごとの件数の記録（端末の中だけ。文とファイル名は残さない） | `shared/rulelog.py`、集計は `scripts/rule_report.py` | `lint_slides.py`・`check_doc.py`・`check_text.py` | `check_script.py` |
| Stop hook の仕組み（このセッションが書き換えたファイルだけを見る・同じ Stop の2回目は何もしない・続けて止めた回数の上限） | `shared/stophook.py` | `lint_slides.py --hook` | `check_script.py --hook` |
| 画面の決まり（1文1変化、話している所を指す、短い語と大きな数字、問い・現在地・まとめ、値は図に） | `shared/screen_rules.md` | `slides` スキル | `explainer` スキル |
| 数字の出典と主張の表 | `.claude/skills/design-doc/scripts/claims.py`、`measurement-integrity` スキル | `claims.csv` | 台本の数字にも同じ表を使う |

## 部品の対応

描き方（スライドは HTML を返す Python、動画は React）は別に書き、名前と見た目の決まりを揃える。

| 形 | スライド（`parts.py`） | 動画（`videos/src/parts`） |
|---|---|---|
| 大きな数字 | `parts.stat` | `BigNumber` |
| 流れ・分岐 | `parts.flow`（D2） | `Box`・`Arrow` |
| 並び・段階 | `parts.cards`・`parts.steps` | 場面ごとに `Box`・`NumDot` で組む |
| 横棒 | `parts.bars`・`parts.echart_bars` | `HBar` |
| 章・段の札 | `parts.badge` | `Badge` |
| 札（判定・結論） | `.outcome`・`[…]{.lead}` | `Pill` |
| 数直線と区間 | `parts.interval` | `NumberLine` |
| 冒頭の問い | `parts.question` | 問いの場面（見本の `Hook`） |
| 話している所を指す | `parts.focus`＋`parts.step`、`parts.flow(stops=…)`（いまの段を太枠・前の段を薄く） | `Box` の `focus`・`dim`、合図 `cue()` |
| いまどこか | YAML の `progress: true`（章の番号と右上の進み具合） | `Badge`・`Progress` |
