---
name: explainer
description: 1人で見て聞く解説動画を Remotion（tool-docs の videos/）で作る・直す。聞き手・見たあとにしてほしいこと・長さを決め、場面ごとの骨子（問い・形・一言）の承認を取ってから台本の文を書き、声と語の時刻を作り、話す語の瞬間に画面が変わる場面を書いて、コマで検収する。映して話す発表と配る資料は slides スキル。
allowed-tools:
  - read
  - grep
  - glob
  - edit
permissions:
  allow:
    - Exec(python3)
    - Exec(npm)
    - Exec(node)
hooks:
  Stop:
    - hooks:
        - type: command
          command: "f=\"${CLAUDE_PROJECT_DIR:-}/.claude/skills/explainer/scripts/check_script.py\"; [ -f \"$f\" ] || f=\"$HOME/.claude/skills/explainer/scripts/check_script.py\"; [ -f \"$f\" ] || exit 0; exec python3 \"$f\" --hook"
          timeout: 30
---

# explainer — 1人で見て聞く解説動画を Remotion で作る

見る人は止めて質問できない。だから、話している語の瞬間に画面を変え、いま話している所を指す。
6つの段で作る：目的を決める → 台本の骨子の承認 → 台本の文 → 声と語の時刻 → 場面 → 検収と書き出し。
発表用のスライドを読み上げても分かりやすい動画にはならない（比較用の動画で確認した。`videos/2026-12-14-model-switch`）。デッキがあっても、場面は作り直す。

| 読むもの | いつ |
|---|---|
| `shared/screen_rules.md` | 骨子の「形」を決める前と、場面を書く前（画面の決まり6つと根拠。スライドと共通） |
| `references/script_format.md` | 台本を書く前（`script.md` の書き方と、検査の規則の一覧） |
| `shared/README.md` | 部品の対応（スライドの `parts.*` と動画の `videos/src/parts`）、色・書体・語の検査をどこで共有しているか |
| `videos/README.md` | コマンドと置き場所 |
| `videos/2026-12-14-model-switch/` | 見本（台本・場面・語の時刻）。値は架空の例 |

## 置き場所

1本＝1フォルダ `videos/<yyyy-mm-dd>-<name>/`（`script.md`・`Scenes.tsx`・`index.tsx`・`timeline.json`）。作るときは `cd videos && npm run new -- <yyyy-mm-dd>-<name>`（雛形 `_template` を写し、`src/videos.ts` に足す）。
声（`public/<id>/`）・`cache/`・`out/`（mp4）は git に入れない。**仕事の内容は公開リポジトリ（tool-docs）に入れない。** 仕事の動画は、リポジトリの外に作る：`npm run new -- <外のパス>/<yyyy-mm-dd>-<name>`（雛形を写し、git に入れない一覧 `videos/local.gen.ts` に足す。既にあるフォルダは `npm run link -- <フォルダ>`、外すのは `npm run link -- --remove <フォルダ>`）。部品・react・remotion は tool-docs の `videos/` のものを使うので、外のフォルダに node_modules は要らない。声は `videos/public/<id>/` に入る。tts・check・check_video・render はフォルダのパスでも呼べる。
Remotion は個人と3人以下の組織は無料。4人以上の会社の仕事として作るなら会社のライセンスが要る（本人に伝えて止める）。

## 1. 目的（生成禁止ゲート）

次が揃うまで骨子も文も書かない。質問は1回にまとめ、答えられない項目には選択肢を示す。推測で埋めない。

1. **聞き手**：誰か、何を見て知っているか（ふだん使う語）、何に関心があるか
2. **見たあとにしてほしいこと**を1つ
3. **長さ**（分。1分半〜5分を目安に、場面は1分あたり3〜4つ）と**見せる場所**（YouTube の限定公開・社内の共有など。公開は本人が手でする）
4. **声**（既定は Edge の `ja-JP-NanamiNeural`）

`script.md` の先頭の YAML に `audience`・`action`・`minutes`・`voice`・`purpose` と `status: ghost` を書く（前段の決まりはスライドと同じ。`shared/brief.py`）。
素材（数字・事実・決定）が足りないところは、文章で繕わず何が足りないかを尋ねる。数字には出典を付ける（design-doc の `claims.csv`、`measurement-integrity` スキル）。

## 2. 台本の骨子（承認を取る）

元になるデッキがあれば、ノートから下書きを1回だけ作れる：`python3 .claude/skills/explainer/scripts/script_from_deck.py decks/<name>/index.qmd videos/<id>`（1枚＝1場面、一言・目が行く所は枚の takeaway・focus、ノートの文は場面のコメントに入る。取り込んだデッキと版を `source` に残し、以後はデッキと同期しない）。下書きの問いと長さは `[要確認]` なので、本人と決める。発表の枚をそのまま読み上げず、場面は作り直す。

場面ごとに `## <id>：<段の名前>` と、**問い**（この場面が答える問い）・**形**（問い・流れ・並び・数・順位・区間・前後・まとめ）・**一言**（持ち帰ること、全角25字まで）・**目が行く所**を書く。文は書かない。
最初の場面は形を「問い」、最後は「まとめ」にする（画面の決まりの5）。値を文字で書く場面（区間・前後・順位）は形を図にする（同6）。
連読（`npm run check -- <id>` の「骨子」）を本人に見せ、承認を取ったら `status: approved` と `decided-by: 本人「…」 YYYY-MM-DD` を書く。
承認のあとで場面や一言を変えるなら、本人に見せて承認を取り直し、`<!-- reapproved: 本人「…」 YYYY-MM-DD -->` を書く（無ければ warning）。

## 3. 台本の文

- 各場面に `- <文の id>: 話す文` を書く。話し言葉で、1文は字幕の2行（全角48字）まで。
- **画面を変える語**を `[語]{合図の名前}` で囲む（例 `まず[クリック率]{flow_q1}の差が有意か。`）。1文に1つの変化（ときに1語に1つ）。文が3つ以上で合図の無い場面は warning。
- 英字・記号・小数（AUC・%・3.6）は読み方を5で聞き取って確認する。読み違えるなら文を言い換える。
- `npm run check -- <id>` で検査する（語の検査はスライドと同じ辞書。block が残ると Stop hook が止める）。

## 4. 声と語の時刻

`npm run tts -- <id>` → `public/<id>/narration.wav`（声）と `<id>/timeline.json`（文と語の時刻、合図の秒。小さいのでコミットする）。文を変えたら作り直す（変わらない文はキャッシュを使う）。
timeline.json が台本と合わなければ、検査が `timeline-stale` を出す。

## 5. 場面

- `Scenes.tsx` に場面ごとの部品を書く。合図は `cue("名前")`、文は `sent("id")`（無い名前は `npm run typecheck` で止まる）。共通の部品（`videos/src/parts`）を使い、色は `C.*`（`_brand.yml` から）だけ。
- 画面の決まり（`shared/screen_rules.md`）：1文1変化、話している所を太枠にしてほかを薄く・寄る、画面の文字は短い語と大きな数字（主張文・作り方のメモは話へ）、主な文字は40px以上、左上に段の札（`Badge`）と右上に進み具合（`Progress`）、値は図に（`NumberLine`・`HBar`）。
- `npm run studio` でコマを動かしながら直す。

## 6. 検収と書き出し

1. `.claude/skills/explainer/scripts/check_video.sh videos/<id>`（約30秒）：台本の検査 → 型の検査 → 場面ごとのコマ `_check/scene-NN.png`（一言を言い終えたところ）→ 合図ごとのコマの一覧 `_check/cues.png` → 聞き取り `_check/asr.md`（Whisper で文ごとに聞き取り、台本と違う所を出す）→ 検収の記録の照合
2. `_check/cues.png` を見て、合図の瞬間に画面が変わっているか、文字が重ならないか、話している所が太枠かを確認する
3. `_check/asr.md` の違う所を見て、読み違い（英字・記号・小数・読み方の分かれる語）なら文を言い換えて `npm run tts` からやり直す。表記の違い（粗利→あらり、有意→優位）は直さない
4. 別のコンテキストの読み手に1場面ずつ渡す（スライドと同じ読み手・同じ照合。`shared/acceptance.py`）：`_check/standalone/scene-NN.md` を `slide-reader` に、`_check/scene-NN.png` を `slide-glance` に、`--accept` が出す版を添えて。返事を `_check/standalone/scene-NN.reader.md`・`scene-NN.glance.md` にそのまま保存し、`python3 .claude/skills/explainer/scripts/check_script.py --accept videos/<id>` を走らせる。一言との照合は自分でせず、`--accept` が書く `match.md` を照合役 `takeaway-match` に渡し、返事を `match.reply.md` の末尾に足して、もう一度 `--accept` を走らせる。食い違いの場面は、場面を直して1回だけ見せ直す（順番と止めどきは `shared/rules.md`「見る順番と、直す回数」）
5. `npm run render -- <id>` → `<id>/out/<id>.mp4`。公開は本人が手でする（自動で上げない）。動画の公開先と R2 は今は作らない（本人の決定 2026-12-15）
6. 報告には、省いた検査（聞き取りを飛ばした、読み手に見せていない場面）と、直していない warning を書く

tool-docs 自体（スキル・検査・部品）の不具合や改善点は、頼まれたときだけ slides スキルの `references/feedback.md` の手順で送る。
