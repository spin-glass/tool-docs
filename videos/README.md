# videos — 解説動画（Remotion）

1人で見て聞く解説動画を、Remotion（React）で作る。発表・配布のスライド（`decks/`、Quarto）とは別の作り方で、色・書体・語の検査・画面の決まりは同じ正本から読む（`shared/README.md`）。
手順は `explainer` スキル（`.claude/skills/explainer/SKILL.md`）。Node はこのフォルダの中に閉じる（`tools/d2/` と同じ考え）。

```sh
cd videos
npm ci                                              # 初回だけ（node_modules 約260MB＋初回の描画で Chrome Headless Shell）
npm run new -- 2026-12-20-<name>                    # 雛形（_template）を写して src/videos.ts に足す
npm run new -- ~/work/videos/2026-12-20-<name>      # リポジトリの外に作る（仕事の動画など）。git に入れない local.gen.ts に足す
npm run link -- <外のフォルダ> | --remove <外のフォルダ> | --list   # 外の動画の一覧
npm run check -- 2026-12-14-model-switch            # 台本 script.md の検査と骨子の連読
npm run tts -- 2026-12-14-model-switch              # 台本 → 声（public/<id>/narration.wav）と語の時刻（<id>/timeline.json）
npm run studio                                      # ブラウザで1コマずつ確認しながら直す
npm run render -- 2026-12-14-model-switch           # → 2026-12-14-model-switch/out/2026-12-14-model-switch.mp4
node scripts/stills.mjs 2026-12-14-model-switch /tmp/x flow=28.4   # 指定した時刻のコマを PNG に
npm run typecheck                                   # 合図・文の名前の間違いもここで止まる
```

| 場所 | 中身 |
|---|---|
| `src/parts/` | 共通の部品：外枠と字幕（`VideoFrame`・`Subtitle`）、場面（`Scene`）、段の札（`Badge`）、進み具合（`Progress`）、札（`Pill`）、箱と矢印（`Box`・`Arrow`）、大きな数字（`BigNumber`）、数直線（`NumberLine`）、横棒（`HBar`）、時刻の扱い（`makeTimeline`・`prog`・`usePop`） |
| `src/brand.json` | `_brand.yml` から書き出した色（`npm run brand`。手で直さない。テストが一致を見る） |
| `public/` | 書体（`scripts/font.sh` がスライドと同じ Noto Sans JP を置く）と声。作り直せるので git に入れない |
| `src/videos.ts` | 動画の一覧。1本＝1フォルダで、フォルダ名を id にする（`npm run new` が足す） |
| `<yyyy-mm-dd>-<name>/` | 1本：`script.md`（台本の正本。書き方は `.claude/skills/explainer/references/script_format.md`）、`Scenes.tsx`（場面）、`timeline.json`（語の時刻。生成物だが小さいのでコミット）、`cache/`・`out/`（git に入れない） |
| `_template/` | 雛形（骨子だけの台本と、問い・まとめの2場面） |
| `local.gen.ts` | リポジトリの外の動画の一覧（`npm run link` が書く生成物。git に入れない） |
| `webpack-override.mjs`・`remotion.config.ts` | 別名 `@tool-slides/parts`・`@tool-slides/video`（場面は部品をここから読む）と、外のフォルダからも react・remotion をこの node_modules で引く設定 |

見本 `2026-12-14-model-switch/` は、新しいモデルを全ユーザーに出すかの判断の順番（1分21秒）。値は `decks/2026-10-25-gsap-demo` と同じ架空の例。
Remotion の利用条件：個人と3人以下の組織は無料。4人以上の会社の仕事に使うなら会社のライセンスが要る（https://www.remotion.dev/docs/license/faq）。
