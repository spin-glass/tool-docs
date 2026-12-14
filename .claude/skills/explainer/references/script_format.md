# 台本 script.md の書き方

台本の正本は `videos/<id>/script.md`（Markdown）。本人が読み直しやすく、スライドと同じ語の検査にかけられる。
`tts.py` がここから声と `timeline.json` を作り、`Scenes.tsx` は `timeline.json` の合図の時刻で画面を変える。

```markdown
---
title: 新しいモデルを、全ユーザーに出していいか
audience: 自分（部品と画面の決まりの見本）。A/Bテストの有意差と信頼区間は知っている
action: 切替の判断を、有意か→伸びは十分か→コストに見合うかの順に見る
purpose: いま話している所が分かる画面にする
minutes: 1.5
voice: ja-JP-NanamiNeural
status: approved
decided-by: 本人「…」 2026-12-14
source: decks/2026-10-25-gsap-demo のノート（取り込んだデッキと版。無ければ書かない）
---

## flow：判断の順番 {hold=1.6}
問い: どの順で確認するか
形: 流れ（3つの問いと分かれ道）
一言: 有意か、1割以上か、コストの順に止まる
目が行く所: いま話している問いの箱

- s1: 上から順に見ます。
- s2: まず[クリック率]{flow_q1}の差が有意か。
```

| 所 | 書き方 |
|---|---|
| 先頭の YAML | `audience`・`action`・`minutes`（分。小数可）・`voice`・`status`（`ghost`＝骨子だけ／`approved`＝骨子を本人が承認）は必須。`purpose`・`title`・`decided-by`・`source` は任意（承認したら `decided-by` を書く） |
| 場面の見出し | `## <id>：<段の名前>`。id は英字で始め、`Scenes.tsx` の `sceneSpan("id")` と同じにする。段の名前は左上の札に出す語。`{hold=1.6}` は話し終えてから図を見せる秒 |
| 骨子 | `問い:`・`形:`・`一言:`・`目が行く所:` を1行ずつ。承認を取るのはここ |
| 文 | `- <文の id>: 話す文`。文の id は台本の中で重ならない |
| 合図 | 文の中の `[語]{名前}`。名前は英字で始め、台本の中で重ならない。その語を言い始める時刻（秒）が `cue("名前")` になる |
| メモ | `<!-- -->` の中（検査も声も読まない） |

## 検査の規則（check_script.py）

| 規則 | 重さ | 何を見るか |
|---|---|---|
| gate-missing・gate-minutes・gate-status | block | 前段の項目が無い・未確定・長さが数でない・status が ghost/approved でない（`shared/brief.py`、スライドと同じ） |
| scene-missing・scene-id・sentence-id・cue-duplicate | block | 場面が無い、場面・文・合図の名前の重なり |
| ghost-body | block | 骨子の承認（approved）の前に文を書いた |
| sentence-missing | block | 承認したのに話す文の無い場面 |
| banned-word・placeholder | block | 使わないと決めた語・未確定の記述（`shared/textcheck.py`、スライドと同じ辞書） |
| tone・buzzword・wording・asks-decision・audience-unseen・coined-term | warning | 上からの言い方・中身のない語・職場で使わない言い方・決めさせる言い方・見たか分からない資料・作り手の呼び名 |
| outline-missing・takeaway-long・scene-label・decided-by-missing | warning | 骨子の欠け、一言が全角25字超、段の名前が無い、承認した人の記録が無い |
| sentence-long・cue-markup・stray-line・hedge | warning | 文が字幕2行（全角48字）超、合図の書き方の崩れ、骨子でも文でもない行、ヘッジ語が1場面に2つ以上 |
| cue-missing・question-missing・recap-missing | warning | 画面の決まり：文が3つ以上で合図の無い場面、最初が問いでない、最後がまとめでない（`shared/screen_rules.md`） |
| approved-outline-changed | warning | git の HEAD の承認済みの版から場面か一言が変わった（承認し直しの記録があれば見ない） |
| timeline-missing・timeline-stale・timeline-broken | warning／block | timeline.json が無い・台本と合わない（`npm run tts -- <id>`）・読めない |
