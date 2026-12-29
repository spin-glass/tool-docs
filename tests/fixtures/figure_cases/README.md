# 図の見本（図を見る担当を評価する）

図だけの読み手（`slide-glance`）などの、モデルが見る確認が、悪い図を見つけ、良い図を通すかを測るための架空の図12枚。
題材・数値・部署はすべて架空。`slides/index.qmd` に図解の部品の枚が6枚、`doc.md` に設計書の Mermaid の図が6つある。
言いたいこと・本文・期待する判定・欠陥の名前は `cases.json`。

```sh
.venv/bin/python scripts/figure_cases.py render            # 画像を作る（既定の保存先は ~/.cache/tool-docs/figure_cases）
.venv/bin/python scripts/figure_cases.py run --role glance  # 図だけの読み手に、1枚ずつ3回見せる（claude の CLI が要る）
.venv/bin/python scripts/figure_cases.py show --role glance # 答えと、期待する判定を並べて出す
```

- 回すのは、担当の指示文（`.claude/agents/`）かモデルを変えたときだけ。ふだんのテストはモデルを呼ばない。
- 結果は `experiments/2026-12-29-figure-review/README.md` に、日付とモデルの別名を付けて足す。前の結果は書き換えない。
- 見逃しが実際の図で見つかったら、架空の題材に直して1枚足す。仕事の資料・ほかのアプリの記事・他人の図は入れない。

`cases.json` の期待（`expect`）：`true`＝通る、`false`＝通らない、`null`＝どちらもあり得る境目か、その担当が見ないもの。
`match` は「読み手の答えが言いたいことと同じか」、`facts` は「図の中身が本文にあるか」、`design` は「いいえ」になるはずの項目。
`facts` の評価は `facts_cases.json`（合わない5枚・合う5枚）で、上の図のうち7枚と、照合だけに使う `facts.md` の3つを使う。
