# 文書の決まりの台帳

どの決まりが、どの種類の文書に、どの重さで効くかを、この1枚で持つ。`shared/textcheck.py` が下の2つの表を読み、
各スキルの検査はこの表のとおりに動く。表と実際の動きが合っていることは、事例（`tests/fixtures/rule_cases.md`）のテスト
`tests/test_rule_cases.py` が見る。

文書を書くときに、この表を読む必要は無い。読むのは、決まりを足す・止める・効く範囲を変えるときだけ。

## 文書の種類

| 種類 | 何の文書か | 検査 | 書くときに読む決まり |
|---|---|---|---|
| slides | Quarto のデッキ（映して話す発表・配って読む資料） | `lint_slides.py` | `slides` スキル |
| design-doc | 設計書（Markdown） | `check_doc.py` | `design-doc` スキル |
| script | 解説動画の台本（`script.md`） | `check_script.py` | `explainer` スキル |
| pr | PR Description（プルリクエストの題と本文） | `check_text.py --type pr` | `doc-rules` スキルの `references/pr.md` |
| text | そのほかの文（シートの見出し・説明の文・返事の下書き） | `check_text.py`（`lint_slides.py --text` も同じ） | `doc-rules` スキル |

## 言葉の決まり

セルの読み方：`○` は「重さ」の列の重さで効く。`block`・`warning` は、その種類だけ重さを変える。`—` は効かない。
`独自` は、その種類の検査が自分の数え方で見る（1枚に何個まで、など）。状態が「止めた」で始まる行は、どの種類にも効かない。

| 規則 | 何を見るか | 語の出どころ | 重さ | slides | design-doc | script | pr | text | 元の指摘 | 状態 |
|---|---|---|---|---|---|---|---|---|---|---|
| banned-word | 利用者が使わないと決めた語 | 利用者ごとの辞書の `ng:banned` | block | ○ | ○ | ○ | — | ○ | 受信箱 #16 | 有効 |
| placeholder | 未確定のまま残った記述 | 辞書の `ng:placeholder` | block | ○ | 独自 | ○ | warning | ○ | 作ったときの決まり | 有効 |
| wording | 職場で使わない言い方 | 辞書の `ng:wording` | warning | ○ | ○ | ○ | ○ | ○ | 受信箱 #22 | 有効 |
| buzzword | 中身のない語 | 辞書の `ng:buzzword` | warning | ○ | ○ | ○ | — | ○ | 作ったときの決まり | 有効 |
| tone | 上からの言い方 | 辞書の `ng:tone` | warning | ○ | — | ○ | — | ○ | 受信箱 #16 | 有効 |
| hedge | 言い切りを避ける語・前置き | 辞書の `ng:hedge` | warning | 独自 | 独自 | 独自 | — | — | 作ったときの決まり | 有効 |
| asks-decision | 読み手に決めさせる言い方 | `textcheck.py` の正規表現 | warning | block | — | ○ | — | ○ | 受信箱 #16 | 有効 |
| audience-unseen | 聞き手が見たか分からない資料への参照 | `textcheck.py` の正規表現 | warning | ○ | — | ○ | — | ○ | 受信箱 #16 | 有効 |
| coined-term | 作り手が付けた呼び名 | `textcheck.py` の正規表現 | warning | ○ | 独自 | ○ | — | ○ | 受信箱 #16 | 有効 |
| filler | 一般論・文書についての前置き・言わなくても通じること | `design-doc` の `ng_doc.md` | warning | — | 独自 | — | — | — | 設計書への指摘（2026-10） | 有効 |

辞書は `.claude/skills/slides/references/ng_words.md`（語の一覧。1行1正規表現）と、利用者ごとの辞書
（`~/.config/tool-slides/ng_words.md`）。利用者ごとの辞書の語は、表でその規則が効く種類に効く。

PR Description（`pr`）では、利用者が使わないと決めた語（`banned-word`）は、囲みに `pr` か `*` と書いた語だけが効く。
資料で使わないと決めた語には、コードの説明ではふつうに使う語があるので、そのまま PR に広げない。
PR Description の形の決まり（本文が空・見出しだけの節・確認したことの記述・題）は、`doc-rules` スキルの `references/pr.md`。

## 辞書の語を、決まった種類の文書だけに効かせる

辞書の囲みの1行目に、文書の種類を書く。書いた語は、その種類の文書だけに効く（表でその規則が `—` の種類でも効く）。
`*` は全部の種類。種類を書かない囲みは、今までどおり、表のとおりに効く。

````markdown
```ng:banned text
（シートの見出しと返事の下書きだけで使わない語）
```

```ng:banned pr
（公開の PR に書かない語。社名など、端末ごとに足す）
```

```ng:banned *
（どの文書でも使わない語）
```
````

この書き方を読めない古い版の検査は、種類を書いた囲みを読み飛ばす（書いた語は効かないが、ほかの文書を誤って止めることも無い）。
