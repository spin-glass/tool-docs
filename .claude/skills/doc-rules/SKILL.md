---
name: doc-rules
description: PR Description（プルリクエストの題と本文）など、スライド・設計書・解説動画のほかの文書を書く・直すときに使う。gh pr create・gh pr edit の前に、決まり（何を変えたか・なぜ・確認したこと・確認していないこと・影響）に合わせて本文を書き、言葉と形の検査を通す。シートの見出しや返事の下書きの語の検査にも使う。
allowed-tools:
  - read
  - grep
  - glob
  - edit
permissions:
  allow:
    - Exec(python3)
hooks:
  PreToolUse:
    - matcher: "Bash"
      hooks:
        - type: command
          command: "f=\"${CLAUDE_PROJECT_DIR:-}/.claude/skills/doc-rules/scripts/pr_hook.py\"; [ -f \"$f\" ] || f=\"$HOME/.claude/skills/doc-rules/scripts/pr_hook.py\"; [ -f \"$f\" ] || exit 0; exec python3 \"$f\""
          timeout: 15
---

# doc-rules — スライド・設計書・解説動画のほかの文書を書く

読み手に通じる文書を、指示の文ではなく決まりと検査で作る。スライドは `slides`、設計書は `design-doc`、解説動画は `explainer` を使う。
このスキルは、そのほかの文書を扱う。決まりがある種類は次のとおり。種類が増えたら、この表に行が足される。

| 種類 | 文書 | 書くときに読む決まり | 検査 |
|---|---|---|---|
| `pr` | PR Description（プルリクエストの題と本文） | `references/pr.md` | `scripts/check_text.py --type pr` |
| `text` | そのほかの文（シートの見出し・説明の文・返事の下書き） | — | `scripts/check_text.py` |

スクリプトは、このスキルのフォルダの `scripts/` にある（このスキルを持つリポジトリの中では `.claude/skills/doc-rules/scripts/`、
ほかのリポジトリでは `~/.claude/skills/doc-rules/scripts/`）。下の `<scripts>` はそのパスに置き換える。

## PR Description を書く

1. `references/pr.md` を読む。リポジトリに PR のテンプレート（`.github/pull_request_template.md` など）があれば、その見出しに合わせる。
2. 本文をファイルに書く（リポジトリの外。例：`/tmp/pr_body.md`）。
3. 検査する。block を0にする。warning は直すか、直さない理由を言えるようにする。

   ```sh
   python3 <scripts>/check_text.py --type pr --title "題" /tmp/pr_body.md
   ```

4. `gh pr create --title "題" --body-file /tmp/pr_body.md` で作る。
5. レビューの間に差分が変わったら、本文を読み直し、合わなくなった所を `gh pr edit --body-file` で直す。

このスキルを呼んだセッションでは、`gh pr create`・`gh pr edit` の前にフックが同じ検査を走らせる。block があれば止まり、理由が返る。
warning だけのときは、同じ題と本文での1回目だけ止まる（直さない理由があれば、同じコマンドをもう一度実行すれば通る）。
`--fill` や変数など、本文を読めない形のコマンドは止めない。フックを読まないエージェント（Devin など）は、手順3を自分で走らせる。

## そのほかの文の語を見る

資料のほかに利用者が読む文（シートの見出し・説明の文・返事の下書き）は、ファイルに書いて語の検査だけを通す。

```sh
python3 <scripts>/check_text.py 説明.md
```

## 決まりを書く場所

- どの言葉の規則がどの種類の文書に効くかは、決まりの台帳（リポジトリの `shared/rules.md`）が正本。文書を書くときに読む必要は無い。
- 利用者が「この語を使わない」と決めた語は、利用者ごとの辞書（`~/.config/tool-docs/ng_words.md`。改名前の `~/.config/tool-slides/` にだけあれば、そのファイル）に書く。
  PR Description に効かせる語は、囲みの1行目を ```` ```ng:banned pr ```` にする（社名など、公開の PR に書かない語）。
- 決まりへの指摘や不具合は、利用者に頼まれたときに、`slides` スキルの `references/feedback.md` の手順で作者に送る。
