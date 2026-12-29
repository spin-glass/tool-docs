#!/usr/bin/env python3
"""Quarto スライド (.qmd) の lint。標準ライブラリのみ。

使い方:
  python lint_slides.py decks/foo/index.qmd      # 人間向けレポート（違反＋タイトル連読リスト）
  python lint_slides.py --titles decks/foo/index.qmd  # タイトル連読リストのみ（ゴーストデッキ承認用）
  python lint_slides.py --standalone decks/foo/index.qmd  # 本編の各枚の見える文だけを1枚1ファイルに書き出す
                                                 # （_check/standalone/slide-NN.md。他の枚を知らない slide-reader に1枚ずつ読ませる）
  python lint_slides.py --text 説明.md             # qmd 以外の文（シートの見出し・説明の文・返事の下書き）に語の検査だけ
  python lint_slides.py --accept decks/foo/index.qmd  # 検収の記録（slide-reader・slide-glance の返事）を今の枚と比べる
  python lint_slides.py --facts decks/foo/index.qmd   # 図の語・数値・矢印が本文・ノート・主張の表にあるかの照合
  python lint_slides.py --design decks/foo/index.qmd  # 図のデザインのレビュー（印の意味・数値の位置など）
  python lint_slides.py --changed decks/foo/index.qmd # git の HEAD から変わった枚の PNG の番号（check_deck.sh --quick）
  python lint_slides.py --quick decks/foo/index.qmd   # <!-- pace: quick --> と同じ。止めるのは placeholder・無い画像・使わない語だけ
  python lint_slides.py                          # decks/**/index.qmd を全部
  python lint_slides.py --hook                   # Stop hook。git で変更のある deck のうち、このセッションが
                                                 # 書き換えたものだけを検査し（会話の記録で判定。読めなければ全部）、
                                                 # 違反があれば {"decision":"block","reason":...} を出す

画像: `![代替テキスト](パス)` のファイルが無ければ block、代替テキストが空なら warning。
      図を描くコードセル（plt. / imgfig. など）に `#| fig-alt:` が無ければ warning。
      画像を並べた図（imgfig.*_figure）のスライドに選び方（すべて・等間隔・上位…）の記載が無ければ warning。
承認後: git の HEAD の版が status: approved なら、budget の書き換えを block、本編のタイトルの変更・追加を warning
      （本人の承認を取り直した記録 <!-- reapproved: 本人「…」 YYYY-MM-DD --> を新しく書けば見ない）。
行動が「選ぶ・判断する」のデッキで、最後の枚に図も表も無ければ warning（判断の根拠を付録へ送らない）。
標本: 見出しの {denominator="…"} を1枚でも書いたデッキでは、数字のある本編の枚に宣言が無ければ warning。
動き: YAML の motion は true（既定）/ false だけ。false のデッキに段階送り（fragment・data-ig-step・並び替え）があれば warning。
本文の字数・行数に <style>・<script> の中は数えない。
図の中の文字（parts.flow・{mermaid}・archfig.draw・schedule.draw・parts.cards／steps・ax.text）も数え、本文と足して上限を
      超えれば figure-chars、1つの図のラベルが多ければ figure-text。1枚の要素（箇条・表のデータの行・段落・カード・図の箱・画像）が
      6個以上なら elements（いずれも warning）。
骨子の各枚の <!-- takeaway: 持ち帰る一言 --> と <!-- focus: 目が行く所 --> が無ければ warning（takeaway-missing）。

終了コード（通常モード）: 0=block違反なし / 2=block違反あり
閾値は下の LIMITS。最初の2〜3デッキで較正する（references/evidence.md）。
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
# スライドと解説動画で共有する仕組み（<repo>/shared/。語の検査・前段の項目・検収の記録）
_SHARED = Path(__file__).resolve().parents[4] / "shared"
if not (_SHARED / "textcheck.py").is_file():
    sys.exit(f"tool-docs の shared/ が見つからない: {_SHARED}（スキルはコピーせず、リポジトリへのリンクで入れる）")
sys.path.insert(0, str(_SHARED))
import acceptance as _accept  # noqa: E402
import figure_design as _design  # noqa: E402
import figure_facts as _facts  # noqa: E402
import rulelog  # noqa: E402
import brief  # noqa: E402
import stophook  # noqa: E402
import textcheck  # noqa: E402
from textcheck import (ASK_DECIDE_RE, BACKREF_RE, COINED_RE, COMMENT_RE, PREFACE_RE, QUOTE_RE,  # noqa: E402,F401
                       WORDING_HINT, strip_md, zen_len)

NG_WORDS_FILE = textcheck.NG_WORDS_FILE

# ---- 閾値（要較正） -------------------------------------------------------
LIMITS = {
    "bullets_block": 5,        # bullets > 5 で block
    "bullets_warn": 3,         # bullets > 3 で warning（目標3）
    "lines_block": 15,         # 1枚 > 15行で block
    "body_chars_block": 250,   # 本文 > 全角250字で block
    "title_chars_block": 40,   # 完全文のタイトル（title-style: sentence）> 全角40字で block
    "short_title_chars_block": 20,   # 短い見出し（title-style: short、既定）> 全角20字で block（40px で1行）
    "kicker_chars_block": 8,   # 章ラベル（{kicker="設計"}）> 全角8字で block
    "title_words_block": 15,   # 英語タイトル > 15語で block
    "code_lines_block": 10,    # 表示されるコード > 10行で block
    "hedge_per_slide_warn": 2,  # 1枚でヘッジ語 >= 2 で warning
    "hedge_ratio_warn": 0.3,   # デッキ全体でヘッジ語数 / 本編枚数 > 0.3 で warning
    "hook_max_blocks": 3,      # 同一セッションで連続 block する上限（無限ループ防止）
    "confirm_title_chars_block": 56,   # 確認型（kind: confirm）のタイトルは2行まで（40px で1行約28字）
    "check_chars_block": 40,   # 確認点（::: {.check}）は1行
    "elements_warn": 5,        # 1枚の要素（箇条・表のデータの行・カード・図の箱・数字・段落）> 5 で warning（聞き手が同時に持てるのは4前後）
    "figure_chars_warn": 60,   # 1つの図（流れ図・構成図・線表・matplotlib の文字）の文字 > 全角60字で warning
    "figure_labels_warn": 8,   # 1つの図のラベル > 8個で warning
    "takeaway_chars_warn": 25,  # 持ち帰る一言（<!-- takeaway: -->）> 全角25字で warning
}

# 文書型（front matter に density: document）。配布して読ませる文書型のデッキだけ、本文の量の上限を緩め、タイトルの
# 体言止めを許す。宣言の無いデッキの判定は変えない（references/rules.md の「文書型の密度」）
DENSITY_LIMITS = {
    "document": {"bullets_block": 8, "bullets_warn": 6, "lines_block": 25, "body_chars_block": 500, "elements_warn": 8},
}

REQUIRED_META = ("audience", "action", "minutes", "budget", "status")
# タイトルの様式（YAML の title-style）。short＝章ラベル＋短い見出し（既定。`## 見出し {kicker="章"}`、体言止め可、主張は本文の
# `[文]{.lead}`）／sentence＝完全文のアクションタイトル（旧来の既定。全角40字以内・述語で終える）。確認型（kind: confirm）は sentence
TITLE_STYLES = ("short", "sentence")
KICKER_RE = re.compile(r"\bkicker\s*=\s*\"([^\"]*)\"")
STATUSES = brief.STATUSES
# 作り込みを時間に合わせる（<!-- pace: quick --> か careful。書かなければ careful）。quick は「数分で開きたい」とき:
# Stop hook と check_deck.sh が止めるのは下の block だけにし、描くのは直した枚だけ、検収の記録（slide-reader・PNG の一言）は求めない。
# 省いた検査は報告に書く
PACES = ("quick", "careful")
QUICK_BLOCKS = ("placeholder", "image-missing", "banned-word")
KINDS = ("", "confirm")        # confirm = 確認型（決めたことを伝えて齟齬を確認する。design-doc スキル）
# 動きの有無（YAML の motion）。true＝枚を開くと図解の部品が動き、クリックで1段ずつ出す（既定）／false＝最終状態で出し、
# 段階送りもしない（filters/motion.lua → theme/motion-gsap.html）
MOTIONS = ("true", "false")
# 段階送り（クリックで出す前提の書き方）。motion: false では最初から全部出る
STEP_RE = re.compile(r"\bfragment\b|data-ig-step|data-ig-flip|(?<!non)incremental\b|parts\.step\(|\bstops\s*=")

# 体言止め・ラベル型タイトル
LABEL_TITLE_RE = re.compile(
    r"(について|に関して|に関する\S*|とは|の(概要|背景|現状|課題|まとめ|比較|紹介|説明|検討|分析|結果|報告|推移|一覧|全体像|ポイント))$"
    r"|^(まとめ|概要|背景|目的|はじめに|おわりに|課題|今後の(課題|展望|予定)|結論|提案|アジェンダ|目次|Q&A|質疑応答"
    r"|参考(文献|資料)?|付録|補足|考察|結果|方法|手法|現状|ご清聴ありがとうございました)$"
)
SENTENCE_END_STRIP = "。．.!！?？」』）)〕】 　"

FENCE_RE = re.compile(r"^(\s*)(`{3,}|~{3,})(.*)$")
DIV_OPEN_RE = re.compile(r"^\s*(:{3,})\s*(\{[^}]*\}|[\w-]+)\s*$")
DIV_CLOSE_RE = re.compile(r"^\s*(:{3,})\s*$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
HR_RE = re.compile(r"^\s*(-{3,}|\*{3,}|_{3,})\s*$")
BULLET_RE = re.compile(r"^\s*([-*+]|\d+[.)])\s+\S")
META_RE = re.compile(r"<!--\s*(audience-knows|audience-cares|audience-does|audience-scope|audience|purpose|action|minutes|budget|status|decided-by|kind|asks|terms|pace|undecided)"
                     r"\s*:\s*(.*?)\s*-->")
IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)[^)]*\)")
PLOT_RE = re.compile(r"\b(plt|imgfig|figs|archfig|sns|px|go|alt|motion|parts)\.\w|\.plot\(|\.savefig\(")
IMGFIG_RE = re.compile(r"\bimgfig\.\w+_figure\(")
ARCHFIG_RE = re.compile(r"\barchfig\.draw\(")
PICK_RE = re.compile(r"すべて|全数|全部|全\d+枚|等間隔|上位|下位|大きい順|小さい順|無作為|抜粋|代表")
# 画像の中身についての言い切り。縮小した画像では見落としやすい（小さく写るもの、よく似た種）ので、元の大きさで確認させる
ABSOLUTE_RE = re.compile(r"ばかり|[1一]枚も|写っていない|写らない|だけが写|しか写|例外なく|全員|全頭|どれでもない|"
                         r"だけの写真|ラベルの誤り|ラベルが誤")
# 手で書いた枚数（写真の図を使うデッキで）。数え直した後に古い値が残るので、コードで数えた値を埋める
INLINE_CODE_RE = re.compile(r"`\{(?:python|r)\}[^`]*`")
COUNT_IDIOM_RE = re.compile(r"\d+枚目|[1１一]枚(?:ずつ|[1１一]枚|あたり|につき|と引き換え)")   # 順番・1枚ずつ などは枚数でない
HAND_COUNT_RE = re.compile(r"(?<![\d.,])\d+\s*枚")
APPENDIX_RE = re.compile(r"<!--\s*appendix\s*-->")
# 確認型と主張の表（design-doc スキル）
CLAIMS_RE = re.compile(r"<!--\s*claims\s*:\s*([^>]*?)\s*-->")        # この枚の主張ID（claims.csv の id）
CHECK_COMMENT_RE = re.compile(r"<!--\s*check\s*:\s*(.*?)\s*-->")     # ゴースト段階の確認点
TBD_RE = re.compile(r"\[([^\]]*)\]\{[^}]*\.tbd\b[^}]*\}")               # まだ決めていない値（灰の点線の枠）
UNDECIDED_WORDS_RE = re.compile(r"未決|未定|確認中|決めていない|要確認")
# ---- 利用者の指摘（受信箱 #16。決まりがあっても繰り返された指摘）から足した検査 ----
# 読み手に決めさせる言い方（ASK_DECIDE_RE、shared/textcheck.py）を許すのは、デッキの頭に依頼者の言葉を残したときだけ
ASKS_OK_RE = re.compile(r"\bdecide\b")
# 聞き手が見たか分からない資料への参照（BACKREF_RE）と、作り手が付けた呼び名（COINED_RE）は shared/textcheck.py。
# 呼び名を許すのは <!-- terms: 語＝聞き手がふだん使う語である根拠 --> に書いた語だけ
# 割合・増減の数字（何件中かを添える）
RATIO_RE = re.compile(r"\d(?:\.\d+)?\s*(?:[%％]|割|ポイント|pt\b)|\d+(?:\.\d+)?\s*倍")
DENOM_RE = re.compile(r"\d[\d,]*\s*(?:件|枚|人|社|回|個|行|本|台|店|名|通|問|票|例|日|週|か月|ヶ月|年)\s*(?:中|のうち|から)|"
                      r"全\s*\d|計\s*\d|[Nn]\s*[=＝]\s*\d|\d\s*/\s*\d")
AUDIENCE_FIELDS = ("audience-knows", "audience-cares", "audience-does")
# 聞き手が書き手のチームの外にいるデッキ（<!-- audience-scope: outside -->）の、出典の行に残った社内向けの出典（受信箱 #23）。
# 出典の行を1件ずつに分け（SOURCE_SPLIT_RE）、聴衆が開ける出典（PUBLIC_REF_RE）の件は見ない。社内の文書の名前（INTERNAL_DOC_RE）が
# ある件は、公開の出典の印があっても見る
SOURCE_SPLIT_RE = re.compile(r"[、。；;｜|\n]|\s/\s")
INTERNAL_DOC_RE = re.compile(r"要件定義|要件一覧|基本設計|詳細設計|設計書|社内")
PUBLIC_REF_RE = re.compile(
    r"https?://|(?<![A-Za-z])(?:(?i:doi|arxiv|isbn|issn|pmid)(?![A-Za-z])|et al(?![A-Za-z])|"
    r"(?:ISO|IEC|IEEE|JIS|RFC|NIST|FIPS|ANSI|ETSI|ITU|ECMA|W3C|WCAG|OWASP|GDPR|CVE|CWE|FOMC)(?![A-Za-z]))|"
    r"[A-Z][A-Za-z'’-]+,?\s*[（(]?(?:19|20)\d{2}(?![-/年\d])|"                          # Bezos 2004・COLM 2024（日付は除く）
    r"(?:法律|政令|省令|条例|白書|(?<![方手用技作製語文解療])法)\s*(?:第\s*\d|§)|"
    r"(?:総務|経済産業|厚生労働|文部科学|財務|法務|国土交通|農林水産|環境|外務|防衛)省|内閣府|"
    r"(?:金融|デジタル|特許|国税|気象|消費者)庁|日本銀行|日銀|国会|審議会")
MEETING = (r"(?:打ち?合わ?せ|ミーティング|(?<![A-Za-z])MTG|定例(?:会議)?(?!会|記者)|議事録|"
           r"(?:(?<![一-龥])|(?<=進捗)|(?<=部内)|(?<=課内)|(?<=社内))会議)")
DAY = r"(?<!\d)(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}/\d{1,2}|(?:\d{1,2}月)?\d{1,2}日)(?![間\d])"
INTERNAL_REF_RES = (
    re.compile(r"§\s*\d*(?:\.\d+)*"),
    re.compile(r"(?<![A-Za-z0-9-])[A-Z]{1,5}-\d+(?:-\d+)*(?![\dA-Za-z])"),                    # REQ-03・D-01
    re.compile(r"(?:要件定義|要件一覧|基本設計|詳細設計|設計書|仕様書|手順書|議事録)[^\d]{0,6}\d+(?:\.\d+)*\s*[章節項](?!目)"),
    re.compile(rf"{DAY}.{{0,12}}?{MEETING}|{MEETING}.{{0,6}}?{DAY}"),
)
# 番号の形をした、公開の名前（モデル・データ・方式・病名）
PUBLIC_NUMBERED_RE = re.compile(r"(?:GPT|COVID|UTF|SHA|AES|CIFAR|VGG|YOLO|GLM|SP|HTTP|TLS|USB)-\d")
USER_NG_FILE = textcheck.USER_NG_FILE   # 利用者ごとの辞書（テストはここを差し替える）
# 枚ごとの「持ち帰る一言」と「目が行く所1つ」（骨子の段で書く。PNG だけを見た読み手の一言と比べる）
TAKEAWAY_RE = re.compile(r"<!--\s*takeaway\s*:\s*(.*?)\s*-->")
FOCUS_RE = re.compile(r"<!--\s*focus\s*:\s*(.*?)\s*-->")
# 本文の人名（決まっていない担当を人名で書く）。「お客さん」「皆さん」のような呼び方は人名でない
PERSON_RE = re.compile(r"(?<![一-龥々])([一-龥々]{1,4})(?:さん|氏)(?![一-龥々])")
PERSON_STOP = {"客", "皆", "各位", "患者", "利用者", "担当者", "先方", "相手", "社員", "職員", "店員", "皆様"}
# 口頭でする頼みごと
REQUEST_RE = re.compile(r"頼みます|依頼します|お願いします|お願いいたします|お願いできますか|お願いしたい")
# 問いの文（記録やコードを調べれば分かることを、質問の枚にしない）
QUESTION_RE = re.compile(r"？|でしょうか|ですか(?=[。」]|$)")
# 相手次第の日付（終える日を言い切る）。日付・時期のあとに「までに」「中に」
DEADLINE_RE = re.compile(r"(?:\d{1,2}/\d{1,2}|\d{1,2}月(?:\d{1,2}日|末|中旬|上旬|下旬)?|今週|来週|今月|来月|月末|週内|年内|年度内)"
                         r"\s*(?:まで|中)に")
DEPENDS_RE = re.compile(r"次第|レビュー|承認|回答|返事|確認(?:後|が取れ)")
# 作業の並びの枚（理由の欄を求める）。schedule.draw の行はいつも作業
WORK_SLIDE_RE = re.compile(r"作業|手順|進め方|段取り|工程|計画|順に|順番|移行|段階")

# スライドの型（Claude Design「スライド型見本」。references/slide_types.md）。型ごとに、本文に必要な書き方
TYPE_RE = re.compile(r"<!--\s*type\s*:\s*(.*?)\s*-->")
MERMAID_RE = re.compile(r"^\{mermaid")
SLIDE_TYPES = {
    "text": lambda s: True,
    "pair": lambda s: any(".pair" in a for a in s.divs),
    "outcome": lambda s: any(".outcome" in a for a in s.divs),
    "number": lambda s: any(re.search(r"\{[^}]*\.big\b", t) for _, t in s.body) or any("parts.stat(" in c for _, c in s.cells),
    "roles": lambda s: any(".roles" in a for a in s.divs),
    "timeline": lambda s: any("figs.timeline(" in c or "schedule.draw(" in c for _, c in s.cells),
    "direction": lambda s: any("figs.direction(" in c for _, c in s.cells),
    "chart": lambda s: any(PLOT_RE.search(c) and not IMGFIG_RE.search(c) and not ARCHFIG_RE.search(c)
                           for i, c in s.cells if not MERMAID_RE.match(i)),
    "architecture": lambda s: any(ARCHFIG_RE.search(c) for _, c in s.cells),
    "flow": lambda s: any(MERMAID_RE.match(i) for i, _ in s.cells) or any("parts.flow(" in c for _, c in s.cells),
    "cards": lambda s: any("parts.cards(" in c or "parts.steps(" in c for _, c in s.cells),
    "table": lambda s: any(re.match(r"\s*\|", t) for _, t in s.body) or any("Markdown(" in c for _, c in s.cells),
    "images": lambda s: bool(s.images) or any(IMGFIG_RE.search(c) for _, c in s.cells),
}
TYPE_MARKUP = {
    "pair": ":::: {.columns .pair}", "outcome": "::: {.outcome}", "number": "parts.stat(...) か [値]{.big}",
    "roles": ":::: {.columns .roles}", "timeline": "figs.timeline(...) か schedule.draw(...)", "direction": "figs.direction(...)",
    "chart": "parts.bars(...)・parts.echart_bars(...)・figs.bars(...) か図を描くセル", "flow": "parts.flow(...)（D2）か {mermaid} のセル",
    "architecture": "archfig.draw(...)",
    "cards": "parts.cards(...) か parts.steps(...)", "table": "Markdown の表",
    "images": "imgfig.*_figure(...) か ![…](…)",
}
# 図解の部品で描く型（本編がこれらを使わない text・table ばかりだと、公式 Slides 型の見本より文字だけの枚が増える）
FIGURE_TYPES = ("cards", "flow", "chart", "number", "timeline", "direction", "architecture", "images", "pair", "outcome",
                "roles")
INLINE_STYLE_RE = re.compile(r"\bstyle\s*=\s*[\"']")
RAW_OPEN_RE = re.compile(r"^\s*<(style|script)\b", re.I)          # 見た目の調整の <style>・<script> は本文として数えない
# 承認後の変更（budget・タイトル）を本人が承認し直した記録。本人の原文を「」で写す
REAPPROVED_RE = brief.REAPPROVED_RE
# 行動が「選ぶ」デッキ（最後の枚に、選択肢を比べる図か表を置く）。「決める」は確認型の「決めた点を聞く」にも出るので見ない
ACTION_CHOICE_RE = re.compile(r"選ぶ|選択|選んで|選定|採否|どれを|どちらを|判断する|承認する")
# 枚ごとの標本（分母）: 見出しの属性 {denominator="人手で分類し直した写真"}
DENOMINATOR_RE = re.compile(r"\bdenominator\s*=\s*\"([^\"]*)\"")
SOURCE_SPAN_END_RE = re.compile(r"\]\{[^}\]]*?\.source\b[^}]*\}")
SOURCE_SPAN_RE = re.compile(r"\[[^\]]*\]\{[^}]*\.source\b[^}]*\}")
# 本文・見出し・div で使うクラス（{.e1} など）。テーマに定義が無いと、書いても見た目が変わらず素通りする
ATTR_BLOCK_RE = re.compile(r"\{([^{}]*)\}")
CLASS_TOKEN_RE = re.compile(r"(?<![\w-])\.([A-Za-z][\w-]*)")
CSS_PATH_RE = re.compile(r"[\w./~-]+\.s?css\b")
# Quarto・reveal.js・このリポジトリのフィルタが用意するクラス（テーマに書かなくても効く）
BUILTIN_CLASSES = {
    "columns", "column", "notes", "aside", "footer", "incremental", "nonincremental", "fragment", "smaller", "scrollable",
    "center", "nostretch", "absolute", "hidden", "unnumbered", "unlisted", "panel-tabset", "content-visible",
    "content-hidden", "lightbox", "mark", "underline", "smallcaps", "strike", "grow", "shrink", "semi-fade-out",
    "current-visible", "appendix", "stretch", "auto-animate", "nocite",
}
BUILTIN_PREFIXES = ("r-", "fade-", "highlight-", "callout", "quarto-", "cell-", "fig-", "tbl-")
DATE_RE = re.compile(r"\d{4}[-/年]\d{1,2}(?:[-/月]\d{1,2}日?)?|\d{4}年")


# ---- 文字幅（zen_len・strip_md は shared/textcheck.py） ---------------------------
def is_mostly_ascii(s: str) -> bool:
    chars = [c for c in s if not c.isspace()]
    return bool(chars) and sum(c.isascii() for c in chars) / len(chars) > 0.8


def is_hiragana(ch: str) -> bool:
    return "ぁ" <= ch <= "ゟ"


# ---- NG 辞書（読み方は shared/textcheck.py） ----------------------------------
def load_ng_words(path: Path | None = None, doc_type: str = "slides") -> dict[str, list[re.Pattern]]:
    """ng_words.md の ```ng:<class> フェンス内を1行1正規表現として読む。フェンスに文書の種類を書いた語は、
    doc_type がその種類のときだけ読む（決まりの台帳 shared/rules.md）。

    path を渡さなければ、スキルの辞書に、利用者ごとの辞書（USER_NG_FILE。既定は ~/.config/tool-docs/ng_words.md、
    環境変数 TOOL_DOCS_NG_WORDS で替えられる）を足して返す。利用者が「この語を使わない」と決めた語は、
    そのファイルの ```ng:banned に1行足す（block になる）。記憶に書くだけでは検査が変わらない。
    """
    if path is None:
        return textcheck.load_ng_words(None, user=USER_NG_FILE, doc_type=doc_type)
    return textcheck.load_ng_words(path, doc_type=doc_type)


# ---- パース ---------------------------------------------------------------
@dataclass
class Slide:
    index: int                 # 1始まり（タイトルスライド除く）
    line: int                  # 見出し行（1始まり）
    title: str
    level: int                 # 1=セクション, 2=通常, 0=--- 区切り（タイトルなし）
    appendix: bool
    body: list[tuple[int, str]] = field(default_factory=list)      # 表示本文 (行番号, 行)
    code: list[tuple[int, str]] = field(default_factory=list)      # 表示コード
    notes: list[tuple[int, str]] = field(default_factory=list)     # speaker notes
    comments: list[tuple[int, str]] = field(default_factory=list)  # HTMLコメント（evidence 等）
    images: list[tuple[int, str, str]] = field(default_factory=list)   # markdown 画像 (行番号, 代替テキスト, パス)
    figures: list[tuple[int, bool, bool]] = field(default_factory=list)  # 図を描くセル (行番号, fig-alt の有無, 画像を並べる図か)
    checks: list[tuple[int, str]] = field(default_factory=list)      # ::: {.check} の中の行（確認型の確認点）
    check_divs: int = 0                                                # ::: {.check} の個数
    undecided: bool = False                                            # ::: {.undecided}（まだ決めていない点の一覧）がある
    claims: list[str] = field(default_factory=list)                    # <!-- claims: C1,C2 --> の主張ID
    types: list[str] = field(default_factory=list)                     # <!-- type: pair --> のスライドの型
    divs: list[str] = field(default_factory=list)                      # fenced div の属性（{.columns .pair} など）
    body_col: dict[int, int] = field(default_factory=dict)            # 本文の行番号 → 何番目の .column か（列の外は記録しない）
    cells: list[tuple[str, str]] = field(default_factory=list)        # 実行するセル (情報 {python}/{mermaid}, 中身)
    raw_html: list[tuple[int, str]] = field(default_factory=list)     # <style>・<script> の行（本文に数えない）
    denominator: str | None = None                                    # 見出しの {denominator="…"}（この枚の数字の標本）
    heading_attrs: str = ""                                            # 見出しの {…}（{.nostretch} など）
    kicker: str | None = None                                          # 見出しの {kicker="設計"}（章ラベル。短い見出しの様式）
    fig_size_opts: list[tuple[int, str]] = field(default_factory=list)  # {python} のセルの #| fig-width / fig-height
    fig_alts: list[str] = field(default_factory=list)                  # 図を描くセルの #| fig-alt（単体で読む文に図の説明として入れる）
    body_div: dict[int, tuple[int, str]] = field(default_factory=dict)  # 本文の行番号 → いちばん内側の div（開いた行, 属性）
    takeaway: str | None = None                                        # <!-- takeaway: 持ち帰る一言 -->
    focus: str | None = None                                           # <!-- focus: 目が行く所1つ -->


@dataclass
class Deck:
    path: Path
    meta: dict[str, tuple[int, str]]
    slides: list[Slide]
    appendix_line: int | None
    all_lines: list[str]
    preamble_line: int | None = None   # 最初のスライド見出しより前にある本文・コードの行
    front: dict = field(default_factory=dict)   # YAML の front matter（1段目のキーだけ）


def parse_front_matter(lines: list[str]) -> tuple[int, dict[str, str]]:
    if not lines or lines[0].strip() != "---":
        return 0, {}
    fm: dict[str, str] = {}
    for i in range(1, len(lines)):
        if lines[i].strip() in ("---", "..."):
            return i + 1, fm
        m = re.match(r"^\s*([\w-]+)\s*:\s*(.*)$", lines[i])
        if m:
            v = m.group(2).strip()
            if not v.startswith(("\"", "'")):
                v = re.sub(r"\s+#.*$", "", v)   # 行末のコメント（`title-style: sentence   # …`）
            fm[m.group(1)] = v.strip().strip("\"'")
    return 0, {}


def parse_deck(path: Path, text: str | None = None) -> Deck:
    text = path.read_text(encoding="utf-8") if text is None else text
    lines = text.splitlines()
    start, fm = parse_front_matter(lines)
    default_echo = fm.get("echo", "false").lower() == "true"

    meta: dict[str, tuple[int, str]] = {}
    slides: list[Slide] = []
    cur: Slide | None = None
    appendix = False
    appendix_line = None
    in_code = None            # (fence, executable, echo)
    code_buf: list[tuple[int, str]] = []
    div_stack: list[tuple[int, str]] = []    # (colon数, 属性)
    div_lines: list[int] = []                # div_stack と同じ順の、div を開いた行
    col_index = 0                            # 開いた .column の通し番号
    col_depth: int | None = None             # いま .column の中なら、その div_stack の深さ
    in_comment = False
    preamble_line = None
    code_start = 0
    cell_info = ""
    raw_tag = None            # <style>/<script> の中（閉じタグまで本文に数えない）

    def in_notes() -> bool:
        return any(".notes" in a or a == "notes" for _, a in div_stack)

    def in_check() -> bool:
        return any(".check" in a for _, a in div_stack)

    for i in range(start, len(lines)):
        ln = i + 1
        raw = lines[i]

        # コードフェンス
        if in_code:
            fence, executable, echo = in_code
            if raw.strip().startswith(fence) and raw.strip().strip(fence[0]) == "":
                hidden = any(re.match(r"#\|\s*include\s*:\s*false", l.strip()) for _, l in code_buf)
                if cur is None and not hidden and preamble_line is None:
                    preamble_line = code_start   # include: false 以外のセルは空スライドを作る
                if cur and not in_notes():
                    opts = [l for _, l in code_buf if l.strip().startswith("#|")]
                    body = [(n, l) for n, l in code_buf if not l.strip().startswith("#|")]
                    for o in opts:
                        m = re.match(r"#\|\s*echo\s*:\s*(\w+)", o.strip())
                        if m:
                            echo = m.group(1).lower() == "true"
                    if not executable or echo:
                        cur.code.extend(body)
                    if executable and not hidden:
                        cur.cells.append((cell_info, "\n".join(l for _, l in body)))
                    if executable and re.match(r"\{python", cell_info):
                        cur.fig_size_opts.extend((n, l.strip()) for n, l in code_buf
                                                 if re.match(r"#\|\s*fig-(?:width|height)\s*:", l.strip()))
                    if executable and not hidden and any(PLOT_RE.search(l) for _, l in body):
                        cur.figures.append((code_start, any(re.match(r"#\|\s*fig-alt\s*:\s*\S", o.strip()) for o in opts),
                                            any(IMGFIG_RE.search(l) for _, l in body)))
                        cur.fig_alts.extend(m.group(1).strip().strip("\"'") for o in opts
                                            for m in [re.match(r"#\|\s*fig-alt\s*:\s*(.+?)\s*$", o.strip())] if m)
                in_code = None
                code_buf = []
            else:
                code_buf.append((ln, raw))
            continue
        m = FENCE_RE.match(raw)
        if m:
            code_start = ln
            info = m.group(3).strip()
            cell_info = info
            in_code = (m.group(2), info.startswith("{"), default_echo)
            continue

        # <style>・<script>（見た目の調整。本文の字数・行数に数えない）
        if raw_tag:
            if cur:
                cur.raw_html.append((ln, raw))
            if re.search(rf"</{raw_tag}\s*>", raw, re.I):
                raw_tag = None
            continue
        m = RAW_OPEN_RE.match(raw)
        if m:
            if cur:
                cur.raw_html.append((ln, raw))
            if not re.search(rf"</{m.group(1)}\s*>", raw, re.I):
                raw_tag = m.group(1).lower()
            continue

        # HTMLコメント（複数行も）
        if in_comment:
            if cur:
                cur.comments.append((ln, raw))
            if "-->" in raw:
                in_comment = False
            continue
        for mm in META_RE.finditer(raw):
            meta.setdefault(mm.group(1), (ln, mm.group(2)))
        if APPENDIX_RE.search(raw):
            appendix = True
            appendix_line = appendix_line or ln
            continue
        if "<!--" in raw:
            if cur:
                cur.comments.append((ln, raw))
            if "-->" not in raw:
                in_comment = True
            rest = COMMENT_RE.sub("", raw).strip()
            if not rest:
                continue
            raw = COMMENT_RE.sub("", raw)

        # fenced div
        m = DIV_OPEN_RE.match(raw)
        if m:
            attrs = m.group(2)
            div_stack.append((len(m.group(1)), attrs))
            div_lines.append(ln)
            if ".column" in attrs and ".columns" not in attrs:   # 列ごとに箇条書きを数えるため、列に番号を振る
                col_index += 1
                col_depth = len(div_stack)
            if cur:
                cur.divs.append(attrs)
            if cur and ".check" in attrs:
                cur.check_divs += 1
            if cur and ".undecided" in attrs:
                cur.undecided = True
            continue
        m = DIV_CLOSE_RE.match(raw)
        if m and div_stack:
            div_stack.pop()
            div_lines.pop()
            if col_depth is not None and len(div_stack) < col_depth:
                col_depth = None
            continue

        if in_notes():
            if cur:
                cur.notes.append((ln, raw))
            continue

        # スライド区切り
        m = HEADING_RE.match(raw)
        if m and len(m.group(1)) <= 2:
            attrs = re.search(r"\{([^}]*)\}\s*$", m.group(2))
            title = re.sub(r"\s*\{[^}]*\}\s*$", "", m.group(2)).strip()
            cur = Slide(len(slides) + 1, ln, title, len(m.group(1)), appendix)
            den = DENOMINATOR_RE.search(attrs.group(1)) if attrs else None
            cur.denominator = den.group(1).strip() if den else None
            cur.heading_attrs = attrs.group(1) if attrs else ""
            kick = KICKER_RE.search(attrs.group(1)) if attrs else None
            cur.kicker = kick.group(1).strip() if kick else None
            slides.append(cur)
            continue
        if HR_RE.match(raw):
            cur = Slide(len(slides) + 1, ln, "", 0, appendix)
            slides.append(cur)
            continue

        if cur and raw.strip():
            cur.body.append((ln, raw))
            if col_depth is not None:
                cur.body_col[ln] = col_index
            if div_stack:
                cur.body_div[ln] = (div_lines[-1], div_stack[-1][1])
            if in_check():
                cur.checks.append((ln, raw))
            cur.images.extend((ln, mm.group(1).strip(), mm.group(2)) for mm in IMAGE_RE.finditer(raw))
        elif cur is None and raw.strip() and preamble_line is None:
            preamble_line = ln

    for s in slides:
        for _, c in s.comments:
            for mm in CLAIMS_RE.finditer(c):
                s.claims.extend(x for x in re.split(r"[,、\s]+", mm.group(1)) if x)
            for mm in TYPE_RE.finditer(c):
                s.types.extend(x for x in re.split(r"[,、\s]+", mm.group(1)) if x)
            m = TAKEAWAY_RE.search(c)
            if m and s.takeaway is None:
                s.takeaway = m.group(1)
            m = FOCUS_RE.search(c)
            if m and s.focus is None:
                s.focus = m.group(1)
    return Deck(path, meta, slides, appendix_line, lines, preamble_line, fm)


CLAIMS_REQUIRED_RE = re.compile(r"^\s*claims\s*:\s*[\"']?required[\"']?\s*$", re.M)


def claims_required(deck: Deck) -> bool:
    """`claims: required` の宣言があるか。デッキの YAML か、デッキから上に辿った _metadata.yml・_quarto.yml
    （`metadata:` の下に書いてもよい）。vault のように decks/_quarto.yml に1回書けば全デッキに効く。"""
    if str(deck.front.get("claims", "")).strip().strip("\"'") == "required":
        return True
    for d in [deck.path.resolve().parent, *deck.path.resolve().parents]:
        for name in ("_metadata.yml", "_quarto.yml"):
            f = d / name
            if f.is_file() and CLAIMS_REQUIRED_RE.search(f.read_text(encoding="utf-8", errors="replace")):
                return True
        if (d / ".git").exists():
            break
    return False


def load_claims_for(deck_dir: Path):
    """デッキのフォルダの claims.csv（主張の表。design-doc スキルの claims.py が正本）。
    (主張の辞書, block, warning)。表が無ければ (None, [], [])。表に path・rev・quote の列があれば出典とも照合する。"""
    f = deck_dir / "claims.csv"
    if not f.exists():
        return None, [], []
    try:
        sys.path.insert(0, str(SKILL_DIR.parent / "design-doc" / "scripts"))
        import claims as claims_mod  # type: ignore
    except Exception:
        return None, [f"claims.csv があるが design-doc スキルの claims.py を読めない: {f}"], []
    rows = claims_mod.load(f)
    errors = [f"claims.csv: {e}" for e in claims_mod.validate(rows, f.parent)]
    warns = [f"claims.csv: {w}" for w in claims_mod.warnings(rows, f.parent)]
    return {r["id"]: r for r in rows}, errors, warns


# ---- 検査 -----------------------------------------------------------------
@dataclass
class Issue:
    severity: str   # block / warning
    line: int
    slide: Slide | None
    rule: str
    message: str

    def fmt(self, path: Path) -> str:
        where = f"{path}:{self.line}"
        if self.slide:
            t = self.slide.title or "(タイトルなし)"
            where += f" [{self.slide.index}枚目「{t}」]"
        return f"{self.severity.upper():7} {where} {self.rule}: {self.message}"


def check_title(s: Slide, title_limit: float = LIMITS["title_chars_block"], allow_taigen: bool = False,
                style: str = "sentence") -> list[Issue]:
    out: list[Issue] = []
    if s.level == 0 or not s.title:
        out.append(Issue("block", s.line, s, "title-missing",
                         "タイトルのないスライド。承認済みの見出しを付ける（`## 短い見出し {kicker=\"章\"}`、"
                         "完全文の様式なら `## 完全文`）"))
        return out
    plain = strip_md(s.title)
    if style == "short":
        # 章ラベル＋短い見出し（既定）。見出しは1行の句（体言止め可）、主張は本文の `[文]{.lead}` に書く
        if s.level == 2 and not s.appendix and not s.kicker:
            out.append(Issue("block", s.line, s, "kicker-missing",
                             "章ラベルが無い。`## 見出し {kicker=\"設計\"}` のように章（問い・設計・運用・評価・根拠・限界・結論 など、"
                             "デッキで揃えた語）を付ける。完全文のタイトルにするデッキは YAML に `title-style: sentence`"))
        if s.kicker and zen_len(s.kicker) > LIMITS["kicker_chars_block"]:
            out.append(Issue("block", s.line, s, "kicker-length",
                             f"章ラベル全角{zen_len(s.kicker):g}字 > {LIMITS['kicker_chars_block']}字。章の名前だけにする"))
        limit = LIMITS["short_title_chars_block"]
        n = zen_len(plain)
        if is_mostly_ascii(plain):
            if len(plain.split()) > 8:
                out.append(Issue("block", s.line, s, "title-length", f"見出し{len(plain.split())}語 > 8語。1行の句にする"))
        elif n > limit:
            out.append(Issue("block", s.line, s, "title-length",
                             f"見出し全角{n:g}字 > {limit}字。話題を言う1行の句にし、主張は本文の `[文]{{.lead}}` へ"))
        core = plain.rstrip(SENTENCE_END_STRIP)
        if s.level == 2 and LABEL_TITLE_RE.search(core):
            out.append(Issue("block", s.line, s, "title-label",
                             "中身の無い見出し（「〜について」「まとめ」等）。この枚で扱う話題を言う（例: 「観測と判定を分ける」「修正を始める4つの引き金」）"))
        return out
    if is_mostly_ascii(plain):
        words = len(plain.split())
        if words > LIMITS["title_words_block"]:
            out.append(Issue("block", s.line, s, "title-length",
                             f"タイトル{words}語 > {LIMITS['title_words_block']}語。結論だけ残して縮める"))
        return out
    n = zen_len(plain)
    if n > title_limit:
        out.append(Issue("block", s.line, s, "title-length",
                         f"タイトル全角{n:g}字 > {title_limit:g}字。so-whatと数字だけ残して縮める"))
    if s.level == 1:
        return out   # セクション扉はラベル可（本編枚数には数える）
    core = plain.rstrip(SENTENCE_END_STRIP)
    if LABEL_TITLE_RE.search(core):
        out.append(Issue("block", s.line, s, "title-label",
                         "ラベル型タイトル（「〜について」「まとめ」等）。この枚で言いたい結論を完全文で書く"))
    elif core and not is_hiragana(core[-1]) and not allow_taigen:
        out.append(Issue("block", s.line, s, "title-taigen",
                         "体言止め。述語で終える完全文にする（例: 「〜は3か月で20%増えた」「〜を半減できる」）"))
    return out


def approved_baseline(path: Path) -> Deck | None:
    """git の HEAD にある同じデッキの版を、承認済み（status: approved）なら返す（承認後の budget・タイトルの変更を見るため）。"""
    text = brief.head_text(path)
    if text is None:
        return None
    base = parse_deck(Path(path), text)
    return base if base.meta.get("status", (0, ""))[1] == "approved" else None


def _reapprovals(deck: Deck) -> set[str]:
    """本人が承認し直した記録 <!-- reapproved: 本人「…」 YYYY-MM-DD -->（本人の原文と日付があるものだけ）。"""
    return brief.reapprovals("\n".join(deck.all_lines))


def check_approved_changes(deck: Deck, baseline: Deck | None) -> list[Issue]:
    """承認済みの版（git の HEAD）と比べて、budget とタイトルの変更を通知する。承認し直した記録が新しく足されていれば見ない。"""
    status = deck.meta.get("status", (0, ""))[1]
    if baseline is None or status != "approved" or (_reapprovals(deck) - _reapprovals(baseline)):
        return []
    issues: list[Issue] = []
    old, new = baseline.meta.get("budget", (0, ""))[1], deck.meta.get("budget", (0, ""))[1]
    if old.isdigit() and new.isdigit() and old != new:
        issues.append(Issue("block", deck.meta["budget"][0], None, "budget-changed",
                            f"承認済みの budget を {old} から {new} に書き換えている。枚数は本人と合意した約束なので、"
                            f"超えるなら appendix へ送るか、本人に承認を取り直して `<!-- reapproved: 本人「…」 YYYY-MM-DD -->` を書く"))
    before = [t.title for t in baseline.slides if not t.appendix and t.level == 2]
    after = [t for t in deck.slides if not t.appendix and t.level == 2]
    changed = [t for t in after if t.title not in before]
    gone = [t for t in before if t not in {x.title for x in after}]
    if changed or gone:
        what = "、".join([f"「{t.title}」" for t in changed[:3]] + [f"消えた「{t}」" for t in gone[:2]])
        issues.append(Issue("warning", changed[0].line if changed else 1, changed[0] if changed else None,
                            "approved-title-changed",
                            f"承認済みの骨子から本編のタイトルが変わった（{what}）。タイトルは本人に変更を提案し、承認を得てから"
                            f"変える。承認を得たら `<!-- reapproved: 本人「…」 YYYY-MM-DD -->` を書く（references/phases.md のフェーズ3）"))
    return issues


def _style_files(deck: Deck) -> list[Path]:
    """デッキに効くスタイルのファイル: スキルのリポジトリの theme/custom.scss（render_check.sh がプロジェクトの外の
    デッキに当てる）、デッキを含む Quarto プロジェクトの _quarto.yml とデッキの YAML が名指す .scss/.css。"""
    deck_dir = deck.path.resolve().parent
    files = [SKILL_DIR.parent.parent.parent / "theme" / "custom.scss"]
    front_end, _ = parse_front_matter(deck.all_lines)
    refs = [(deck_dir, "\n".join(deck.all_lines[:front_end]))]
    for d in [deck_dir, *deck_dir.parents]:
        if (d / "_quarto.yml").exists():
            refs.append((d, (d / "_quarto.yml").read_text(encoding="utf-8")))
            break
    for base, text in refs:
        files += [base / Path(m).expanduser() for m in CSS_PATH_RE.findall(text)]
    return [f for f in dict.fromkeys(files) if f.is_file()]


def defined_classes(deck: Deck) -> set[str] | None:
    """テーマ・デッキの <style> に定義のあるクラス。スタイルのファイルが1つも見つからなければ None（検査しない）。"""
    files = _style_files(deck)
    if not files:
        return None
    text = "\n".join(f.read_text(encoding="utf-8", errors="replace") for f in files)
    text += "\n".join(t for s in deck.slides for _, t in s.raw_html)
    text = re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.S)   # コメントの中の「.e1」は定義でない
    return set(re.findall(r"\.([A-Za-z][\w-]*)", text))


def used_classes(s: Slide) -> list[tuple[int, str]]:
    """スライドで使うクラス（見出しの {…}、fenced div、本文の [文字]{.cls}）。"""
    found = [(s.line, c) for c in CLASS_TOKEN_RE.findall(s.heading_attrs)]
    found += [(s.line, c) for a in s.divs for c in CLASS_TOKEN_RE.findall(a if a.startswith("{") else "." + a)]
    for ln, t in s.body:
        for block in ATTR_BLOCK_RE.findall(INLINE_CODE_RE.sub("", t)):
            found += [(ln, c) for c in CLASS_TOKEN_RE.findall(block)]
    return found


def has_content(s: Slide) -> bool:
    """表紙・区切りの枚（見出しだけで本文の無い枚）でないか。"""
    return bool(s.body or s.cells or s.images or s.figures)


def sentence_count(lines: list[tuple[int, str]]) -> int:
    """見える文の数（1行に「。」が複数あればその数、無ければ1）。"""
    n = 0
    for _, t in lines:
        t = strip_md(t)
        if t:
            n += max(1, len([x for x in re.split(r"[。！？]", t) if x.strip()]))
    return n


def scope_line(deck: Deck) -> str:
    """検査が見た範囲の1行。block 0 は「出典と照合した」ことを意味しない（10-06 のデッキでは、本文の平叙文を出典と
    突き合わせたものが0文だったのに「NG語0件・数値未照合0件」とだけ報告した）。"""
    main = [s for s in deck.slides if not s.appendix and has_content(s)]
    with_claims = [s for s in main if s.claims]
    to_check = sum(sentence_count(s.body) for s in with_claims)
    unchecked = sum(sentence_count(s.body) for s in main if not s.claims)
    return (f"-- 見た範囲: 本編 {len(main)}枚（本文のある枚）／ claims のある枚 {len(with_claims)}枚（文 {to_check}文。"
            f"claim・quote と1文ずつ照合し、報告に「照合した文N／照合できなかった文K」を書く）／"
            f" claims の無い枚の文 {unchecked}文（出典の文と照合していない。lint は数字と決まった文字列しか見ない）")


TERM_RE = re.compile(r"「([^」]{2,20})」|([ァ-ヶー]{4,})|([一-龥々]{4,})")


def source_terms(deck: Deck, limit: int = 12) -> list[str]:
    """設計書（出典）の語をそのまま使った箇所。各枚の claims の quote（無ければ claim）にある語（「」の中、カタカナ4字以上、
    漢字4字以上）のうち、その枚のタイトル・本文にそのまま出るもの。機械では良し悪しを決めない（範囲外・線引き・版のような
    設計書の語は、聴衆に通じるかを人が見る）。claims.csv が無ければ空。"""
    claims, _, _ = load_claims_for(deck.path.parent)
    if not claims:
        return []
    out = []
    for s in deck.slides:
        if s.appendix or not s.claims:
            continue
        text = strip_md(s.title) + "\n" + "\n".join(strip_md(t) for _, t in s.body)
        found: dict[str, str] = {}
        for cid in s.claims:
            r = claims.get(cid)
            if not r:
                continue
            for m in TERM_RE.finditer(r.get("quote") or r.get("claim", "")):
                w = next(g for g in m.groups() if g)
                if w in text and w not in found:
                    found[w] = cid
        if found:
            out.append(f"  {s.index}枚目「{s.title[:20]}」: " + "、".join(f"{w}（{c}）" for w, c in list(found.items())[:6]))
    return out[:limit]


# ---- 図の中の文字と、1枚の要素の数（受信箱 #16 の2） ----------------------------
# 本文の字数の上限で止めると、文が図のラベル（流れ図の箱・カード・構成図の説明）へ移る。図の中の文字も数え、
# 1枚の要素（箇条・表のデータの行・カード・図の箱・数字）を足して「聞き手が同時に持てるのは4前後」を測る。
@dataclass
class Figure:
    kind: str                    # flow / mermaid / archfig / schedule / timeline / parts / chart
    labels: list[str]            # 図の中の文字（ラベル1つ＝1要素）
    boxes: int                   # 要素の数（箱・カード・行・棒。分からなければ1）
    diagram: bool = True         # 箱と矢印の図か（カード・棒は本文の代わりなので、図の文字の上限は当てない）
    work: list[tuple[str, bool]] = field(default_factory=list)   # 作業の項目（名前, 理由があるか）


D2_SKIP_RE = re.compile(r"^(?:direction|classes|vars|layout-engine|grid-rows|grid-columns|grid-gap|horizontal-gap|vertical-gap|\*|\(|\})")
# 格子の空きを埋める見えない箱（文言が空で、塗りと枠が透明か透明度0。x: "" {style: {fill: transparent; stroke: transparent}}）
D2_HIDDEN_RE = re.compile(r'^[\w.]+\s*:\s*""\s*\{.*(?:\btransparent\b|\bopacity\s*:\s*0(?:\.0+)?\s*[;}])')
D2_ATTR_RE = re.compile(r"^[\w.]+\.(?:height|width|class|style|shape|near|icon|label|tooltip|link)\b")
D2_ARROW_RE = re.compile(r"<->|->|<-|--")


def _clean_label(s: str) -> str:
    s = s.strip().strip('"').strip("'")
    s = re.sub(r"\\\\n|\\n|<br\s*/?>|／", "", s)
    return s.strip()


def d2_figure(src: str) -> Figure:
    """parts.flow の D2: 箱の名前（`A: 文言`）と線の文字（`A -> B: はい`）。"""
    labels: list[str] = []
    nodes: dict[str, bool] = {}          # 名前 → 文言があるか
    for raw in src.splitlines():
        s = raw.strip()
        if not s or s.startswith("#") or D2_SKIP_RE.match(s) or D2_ATTR_RE.match(s) or D2_HIDDEN_RE.search(s):
            continue
        s = re.sub(r"\s*\{[^{}]*\}\s*$", "", s)               # 末尾の {class: go}
        m = re.match(r'^(?P<lhs>(?:[^:"]|"[^"]*")+?)\s*:\s*(?P<label>.*)$', s)
        lhs, label = (m.group("lhs"), _clean_label(m.group("label"))) if m else (s, "")
        ends = [x.strip() for x in D2_ARROW_RE.split(lhs) if x.strip()]
        if len(ends) > 1:                                      # 線
            for e in ends:
                nodes.setdefault(e, False)
            if label:
                labels.append(label)
        elif ends:
            nodes[ends[0]] = nodes.get(ends[0], False) or bool(label)
            if label:
                labels.append(label)
    labels += [n for n, has in nodes.items() if not has]        # 文言の無い箱は名前がそのまま出る
    return Figure("flow", labels, max(1, len(nodes)))


MERMAID_NODE_RE = re.compile(r'([A-Za-z_][\w-]*)\s*(?:\[\[|\[\(|\(\[|\(\(|\{\{|\[|\(|\{|>)\s*"?([^\]\)\}"]*)"?\s*'
                             r'(?:\]\]|\)\]|\]\)|\)\)|\}\}|\]|\)|\})')
MERMAID_EDGE_RE = re.compile(r'\|\s*"?([^|"]*?)"?\s*\|')


def mermaid_figure(src: str) -> Figure:
    """{mermaid} の流れ図: 箱の文言と線の文字。流れ図でない図（gantt など）は1要素とだけ数える。"""
    body = [l for l in src.splitlines() if l.strip() and not l.strip().startswith("%%")]
    if not body or not re.match(r"\s*(?:flowchart|graph)\b", body[0]):
        return Figure("mermaid", [], 1)
    labels, nodes = [], set()
    for l in body[1:]:
        s = l.strip()
        if s.startswith(("classDef", "class ", "style ", "linkStyle", "click ", "end", "direction")):
            continue
        if s.startswith("subgraph"):
            title = re.sub(r"^subgraph\s+[\w-]*\s*", "", s)
            if title:
                labels.append(_clean_label(title.strip("[]")))
            continue
        for m in MERMAID_NODE_RE.finditer(s):
            nodes.add(m.group(1))
            if m.group(2).strip():
                labels.append(_clean_label(m.group(2)))
        labels += [_clean_label(m.group(1)) for m in MERMAID_EDGE_RE.finditer(s) if m.group(1).strip()]
    return Figure("mermaid", labels, max(1, len(nodes)))


def archfig_figure(src: str) -> Figure:
    """archfig.draw: 箱の名前と説明、枠の見出し、矢印の文字、凡例。要素は箱の数。"""
    labels, boxes = [], 0
    for raw in src.splitlines():
        s = re.sub(r"\s+#.*$", "", raw).strip()
        if not s or s.startswith("#"):
            continue
        head = s.split(maxsplit=1)[0]
        if head == "箱":
            t = s.split(maxsplit=4)
            if len(t) == 5:
                boxes += 1
                text = re.sub(r"\[[^\]]*\]", "", t[4])
                labels += [_clean_label(x) for x in re.split(r"[｜|]", text) if _clean_label(x)]
                labels += [x for x in re.findall(r"\[([^\]]*)\]", t[4]) if x not in ("灰", "点線")]
        elif head == "枠":
            t = s.split(maxsplit=3)
            if len(t) == 4:
                text = re.sub(r"\[[^\]]*\]", "", t[3]).strip()
                labels += [text] if text else []
                labels += [x for x in re.findall(r"\[([^\]]*)\]", t[3]) if x not in ("青", "灰", "点線")]
        elif head == "矢印":
            t = s.split(maxsplit=4)
            if len(t) == 5:
                text = re.sub(r"\[[^\]]*\]", "", t[4]).strip()
                labels += [text] if text else []
        elif head == "凡例":
            labels += [s.split(maxsplit=1)[1]] if len(s.split(maxsplit=1)) > 1 else []
    return Figure("archfig", [l for l in labels if l], max(1, boxes))


def schedule_figure(src: str) -> Figure:
    """schedule.draw: 作業の名前（`名前｜理由`）、区切りの見出し、線の文字。要素は作業の行。"""
    labels, work = [], []
    for raw in src.splitlines():
        s = re.sub(r"\s+#.*$", "", raw).strip()
        if not s or s.startswith("#"):
            continue
        head = s.split(maxsplit=1)[0]
        if head in ("年", "期間", "列名"):
            continue
        if head == "線":
            t = s.split(maxsplit=2)
            labels += [t[2]] if len(t) == 3 else []
        elif s.startswith("[") and s.endswith("]"):
            labels.append(s[1:-1].strip())
        else:
            t = s.split(maxsplit=2)
            if len(t) == 3:
                name, _, why = t[2].partition("｜")
                labels += [x for x in (name.strip(), why.strip()) if x]
                work.append((name.strip(), bool(why.strip())))
    return Figure("schedule", labels, max(1, len(work)), work=work)


def _call_name(node: ast.AST) -> str:
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


def _strings(node: ast.AST | None) -> list[str]:
    """式の中の文字列（f 文字列の埋め込みは2字として数える）。"""
    if node is None:
        return []
    inner = {id(v) for n in ast.walk(node) if isinstance(n, ast.JoinedStr) for v in ast.walk(n) if v is not n}
    out = []
    for n in ast.walk(node):
        if id(n) in inner:
            continue                           # f 文字列の中の部分は、f 文字列ごと数える
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            out.append(n.value)
        elif isinstance(n, ast.JoinedStr):
            out.append("".join(v.value if isinstance(v, ast.Constant) else "00" for v in n.values))
    return [_clean_label(s) for s in out if _clean_label(s)]


def _first_arg(call: ast.Call, name: str = "") -> ast.AST | None:
    if call.args:
        return call.args[0]
    return next((k.value for k in call.keywords if k.arg == name), None)


def _items(node: ast.AST | None) -> list[ast.AST] | None:
    return list(node.elts) if isinstance(node, (ast.List, ast.Tuple)) else None


def python_figures(code: str) -> list[Figure]:
    """{python} のセルの図: parts.*・archfig.draw・schedule.draw・figs.*・ax.text／annotate の文字。"""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []
    figs_: list[Figure] = []
    chart_text: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = _call_name(node.func)
        short = name.split(".")[-1]
        arg0 = _first_arg(node)
        if name == "parts.flow" and isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
            figs_.append(d2_figure(arg0.value))
        elif name == "archfig.draw" and isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
            figs_.append(archfig_figure(arg0.value))
        elif name == "schedule.draw" and isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
            figs_.append(schedule_figure(arg0.value))
        elif name in ("parts.cards", "parts.steps"):
            items = _items(arg0)
            work = []
            for it in items or []:
                parts_ = _items(it) or []
                first = _strings(parts_[0]) if parts_ else []
                work.append(((first or ["?"])[0], len(parts_) >= 3 and bool(_strings(parts_[2]))))
            arrows = any(k.arg == "arrows" and isinstance(k.value, ast.Constant) and k.value.value for k in node.keywords)
            fig = Figure("parts", _strings(arg0), len(items) if items is not None else 1, diagram=False,
                         work=work if (name == "parts.steps" or arrows) else [])
            figs_.append(fig)
        elif name in ("figs.timeline",):
            items = _items(arg0)
            work = []
            for it in items or []:
                first = _strings((_items(it) or [None])[0])
                if first:
                    nm, _, why = first[0].partition("｜")
                    work.append((nm, bool(why.strip())))
            figs_.append(Figure("timeline", _strings(arg0), len(items) if items is not None else 1, work=work))
        elif name in ("parts.bars", "parts.echart_bars", "figs.bars", "parts.stack", "figs.direction"):
            items = _items(arg0)
            figs_.append(Figure("parts", _strings(arg0), len(items) if items is not None else 1, diagram=False))
        elif name in ("parts.stat", "parts.pictos", "parts.callout"):
            figs_.append(Figure("parts", _strings(node), 1, diagram=False))
        elif short == "text" and len(node.args) >= 3 and name != "parts.text":
            chart_text += _strings(node.args[2])
        elif short == "annotate" and node.args:
            chart_text += _strings(node.args[0])
    if not figs_ and PLOT_RE.search(code):
        figs_.append(Figure("chart", chart_text, 1))
    elif chart_text:
        figs_.append(Figure("chart", chart_text, 0))
    return figs_


def slide_figures(s: Slide) -> list[Figure]:
    out = []
    for info, code in s.cells:
        if MERMAID_RE.match(info):
            out.append(mermaid_figure(code))
        elif re.match(r"\{python", info):
            out += python_figures(code)
    return out


TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{3,}")
NO_ELEMENT_RE = re.compile(r"\{[^}]*\.(?:lead|source|arrow|small|muted)\b[^}]*\}\s*$")


def slide_elements(s: Slide, figures: list[Figure]) -> tuple[int, str]:
    """1枚の要素の数と内訳。箇条1つ・表のデータの行1つ・段落1つ・カード1枚・図の箱1つ・画像1つを1と数える。
    主張の1文（`.lead`）・出典・注記（`.small`・`.muted`）・確認点・列の見出し（`###`）は数えない。
    左右で対比する枚（`.pair`）は列ごとに数えて大きいほう（左の行と右の行は組で読む）。"""
    per_col: dict[int | None, int] = {}
    kinds = {"箇条": 0, "表の行": 0, "段落": 0}
    check_lines = {ln for ln, _ in s.checks}
    grouped: set[int] = set()            # 条件と扱いの組（.outcome）・担当の列（.roles の列）は、段落がいくつあっても1つ
    table_run = 0
    for ln, raw in s.body:
        t = raw.strip()
        if t.startswith("|") and ln not in check_lines:
            table_run += 1
            if table_run > 1 and not TABLE_SEP_RE.match(t):     # 表の見出しの行と区切りの行は数えない
                kinds["表の行"] += 1
                per_col[s.body_col.get(ln)] = per_col.get(s.body_col.get(ln), 0) + 1
            continue
        table_run = 0
        if ln in check_lines or not strip_md(t) or t.startswith("#") or IMAGE_RE.search(t):
            continue
        div_ln, div_attrs = s.body_div.get(ln, (0, ""))
        group = div_ln if (".outcome" in div_attrs or (div_ln and ".column" in div_attrs
                                                       and any(".roles" in a for a in s.divs))) else 0
        if group and group in grouped:
            continue
        if group:
            grouped.add(group)
        if NO_ELEMENT_RE.search(t) or re.match(r"^\[[^\]]*\]\{[^}]*\.(?:lead|source|arrow)\b", t):
            continue
        kind = "箇条" if BULLET_RE.match(raw) else "段落"
        kinds[kind] += 1
        key = s.body_col.get(ln)
        per_col[key] = per_col.get(key, 0) + 1
    cols = [v for k, v in per_col.items() if k is not None]
    if any(".pair" in a for a in s.divs) and cols:
        text_n = max(cols) + per_col.get(None, 0)
    else:
        text_n = sum(per_col.values())
    fig_n = sum(f.boxes for f in figures) + len(s.images)
    if not figures and s.figures:
        fig_n += len(s.figures)
    detail = "・".join(f"{k}{v}" for k, v in kinds.items() if v)
    if fig_n:
        detail += ("・" if detail else "") + f"図の要素{fig_n}"
    return text_n + fig_n, detail


def check_deck(deck: Deck, ng: dict[str, list[re.Pattern]], baseline: Deck | None = None) -> list[Issue]:
    issues: list[Issue] = []
    uses_imgfig = any("imgfig" in line for line in deck.all_lines)    # 写真の図を使うデッキ（枚数を手で書かせない）
    asserted = {int(n) for line in deck.all_lines if re.match(r"\s*assert\b", line)
                for n in re.findall(r"(?<![\w.])\d+(?![\w.])", line)}   # 描画のコードで検算した数（手で書いてもよい）

    # 生成前ゲートの記録
    # 前段の項目（shared/brief.py。解説動画の台本と同じ決まり）
    for sev, ln, rule, msg in brief.check(deck.meta, REQUIRED_META, ng,
                                          "`<!-- {key}: ... -->` がない。聴衆・行動・持ち時間・budget・status を合意してから書く"):
        if rule != "gate-status":
            issues.append(Issue(sev, ln, None, rule, msg))
    budget = None
    if "budget" in deck.meta:
        ln, v = deck.meta["budget"]
        if v.isdigit():
            budget = int(v)
        else:
            issues.append(Issue("block", ln, None, "gate-budget", f"budget が整数でない: {v!r}"))
    status = deck.meta.get("status", (0, ""))[1]
    if "status" in deck.meta and status not in STATUSES:
        issues.append(Issue("block", deck.meta["status"][0], None, "gate-status",
                            f"status は {'/'.join(STATUSES)} のどれか: {status!r}"))

    kind = deck.meta.get("kind", (0, ""))[1]
    if kind not in KINDS:
        issues.append(Issue("block", deck.meta["kind"][0], None, "gate-kind", f"kind は confirm（確認型）だけ: {kind!r}"))
    confirm = kind == "confirm"
    if "pace" in deck.meta and deck.meta["pace"][1] not in PACES:
        issues.append(Issue("block", deck.meta["pace"][0], None, "gate-pace",
                            f"pace は quick（急ぎ。止めるのは {'・'.join(QUICK_BLOCKS)} だけ）か careful（既定）: {deck.meta['pace'][1]!r}"))
    if "audience-scope" in deck.meta and deck.meta["audience-scope"][1] not in brief.AUDIENCE_SCOPES:
        issues.append(Issue("block", deck.meta["audience-scope"][0], None, "gate-scope",
                            "audience-scope は outside（聞き手が書き手のチームの外）だけ。内なら書かない: "
                            f"{deck.meta['audience-scope'][1]!r}"))
    issues += check_outside_sources(deck)
    title_limit = LIMITS["confirm_title_chars_block"] if confirm else LIMITS["title_chars_block"]
    title_style, style_note = resolve_title_style(deck, confirm)
    if style_note == "undeclared" and not confirm:
        issues.append(Issue("warning", 1, None, "title-style-undeclared",
                            "title-style の宣言が無く、章ラベルも無いので完全文（sentence）として見た。YAML に "
                            "`title-style: sentence` を足すか、`## 見出し {kicker=\"章\"}` の短い見出し（short）に直す"))
    elif style_note == "invalid":
        issues.append(Issue("block", 1, None, "title-style",
                            f"title-style は {' / '.join(TITLE_STYLES)} だけ: {str(deck.front.get('title-style', '')).strip()!r}"))
    if confirm:
        title_style = "sentence"   # 確認型は「〜を〜に変えます」の完全文（design-doc スキル）
    density = str(deck.front.get("density", "")).strip().strip("\"'")
    if density and density not in DENSITY_LIMITS:
        issues.append(Issue("block", 1, None, "density", f"density は {' / '.join(DENSITY_LIMITS)} だけ: {density!r}"))
    lim = {**LIMITS, **DENSITY_LIMITS.get(density, {})}
    motion = motion_of(deck)
    if motion not in MOTIONS:
        issues.append(Issue("block", 1, None, "motion", f"motion は true（動きあり、既定）/ false（動きなし）だけ: {motion!r}"))
    elif motion == "false":
        stepped = [t for t in deck.slides
                   if any(STEP_RE.search(x) for x in [t.heading_attrs, *t.divs, *(b for _, b in t.body), *(c for _, c in t.cells)])]
        whole = str(deck.front.get("incremental", "")).strip().lower() == "true"   # YAML の incremental: true は全枚
        for t in ([None] if whole else []) + stepped:
            issues.append(Issue("warning", t.line if t else 1, t, "motion-steps",
                                "motion: false のデッキでは段階送り（fragment・data-ig-step・並び替え・incremental）をせず、最初から全部"
                                "（並び替えは後の順）で出る。クリックで出す前提の本文・ノートを、全部が見えている枚として読み直す"))
    has_undecided = any(s.undecided for s in deck.slides)
    # まだ決めていない点を載せないと決めたデッキ（<!-- undecided: none -->）。確認型の「まだ決めていない点」の一覧は任意で、
    # 読み手には「相手に決めてほしい点」に見えることがある（受信箱 #16 の3・7）
    undecided_none = deck.meta.get("undecided", (0, ""))[1].strip() == "none"
    if "undecided" in deck.meta and not undecided_none:
        issues.append(Issue("block", deck.meta["undecided"][0], None, "gate-undecided",
                            f"undecided は none（まだ決めていない点を載せない）だけ: {deck.meta['undecided'][1]!r}"))
    if undecided_none and has_undecided:
        first = next(s for s in deck.slides if s.undecided)
        issues.append(Issue("warning", first.line, first, "undecided-conflict",
                            "`<!-- undecided: none -->` なのに `::: {.undecided}` の一覧がある。載せるなら none を外す"))
    asks_ok = bool(ASKS_OK_RE.search(deck.meta.get("asks", (0, ""))[1]))
    allowed_terms = {t.split("＝")[0].split("=")[0].strip().replace(" ", "")
                     for t in re.split(r"[、,]", deck.meta.get("terms", (0, ""))[1]) if t.strip()}
    if "audience" in deck.meta and status == "approved":
        missing = [k for k in AUDIENCE_FIELDS if not deck.meta.get(k, (0, ""))[1]]
        if missing:
            issues.append(Issue("warning", deck.meta["audience"][0], None, "audience-detail",
                                f"聞き手の欄が無い（{'、'.join(missing)}）。`<!-- audience-knows: 見た資料・ふだん使う語 -->`、"
                                "`<!-- audience-cares: 関心 -->`、`<!-- audience-does: この資料で何をするか（知っておく・確認する・作業する） -->` "
                                "を頭に書き、slide-reader にも渡す"))
    if status == "approved" and "purpose" not in deck.meta:
        issues.append(Issue("warning", deck.meta.get("audience", (1, ""))[0], None, "purpose-missing",
                            "目的が無い。`<!-- purpose: 読み手が減らしたい手間・得たいもの -->` を頭に書く（作り手が測りやすい指標から"
                            "組まない）。骨子の連読で、各枚がこの目的にどう効くかを言えない枚は削る"))
    work_deck = "作業" in deck.meta.get("audience-does", (0, ""))[1]
    claims, claim_errors, claim_warns = load_claims_for(deck.path.parent)
    # claims.csv があるデッキは `claims: required` と同じに扱う。表があるのに宣言が無いと claims の無い枚が通り、
    # 表の note に書かれた誤りを読まずに済ませられた（2026-10-08）
    required = claims_required(deck) or claims is not None
    if required and claims is None and not claim_errors:
        issues.append(Issue("block", 1, None, "claims-file",
                            "`claims: required` なのに、デッキのフォルダに claims.csv が無い。本文の各枚の主張を、出典の文（quote）と"
                            "版（rev）つきで表にする（design-doc/references/claims.md）"))
    for w in claim_warns:
        issues.append(Issue("warning", 1, None, "claims-source", w))
    known_classes = defined_classes(deck)
    for e in claim_errors:
        issues.append(Issue("block", 1, None, "claims-file", e))

    if deck.preamble_line:
        issues.append(Issue("block", deck.preamble_line, None, "preamble",
                            "最初の `##` より前の本文・コードセルは空のスライドになる。1枚目の中へ移す（計算だけのセルは `#| include: false` なら可）"))

    main = [s for s in deck.slides if not s.appendix]
    if budget is not None and len(main) > budget:
        issues.append(Issue("block", main[budget].line, main[budget], "budget",
                            f"本編{len(main)}枚 > budget {budget}枚。統合・削除するか `<!-- appendix -->` 以降へ移す"))
    issues.extend(check_approved_changes(deck, baseline))

    # 行動が「選ぶ」デッキ: 最後の枚（行動を頼む枚）に、選択肢を比べる図か表を置く（根拠を付録へ送らない）
    action = deck.meta.get("action", (0, ""))[1]
    if main and status == "approved" and not confirm and ACTION_CHOICE_RE.search(action):
        last = main[-1]
        shown = (last.figures or last.images or any(re.match(r"\s*\|", t) for _, t in last.body)
                 or any(IMGFIG_RE.search(c) or MERMAID_RE.match(i) or "Markdown(" in c for i, c in last.cells))
        if not shown and (last.body or last.cells):
            moved = any(t.figures or t.images for t in deck.slides if t.appendix)
            issues.append(Issue("warning", last.line, last, "action-evidence",
                                "行動が「選ぶ・判断する」のデッキなのに、最後の枚（行動を頼む枚）に図も表も無い。選択肢を比べる図か表を"
                                "この枚に置く" + ("（付録の図を本編へ戻す。本編の字数・箇条書きの上限に当たるなら、文を減らす）" if moved else "")))

    # 枚ごとの標本（分母）。1枚でも {denominator="…"} を書いたデッキでは、数字のある本編の枚すべてに書く
    if any(t.denominator for t in deck.slides):
        for t in main:
            if t.level != 2 or t.denominator:
                continue
            texts = [t.title] + [x for _, x in t.body]
            if any(INLINE_CODE_RE.search(x) or re.search(r"\d", DATE_RE.sub("", SOURCE_SPAN_RE.sub("", x))) for x in texts):
                issues.append(Issue("warning", t.line, t, "denominator-missing",
                                    "数字のある枚に標本の宣言が無い。見出しの末尾に `{denominator=\"人手で分類し直した写真\"}` のように、"
                                    "この枚の数字が何の集まりから数えたものかを書く（デッキに標本が2つ以上あるとき、取り違えを防ぐ）"))

    # 文字だけの枚が本編の半数を超えたら通知する（型 text・table が続くと、公式 Slides 型の見本より分かりにくい。
    # 3点の並列・段階・流れ・数は cards／flow／chart／number で図にする。references/slide_types.md「型の選び方」）
    typed = [t for t in main if t.level == 2 and status != "ghost" and has_content(t) and t.types]
    plain_slides = [t for t in typed if t.types[0] in ("text", "table") and not (t.figures or t.images)]
    if len(typed) >= 4 and len(plain_slides) * 2 > len(typed):
        issues.append(Issue("warning", plain_slides[0].line, plain_slides[0], "text-heavy",
                            f"本編{len(typed)}枚のうち{len(plain_slides)}枚が文字だけ（種類 text・table、図なし）。3点の並列は cards、"
                            "段階・分岐は flow、数は number・chart にできないかを枚ごとに見直す（references/slide_types.md）"))

    # 枚ごとの「持ち帰る一言」と「目が行く所1つ」（骨子の段で書く）。欠けた枚はデッキで1件にまとめる
    if status in STATUSES:
        lacking = [t for t in main if t.level == 2 and (status == "ghost" or has_content(t))
                   and any(v is None or "[要確認]" in v for v in (t.takeaway, t.focus))]
        if lacking:
            nums = "・".join(str(t.index) for t in lacking[:12]) + ("…" if len(lacking) > 12 else "")
            issues.append(Issue("warning", lacking[0].line, lacking[0], "takeaway-missing",
                                f"持ち帰る一言か目が行く所が無い枚（{nums}枚目）。骨子の各枚に `<!-- takeaway: 待ち時間が半分になる -->`"
                                f"（全角{LIMITS['takeaway_chars_warn']}字まで）と `<!-- focus: 右の棒 -->` を書く。検収で、PNG だけを見た読み手の一言と比べる"))
        for t in main:
            if t.takeaway and zen_len(t.takeaway) > LIMITS["takeaway_chars_warn"]:
                issues.append(Issue("warning", t.line, t, "takeaway-length",
                                    f"持ち帰る一言が全角{zen_len(t.takeaway):g}字 > {LIMITS['takeaway_chars_warn']}字。一言で言えないなら、主張が2つ入っていないかを見る"))

    hedge_total = 0
    for s in deck.slides:
        issues.extend(check_title(s, title_limit, allow_taigen=density == "document", style=title_style))

        # placeholder はどこにあっても block（タイトル・本文・ノート・コード）。
        # まだ決めていない値 `[…]{.tbd}` は、1枚目に「まだ決めていない点」の一覧があるときだけ許す（未決を隠さず示す型）
        texts = [(s.line, s.title)] + s.body + s.notes + s.code
        tbd_lines = [ln for ln, t in texts if TBD_RE.search(t)]
        for ln, t in texts:
            if TBD_RE.search(t):
                if undecided_none:
                    issues.append(Issue("block", ln, s, "tbd-undecided-none",
                                        "まだ決めていない点を載せないと決めたデッキ（`<!-- undecided: none -->`）に `[…]{.tbd}` がある。"
                                        "値が決まってから書くか、この枚から外す（載せるなら none を外し、1枚目に一覧を置く）"))
                    continue
                if not has_undecided:
                    issues.append(Issue("block", ln, s, "tbd-without-list",
                                        "まだ決めていない値 `[…]{.tbd}` を置くなら、1枚目に `::: {.undecided}` で"
                                        "「まだ決めていない点」の一覧も置く（design-doc/references/confirm_deck.md）"))
                    continue
                t = TBD_RE.sub("", t)
            for p in ng.get("placeholder", []):
                if p.search(t):
                    issues.append(Issue("block", ln, s, "placeholder",
                                        f"未確定の記述 `{p.search(t).group(0)}`。値を確認して埋めるか、不足情報を本人に尋ねる"))
                    break

        # ゴーストデッキ段階では本文を書かない
        if status == "ghost" and (s.body or s.code or s.notes):
            issues.append(Issue("block", (s.body or s.code or s.notes)[0][0], s, "ghost-body",
                                "status: ghost のうちは本文・コード・ノートを書かない（タイトルと `<!-- evidence: -->` のみ）"))

        visible = [(ln, strip_md(t)) for ln, t in s.body]
        visible = [(ln, t) for ln, t in visible if t]
        if not s.appendix:
            issues.extend(check_alias_mix(s))
            issues.extend(check_takeaway_buried(s))

        # 確認型: 1枚＝決めたこと1つ＋確認点1つ（ゴースト段階は <!-- check: --> のコメントでよい）
        if confirm and not s.appendix and status != "ghost":
            if s.check_divs == 0:
                issues.append(Issue("block", s.line, s, "check-missing",
                                    "確認型は各枚に確認点を1つ置く: `::: {.check}` 聴衆に確認してほしい点を1行 `:::`"))
            elif s.check_divs > 1:
                issues.append(Issue("block", s.checks[0][0] if s.checks else s.line, s, "check-multiple",
                                    f"確認点が{s.check_divs}個。1枚に1つにする（決めたことが2つなら枚を分ける）"))
            else:
                n = sum(zen_len(strip_md(t)) for _, t in s.checks)
                if n > LIMITS["check_chars_block"]:
                    issues.append(Issue("block", s.checks[0][0], s, "check-length",
                                        f"確認点 全角{n:g}字 > {LIMITS['check_chars_block']}字。確認してほしい点だけを1行で"))

        # スライドの型（references/slide_types.md）。骨子で選んだ型の書き方で本文を書く
        unknown_types = [t for t in s.types if t not in SLIDE_TYPES]
        if unknown_types:
            issues.append(Issue("block", s.line, s, "type-unknown",
                                f"知らない種類 {', '.join(unknown_types)}。{'/'.join(SLIDE_TYPES)} から選ぶ（references/slide_types.md）"))
        elif len(s.types) > 1:
            issues.append(Issue("block", s.line, s, "type-multiple",
                                f"種類が{len(s.types)}つ（{', '.join(s.types)}）。1枚に1つ。主のほうを書くか、主張が2つなら枚を分ける"))
        elif not s.types and not s.appendix and s.level == 2:
            issues.append(Issue("warning", s.line, s, "type-missing",
                                "`<!-- type: cards -->` などで、この枚の種類を選ぶ（cards・flow・chart・number・pair・outcome・roles・"
                                "timeline・direction・architecture・table・images・text。references/slide_types.md）"))
        elif s.types and status != "ghost" and (s.body or s.cells) and not SLIDE_TYPES[s.types[0]](s):
            issues.append(Issue("warning", s.line, s, "type-markup",
                                f"種類 {s.types[0]} なのに `{TYPE_MARKUP[s.types[0]]}` が無い。その種類の書き方で書くか、種類を選び直す"))
        if known_classes is not None:
            unknown_cls = [(ln, c) for ln, c in used_classes(s) if c not in known_classes
                           and c not in BUILTIN_CLASSES and not c.startswith(BUILTIN_PREFIXES)]
            if unknown_cls:
                names = ", ".join(dict.fromkeys(f".{c}" for _, c in unknown_cls))
                issues.append(Issue("warning", unknown_cls[0][0], s, "class-undefined",
                                    f"クラス {names} はテーマ（theme/custom.scss）にもデッキの <style> にも定義が無く、書いても"
                                    "見た目が変わらない。テーマにある部品（slide_types.md）を使うか、theme/custom.scss に足す"))
        for ln, opt in s.fig_size_opts:
            issues.append(Issue("warning", ln, s, "cell-fig-size",
                                f"`{opt}` は Jupyter（{{python}} のセル）では効かず、文書の既定（_quarto.yml の fig-width・"
                                "fig-height）で描かれる。図の大きさは `plt.subplots(figsize=(幅, 高さ))` か imgfig の "
                                "max_height_in・thumb_in で決める"))
        styled = [ln for ln, t in s.body if INLINE_STYLE_RE.search(t)]
        if styled:
            issues.append(Issue("warning", styled[0], s, "inline-style",
                                "本文に style= を直接書かない。theme/custom.scss の部品を使うか、足りなければ部品を足す"))

        # 主張の表（claims.csv）との対応。未決の主張を載せる枚は、未決と分かる形にする
        if claims is not None:
            unknown = [c for c in s.claims if c not in claims]
            if unknown:
                issues.append(Issue("block", s.line, s, "claims-unknown", f"claims.csv にない主張ID: {', '.join(unknown)}"))
            pending = [c for c in s.claims if c in claims and claims[c]["status"] == "未決"]
            shown = bool(tbd_lines) or s.undecided or any(
                UNDECIDED_WORDS_RE.search(strip_md(t)) for _, t in [(s.line, s.title)] + s.body)
            if pending and not shown:
                issues.append(Issue("block", s.line, s, "claims-undecided-hidden",
                                    f"未決の主張（{', '.join(pending)}）を載せる枚は、未決と分かる形にする"
                                    "（`[…]{.tbd}`、`::: {.undecided}`、または「確認中」「未決」の語）"))
            if confirm and not required and not s.appendix and not s.claims and status != "ghost":
                issues.append(Issue("warning", s.line, s, "claims-missing",
                                    "`<!-- claims: C1,C2 -->` で、この枚の主張の出所（claims.csv の id）を記録する"))
        if required and not s.appendix and not s.claims and status != "ghost" and has_content(s):
            issues.append(Issue("block", s.line, s, "claims-missing",
                                "`claims: required` のデッキ（claims.csv があるデッキを含む）では、本編の各枚に `<!-- claims: C1,C2 -->` を書く。数字が無く決まった文字列も"
                                "含まない文（限定句を落とした言い換え・原文に無い否定）は lint では捕まらないので、出典の文と表で照合する"))
        # 「」内は語の引用（例示）なので NG 語検査から外す
        unquoted = [(ln, QUOTE_RE.sub("", t)) for ln, t in visible + [(s.line, strip_md(s.title))]]
        for ln, t in unquoted:
            for p in ng.get("buzzword", []):
                m = p.search(t)
                if m:
                    issues.append(Issue("warning", ln, s, "buzzword",
                                        f"`{m.group(0)}`。具体的な対象・数値に置き換える"))
        for ln, t in unquoted:
            for p in ng.get("tone", []):
                m = p.search(t)
                if m:
                    issues.append(Issue("warning", ln, s, "tone",
                                        f"上からの言い方に読める `{m.group(0)}`。何をするか・相手に何が変わるかを言う"))
        for ln, t in unquoted:
            for p in ng.get("wording", []):
                m = p.search(t)
                if m:
                    issues.append(Issue("warning", ln, s, "wording", f"`{m.group(0)}` は職場で使わない言い方。{WORDING_HINT}"))
        for ln, t in unquoted:
            for p in ng.get("banned", []):
                m = p.search(t)
                if m:
                    issues.append(Issue("block", ln, s, "banned-word",
                                        f"使わないと決めた語 `{m.group(0)}`（利用者の辞書 {USER_NG_FILE}）。別の語で言う"))
        if not s.appendix:
            for ln, t in unquoted + [(ln, QUOTE_RE.sub("", strip_md(c))) for ln, c in s.checks]:
                m = ASK_DECIDE_RE.search(t)
                if m and not asks_ok:
                    issues.append(Issue("block", ln, s, "asks-decision",
                                        f"読み手に決めさせる言い方 `{m.group(0)}`。決めたことを伝えて、違いがあれば言ってもらう形にする"
                                        "（決めきれない所は、書く前に依頼者に聞く）。依頼者が「決めてもらう」と言ったデッキだけ、"
                                        "頭に `<!-- asks: decide（依頼者「…」） -->` と原文を残す"))
                    break
            for ln, t in unquoted:
                m = BACKREF_RE.search(t)
                if m:
                    issues.append(Issue("warning", ln, s, "audience-unseen",
                                        f"`{m.group(0)}`。聞き手はそれを見たか。見ていなければ、指している中身を書く"))
                    break
            for ln, t in unquoted:
                m = PREFACE_RE.search(t)
                if m:
                    issues.append(Issue("warning", ln, s, "preface",
                                        f"資料の中身を説明する前置き `{m.group(0)}`。削って、この枚で言うことから書く"
                                        "（話す文なら `::: {.notes}` へ）"))
                    break
            coined = list(dict.fromkeys(m.group(0) for _, t in unquoted for m in COINED_RE.finditer(t)
                                        if m.group(0).replace(" ", "") not in allowed_terms))
            if coined:
                issues.append(Issue("warning", s.line, s, "coined-term",
                                    f"作り手が付けた呼び名に見える語（{'、'.join(coined[:4])}）。中身で言う（何の、どういう集まりか）。"
                                    "聞き手がふだん使う語なら、頭に `<!-- terms: 語＝そう言える根拠 -->` と書く"))
            if status != "ghost" and not s.denominator:
                shown_text = " ".join(t for _, t in unquoted)
                m = RATIO_RE.search(shown_text)
                if m and not DENOM_RE.search(shown_text) and not INLINE_CODE_RE.search(" ".join(t for _, t in s.body)):
                    issues.append(Issue("warning", s.line, s, "ratio-without-count",
                                        f"割合・倍率（{m.group(0).strip()}）に、何件中かが無い。「N件中 a件」を添えるか、"
                                        "見出しに `{denominator=\"…\"}` で標本を書く"))
            names = [m.group(0) for _, t in unquoted for m in PERSON_RE.finditer(t) if m.group(1) not in PERSON_STOP]
            if names:
                issues.append(Issue("warning", s.line, s, "person-name",
                                    f"人名（{'、'.join(dict.fromkeys(names[:3]))}）。担当が決まっていなければ役割で書く"
                                    "（「経理課の担当者」）。決まっているなら、聞き手がその人を知っているかを見る"))
            for ln, t in unquoted:
                m = REQUEST_RE.search(t)
                if m:
                    issues.append(Issue("warning", ln, s, "request",
                                        f"頼みごとの文 `{m.group(0)}`。口頭でする頼みは資料に書かない。資料には決めたことと、次に誰が何をするかを書く"))
                    break
            for ln, t in unquoted:
                m = QUESTION_RE.search(t)
                if m:
                    issues.append(Issue("warning", ln, s, "question",
                                        f"問いの文 `{m.group(0)}`。記録・コード・前の資料を調べれば分かることなら、調べて答えを書く。"
                                        "聞き手にしか答えられない問いなら、口頭で聞く（資料に質問の枚を作らない）"))
                    break
            pending = bool(claims) and any(claims.get(c, {}).get("status") in ("未決", "想定") for c in s.claims)
            for ln, t in unquoted:
                m = DEADLINE_RE.search(t)
                if m and (pending or DEPENDS_RE.search(t)):
                    issues.append(Issue("warning", ln, s, "date-depends",
                                        f"相手次第の日付を言い切っている（`{m.group(0)}`）。相手の返事やレビューを待つなら、日付ではなく"
                                        "「返事から3営業日」のように書くか、決まってから書く"))
                    break
        hedges = []
        for ln, t in unquoted:
            for p in ng.get("hedge", []):
                for m in p.finditer(t):
                    hedges.append((ln, m.group(0)))
        hedge_total += len(hedges) if not s.appendix else 0
        if len(hedges) >= LIMITS["hedge_per_slide_warn"]:
            words = "、".join(w for _, w in hedges[:4])
            issues.append(Issue("warning", hedges[0][0], s, "hedge",
                                f"ヘッジ・言い訳語が{len(hedges)}個（{words}）。言い切れる所は言い切り、未確認は本人に確認"))

        # 画像と図（appendix も対象）
        for ln, alt, src in s.images:
            local = not re.match(r"^(https?:|data:|\{\{)", src)
            if local and not (deck.path.parent / src).exists():
                issues.append(Issue("block", ln, s, "image-missing",
                                    f"画像 `{src}` がない。パスを直すか、画像をデッキのフォルダに置く"))
            if not alt:
                issues.append(Issue("warning", ln, s, "image-alt",
                                    f"画像 `{src}` に代替テキストがない。`![何が写っていて何を見てほしいか](…)` と書く"))
        for ln, has_alt, _ in s.figures:
            if not has_alt:
                issues.append(Issue("warning", ln, s, "fig-alt",
                                    "図を描くセルに `#| fig-alt:` がない。図が何を示すかを1〜2文で書く"))
        image_figs = [ln for ln, _, is_images in s.figures if is_images]
        if image_figs and not any(PICK_RE.search(strip_md(t)) for _, t in s.body):
            issues.append(Issue("warning", image_figs[0], s, "pick-rule",
                                "画像を並べた図に選び方の記載がない。「N枚をすべて表示」「N枚から等間隔でk枚」などを `{.source}` に書く"))
        if image_figs or s.images:
            hits = [(ln, m.group(0)) for ln, t in [(s.line, s.title)] + s.body for m in ABSOLUTE_RE.finditer(strip_md(t))]
            if hits:
                words = "、".join(dict.fromkeys(w for _, w in hits))
                issues.append(Issue("warning", hits[0][0], s, "image-absolute",
                                    f"画像について言い切っている（{words}）。`imgfig.py sheet` で該当する画像を元の写真で"
                                    "全枚見て（端・奥・物の陰まで）、1枚も外れないことを確認する"))

        if uses_imgfig:                # 手で書いた枚数（タイトルは見ない。appendix も対象）
            hand = [(ln, m.group(0)) for ln, t in s.body
                    for m in HAND_COUNT_RE.finditer(COUNT_IDIOM_RE.sub("", strip_md(INLINE_CODE_RE.sub("〇", t))))
                    if int(re.match(r"\d+", m.group(0)).group(0)) not in asserted]
            if hand:
                words = "、".join(dict.fromkeys(w for _, w in hand))
                issues.append(Issue("block", hand[0][0], s, "hand-count",
                                    f"枚数を手で書いている（{words}）。コードで数えた値を `{{python}} len(...)` で埋めるか、"
                                    "描画のコードに assert で検算を書く（分け直した後に古い数が残るのを防ぐ）。"
                                    "選び方の注記は `imgfig.pick_note` で書く"))

        if s.appendix:
            continue   # appendix は密度制限を免除

        figures = slide_figures(s)
        if status != "ghost" and s.level == 2:
            n_el, detail = slide_elements(s, figures)
            if n_el > lim["elements_warn"]:
                issues.append(Issue("warning", s.line, s, "elements",
                                    f"要素が{n_el}個（{detail}）> {lim['elements_warn']}個。聞き手が同時に持てるのは4前後。目が行く所を1つに絞り"
                                    "（`<!-- focus: -->`）、残りは付録かノートへ"))
            for f in figures:
                fc = sum(zen_len(x) for x in f.labels)
                if f.diagram and (fc > LIMITS["figure_chars_warn"] or len(f.labels) > LIMITS["figure_labels_warn"]):
                    issues.append(Issue("warning", s.line, s, "figure-text",
                                        f"図の中の文字が多い（ラベル{len(f.labels)}個・全角{fc:g}字。上限は{LIMITS['figure_labels_warn']}個・"
                                        f"{LIMITS['figure_chars_warn']}字）。文を箱に入れて矢印でつながない。図は形（並び・流れ・数）だけにし、"
                                        "言いたいことは `.lead` の1文に"))
            work_slide = work_deck or bool(WORK_SLIDE_RE.search(" ".join(
                [s.title, s.kicker or ""] + [c for _, c in s.comments if "evidence" in c or "takeaway" in c]
                + [strip_md(t) for _, t in s.body if ".lead" in t])))
            missing = [n for f in figures if f.work and (f.kind in ("schedule", "timeline") or work_slide)
                       for n, ok in f.work if not ok]
            if missing:
                issues.append(Issue("warning", s.line, s, "step-reason",
                                    f"作業の並びに理由の無い項目（{'、'.join(missing[:4])}{'…' if len(missing) > 4 else ''}）。なぜその作業が要るか・"
                                    "なぜその順かを書く: schedule.draw・figs.timeline は `名前｜理由`、parts.steps・parts.cards は "
                                    "`(見出し, 本文, 理由)`"))

        # 列（.column）に分けた枚は列ごとに数える。左右で対比する型は合計すると必ず上限を超え、
        # 読み手から見た1列あたりの量を測れないため（2026-10-07）。列の外の箇条書きは1つの群として数える
        per_col: dict[int | None, int] = {}
        for ln_, t in s.body:
            if BULLET_RE.match(t):
                key = s.body_col.get(ln_)
                per_col[key] = per_col.get(key, 0) + 1
        bullets = max(per_col.values(), default=0)
        where = "" if len(per_col) <= 1 else f"（列ごとに数えた最大。合計は{sum(per_col.values())}）"
        if bullets > lim["bullets_block"]:
            issues.append(Issue("block", s.line, s, "bullets",
                                f"bullets {bullets} > {lim['bullets_block']}{where}。"
                                "根拠を3点に絞り、残りは appendix かノートへ"))
        elif bullets > lim["bullets_warn"]:
            issues.append(Issue("warning", s.line, s, "bullets",
                                f"bullets {bullets} > 目標{lim['bullets_warn']}{where}"))

        nlines = len(visible) + len(s.code)
        if nlines > lim["lines_block"]:
            issues.append(Issue("block", s.line, s, "lines",
                                f"{nlines}行 > {lim['lines_block']}行。話す内容は ::: {{.notes}} へ移す"))

        chars = sum(zen_len(t) for _, t in visible)
        fig_chars = sum(zen_len(x) for f in figures for x in f.labels)
        if chars > lim["body_chars_block"]:
            issues.append(Issue("block", s.line, s, "body-chars",
                                f"本文 全角{chars:g}字 > {lim['body_chars_block']}字。説明文はノートへ、スライドには証拠だけ"))
        elif chars + fig_chars > lim["body_chars_block"]:
            issues.append(Issue("warning", s.line, s, "figure-chars",
                                f"本文 全角{chars:g}字＋図の中の文字 {fig_chars:g}字 > {lim['body_chars_block']}字。本文から図のラベル・"
                                "カードへ文を移しても、読む量は減らない。言いたいことを1つにして文を減らす"))

        if len(s.code) > LIMITS["code_lines_block"]:
            issues.append(Issue("block", s.code[0][0], s, "code-lines",
                                f"表示コード{len(s.code)}行 > {LIMITS['code_lines_block']}行。要所だけ抜粋するか `#| echo: false`"))

    if main and hedge_total / len(main) > LIMITS["hedge_ratio_warn"]:
        issues.append(Issue("warning", 1, None, "hedge-density",
                            f"本編のヘッジ・言い訳語 {hedge_total}個 / {len(main)}枚。素材不足なら書き足さず本人に不足情報を尋ねる"))

    issues.extend(check_unused_names(deck))
    issues.extend(check_screen_rules(deck))
    issues.sort(key=lambda x: (x.severity != "block", x.line))
    return issues


# ---- 画面の決まり（shared/screen_rules.md。解説動画と同じ決まりを、映して話す発表に） -----------------------
# 区間を文字で書いた（0 をまたぐ区間）。数直線（parts.interval）にすると、0 をまたぐかが形で見える
INTERVAL_TEXT_RE = re.compile(r"[−-]\s?\d[\d,.]*\s*[〜~～]\s*[+＋]?\s?\d")
# 作り方のメモ（道具の名前・描画の仕組み）。聞き手には要らないので、出典の行ではなく ::: notes に書く
MAKER_NOTE_RE = re.compile(r"GSAP|DrawSVG|\bFlip\b|fragments?\b|reveal\.js|revealjs|ECharts|\bD2\b|matplotlib|Remotion|Quarto|"
                           r"スクショ|段階送り|描き終え")
QUESTION_END_RE = re.compile(r"[？?]\s*$|か\s*$")
NOTE_SENTENCE_RE = re.compile(r"[。！？!?]")


def talk_deck(deck: Deck) -> bool:
    """映して話す発表（解説動画と同じ画面の決まりを当てる）か。確認型・文書型・motion: false（配る・各自で読む）は外す。"""
    density = str(deck.front.get("density", "")).strip().strip("\"'")
    return deck.meta.get("kind", (0, ""))[1] != "confirm" and density != "document" and motion_of(deck) != "false"


def check_screen_rules(deck: Deck) -> list[Issue]:
    """画面の決まりの warning（映して話す発表だけ）。
    question-missing・recap-missing（5：冒頭に問い、最後にまとめ）、no-steps（1：話す文が3つ以上あるのに画面が変わらない）、
    interval-text（6：0 をまたぐ区間を文字で書いた）、maker-note（3：出典の行に作り方のメモ）。"""
    if not talk_deck(deck):
        return []
    main = [s for s in deck.slides if not s.appendix and s.level == 2 and has_content(s)]
    issues: list[Issue] = []
    if len(main) >= 3:
        first, last = main[0], main[-1]
        lead = " ".join(strip_md(t) for _, t in first.body if ".lead" in t)
        cells = " ".join(c for _, c in first.cells)
        if first.kicker != "問い" and not QUESTION_END_RE.search(strip_md(first.title)) and "？" not in lead \
                and "parts.question(" not in cells:
            issues.append(Issue("warning", first.line, first, "question-missing",
                                "本編の最初の枚が問いでない。聞き手が答えを待てるよう、冒頭に問いを置く（章ラベル「問い」か "
                                "parts.question。shared/screen_rules.md の5）"))
        if last.kicker not in ("まとめ", "結論") and "まとめ" not in last.title:
            issues.append(Issue("warning", last.line, last, "recap-missing",
                                "本編の最後の枚がまとめでない。持ち帰ることを並べる枚を置く（章ラベル「まとめ」。shared/screen_rules.md の5）"))
    for s in main:
        said = len(NOTE_SENTENCE_RE.findall(" ".join(t for _, t in s.notes)))
        stepped = any(STEP_RE.search(x) for x in [s.heading_attrs, *s.divs, *(b for _, b in s.body), *(c for _, c in s.cells)])
        if said >= 3 and not stepped:
            issues.append(Issue("warning", s.line, s, "no-steps",
                                f"ノートで{said}文話すのに、画面が一度も変わらない。話す文ごとにクリックで出す（parts.step・"
                                "parts.flow(stops=…)・fragment）か、話す文を減らす（shared/screen_rules.md の1）"))
        texts = [(ln, t) for ln, t in s.body] + [(s.line, c) for _, c in s.cells]
        for ln, t in texts:
            m = INTERVAL_TEXT_RE.search(t)
            if m and "parts.interval(" not in t:
                issues.append(Issue("warning", ln, s, "interval-text",
                                    f"0 をまたぐ区間を文字で書いている（`{m.group(0)}`）。数直線（parts.interval）にすると、0 をまたぐかが"
                                    "形で見える（shared/screen_rules.md の6）"))
                break
        for ln, t in s.body:
            if ln in s.body_div and ".source" in s.body_div[ln][1]:
                m = MAKER_NOTE_RE.search(t)
                if m:
                    issues.append(Issue("warning", ln, s, "maker-note",
                                        f"出典の行に作り方のメモ（`{m.group(0)}`）。聞き手に要らないので ::: notes へ（shared/screen_rules.md の3）"))
                    break
    return issues


def source_texts(s: Slide) -> list[tuple[int, str]]:
    """出典の行の文（行番号, Markdown のまま）。`::: {.source}` の中の行と、`[…]{.source}` の [] の中（コードのセルが組む文も）。"""
    out = []
    for ln, raw in s.body + [(s.line, line) for _, c in s.cells for line in c.splitlines()]:
        if ".source" in s.body_div.get(ln, (0, ""))[1]:
            out.append((ln, raw))
            continue
        for m in SOURCE_SPAN_END_RE.finditer(raw):
            depth, i = 1, m.start()                  # 対になる [ まで戻る（中にリンクがあってもよい）
            while i > 0 and depth:
                i -= 1
                depth += {"]": 1, "[": -1}.get(raw[i], 0)
            out.append((ln, raw[i + 1:m.start()] if not depth else raw[:m.start()]))
    return out


def internal_refs(raw: str) -> list[str]:
    """出典の行の文から、社内向けの出典（§・文書や節の番号・打ち合わせの日付）を拾う。聴衆が開ける出典の件は見ない。"""
    found: list[str] = []
    public = False
    for entry in SOURCE_SPLIT_RE.split(COMMENT_RE.sub("", INLINE_CODE_RE.sub("", raw))):
        if not (public and entry.lstrip().startswith("§")):       # 「RFC 9110 §3、§4」の §4 は、前の件の続き
            public = bool(PUBLIC_REF_RE.search(entry)) and not INTERNAL_DOC_RE.search(entry)
        if public:
            continue
        text = strip_md(entry)
        found += [m.group(0).strip() for rx in INTERNAL_REF_RES for m in rx.finditer(text)
                  if not PUBLIC_NUMBERED_RE.match(m.group(0))]
    return list(dict.fromkeys(found))


def check_outside_sources(deck: Deck) -> list[Issue]:
    """聞き手がチームの外にいるデッキだけ、出典の行に残った社内向けの出典を warning にする（付録の枚も見る）。"""
    if deck.meta.get("audience-scope", (0, ""))[1] != "outside":
        return []
    issues = []
    for s in deck.slides:
        hits = [(ln, h) for ln, raw in source_texts(s) for h in internal_refs(raw)]
        if hits:
            words = "、".join(list(dict.fromkeys(h for _, h in hits))[:4])
            issues.append(Issue("warning", hits[0][0], s, "source-internal",
                                f"出典の行に、チームの外の聞き手が開けない出典（{words}）。聞き手が開ける出典か、知っている資料の名前だけを"
                                "書き、文書や節の番号・打ち合わせの日付は `<!-- evidence: … -->` か ::: notes に移す"))
    return issues


def motion_of(deck: Deck) -> str:
    """YAML の motion（書かなければ既定の true）。YAML の真偽値は大文字でもよいので小文字にそろえる。"""
    return str(deck.front.get("motion", "")).strip().strip("\"'").lower() or "true"


def title_list(deck: Deck) -> str:
    out = [f"# タイトル連読（{deck.path}）"]
    main = [s for s in deck.slides if not s.appendix]
    budget = deck.meta.get("budget", (0, "?"))[1]
    out.append(f"本編 {len(main)} / budget {budget}")
    out.append("動き: なし（motion: false。図は最終状態で出し、段階送りもしない）" if motion_of(deck) == "false"
               else "動き: あり（枚を開くと図解の部品が動き、クリックで1段ずつ出せる。止めるなら YAML に motion: false）")
    if "decided-by" in deck.meta:
        out.append(f"決めた人: {deck.meta['decided-by'][1]}")
    if "purpose" in deck.meta:
        out.append(f"目的: {deck.meta['purpose'][1]}（各枚がこれにどう効くかを言えない枚は削る）")
    if deck.meta.get("kind", (0, ""))[1]:
        out.append(f"種類: {deck.meta['kind'][1]}（1枚＝決めたこと1つ＋確認点1つ）")
    in_appendix = False
    for s in deck.slides:
        if s.appendix and not in_appendix:
            out.append("--- appendix ---")
            in_appendix = True
        ev = next((c for _, c in s.comments if "evidence" in c), "")
        ev = re.sub(r"^.*?evidence\s*:\s*|\s*-->.*$", "", ev.strip())
        line = f"{s.index:2}. {(s.kicker + '｜') if s.kicker else ''}{s.title or '(タイトルなし)'}"
        if ev:
            line += f"\n      証拠予定: {ev}"
        chk = " ".join(strip_md(t) for _, t in s.checks) or next(
            (CHECK_COMMENT_RE.search(c).group(1) for _, c in s.comments if CHECK_COMMENT_RE.search(c)), "")
        if chk:
            line += f"\n      確認点: {chk}"
        if s.takeaway:
            line += f"\n      一言: {s.takeaway}"
        if s.focus:
            line += f"\n      目が行く所: {s.focus}"
        if s.types:
            line += f"\n      種類: {', '.join(s.types)}"
        if s.denominator:
            line += f"\n      標本: {s.denominator}"
        if s.claims:
            line += f"\n      主張: {', '.join(s.claims)}"
        out.append(line)
    return "\n".join(out)


def resolve_title_style(deck: Deck, confirm: bool) -> tuple[str, str | None]:
    """デッキのタイトルの様式（short / sentence）と、その決まり方（None・"undeclared"・"invalid"）。
    宣言の無いデッキ: 本編に章ラベルが1つでもあれば short（既定）。1つも無ければ、既定が short に変わる前
    （eb0c6c1）からある完全文のデッキとみなして sentence。本編の枚が無い qmd（付録だけを別のファイルに分けたもの）は、
    付録の枚の見出しで同じ判定をする。確認型は sentence（design-doc スキル）。"""
    style = str(deck.front.get("title-style", "")).strip().strip("\"'")
    note = None
    if not style:
        main = [s for s in deck.slides if s.level == 2 and not s.appendix] \
            or [s for s in deck.slides if s.level == 2]
        if main and not any(s.kicker for s in main):
            style, note = "sentence", "undeclared"
        else:
            style = "short"
    elif style not in TITLE_STYLES:
        style, note = "short", "invalid"
    if confirm:
        style = "sentence"
    return style, note


def char_limits(deck: Deck, s: Slide) -> tuple[str, str]:
    """枚の題と本文の今の字数と上限（check_deck の title-length・body-chars と同じ数え方）。slide-reader に渡すファイルの頭に書き、
    上限の中に収まる直し方（置き換える・ほかを削って足す・ノートへ）を返させる（受信箱 #32）。(題の行, 本文の行)。"""
    confirm = deck.meta.get("kind", (0, ""))[1] == "confirm"
    style, _ = resolve_title_style(deck, confirm)
    density = str(deck.front.get("density", "")).strip().strip("\"'")
    lim = {**LIMITS, **DENSITY_LIMITS.get(density, {})}
    plain = strip_md(s.title)
    if is_mostly_ascii(plain):
        words = len(plain.split())
        title = f"題 {words}語／上限 {8 if style == 'short' else LIMITS['title_words_block']}語"
    else:
        tl = (LIMITS["short_title_chars_block"] if style == "short"
              else LIMITS["confirm_title_chars_block"] if confirm else LIMITS["title_chars_block"])
        title = f"題 全角{zen_len(plain):g}字／上限 {tl:g}字"
    chars = sum(zen_len(t) for t in (strip_md(t) for _, t in s.body) if t)
    return title, f"本文 全角{chars:g}字／上限 {lim['body_chars_block']:g}字"


# 同じものを指す呼び名の組（受信箱 #40）。1枚の中（題・本文・表）で、同じ組の語が2つ以上出たら warning（alias-mix）。
# 比べる元と先の呼び名は、題で「現行」、表の見出しで「旧方式」のように揺れやすく、読み手は同じものか止まって考える
ALIAS_GROUPS = [
    ("比べる元", ["現行", "旧方式", "従来方式", "既存方式", "旧版"]),
    ("比べる先", ["新方式", "新版", "変更後", "提案方式"]),
]


def check_alias_mix(s: Slide) -> list[Issue]:
    """1枚の中で、同じものを指す呼び名の組の語が2つ以上出ていれば warning。"""
    text = "\n".join([strip_md(s.title or "")] + [re.sub(r"<!--.*?-->", "", t) for _, t in s.body])
    out = []
    for name, words in ALIAS_GROUPS:
        found = [w for w in words if w in text]
        if len(found) >= 2:
            out.append(Issue("warning", s.line, s, "alias-mix",
                             f"同じものを指すらしい呼び名が混ざっている（{name}：{'・'.join(f'「{w}」' for w in found)}）。"
                             "題・本文・表の見出しで呼び名を1つにそろえる（別のものなら、違いが分かる名前にする）"))
    return out


TAKEAWAY_NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")


def check_takeaway_buried(s: Slide) -> list[Issue]:
    """持ち帰る一言（takeaway）の数が、枚の中で表の中にしか無ければ warning（受信箱 #41）。
    表のほかの数と同じ大きさで並ぶと、いちばん言いたい数が埋もれる。題・本文（表の外）に1つでもあれば出さない。"""
    if not s.takeaway:
        return []
    nums = TAKEAWAY_NUM_RE.findall(s.takeaway)
    if not nums:
        return []
    rows = [re.sub(r"<!--.*?-->", "", t) for _, t in s.body if re.match(r"\s*\|", t)]
    if not rows:
        return []
    outside = "\n".join([strip_md(s.title or "")] + [re.sub(r"<!--.*?-->", "", t) for _, t in s.body
                                                        if not re.match(r"\s*\|", t)])
    in_table = [n for n in nums if any(re.search(rf"(?<![\d.]){re.escape(n)}(?![\d])", r) for r in rows)]
    if not in_table or any(re.search(rf"(?<![\d.]){re.escape(n)}(?![\d])", outside) for n in nums):
        return []
    return [Issue("warning", s.line, s, "takeaway-in-table",
                  f"持ち帰る一言の数（{'・'.join(in_table)}）が表の中にしか無い。表のほかの数と同じ大きさで埋もれるので、"
                  "表の外に大きく出す（`[数]{.big}` か `[文]{.lead}`。slide_types.md の「表が中心の枚」）")]


def standalone_texts(deck: Deck) -> list[tuple[Slide, str]]:
    """本編の各枚について、その枚だけを見た読み手に渡す文（聴衆の1行、タイトル、見える本文、画像の代替テキスト）。
    ノート・コメント・コード・他の枚は入れない。1枚ごとに別のコンテキストで読ませ、知らない語（デッキの中で作った
    呼び名・前の枚でしか説明していない語）を拾うため（2026-10-19。「内観寄りの版」のような名前が、その枚だけでは
    何を指すか分からないまま通っていた）。"""
    fields = [("聴衆", "audience"), ("聴衆が見たもの・使う語", "audience-knows"), ("聴衆の関心", "audience-cares"),
              ("聴衆がこの資料ですること", "audience-does"), ("聴衆の目的", "purpose")]
    header = [f"<!-- {label}: {deck.meta[key][1]} -->" for label, key in fields if key in deck.meta]
    scope = deck.meta.get("audience-scope", (0, ""))[1]
    if scope in brief.AUDIENCE_SCOPES:
        header.append(f"<!-- 聴衆の範囲: {scope}（{brief.AUDIENCE_SCOPES[scope]}） -->")
    out = []
    for s in deck.slides:
        if s.appendix or not has_content(s):
            continue
        head = ((s.kicker + "｜") if s.kicker else "") + strip_md(s.title)
        tl, bl = char_limits(deck, s)
        lines = [f"<!-- 枚: slide-{s.index:02d}・版: {slide_version(s)} -->", *(header or ["<!-- 聴衆: -->"]),
                 f"<!-- 字数: {tl}・{bl}（直し方はこの上限の中に収める） -->", "",
                 f"## {head}" if s.title else "## (タイトルなし)", ""]
        for _, raw in s.body:
            t = re.sub(r"<!--.*?-->", "", raw).rstrip()
            if t.strip():
                lines.append(t)
        alts = [a for _, a, _ in s.images if a]
        if alts or s.fig_alts:
            lines += ["", *[f"[画像] {a}" for a in alts], *[f"[図] {a}" for a in s.fig_alts]]
        out.append((s, "\n".join(lines).rstrip() + "\n"))
    return out


def slide_version(s: Slide) -> str:
    """枚の版（見出し・本文・図のコード・画像・コメントから作る8桁）。ノートは入れない（ノートを直しても読み直しは要らない）。
    検収の返事（slide-reader・PNG の一言）にこの版を写させ、枚を直したあとの古い返事を見分ける。"""
    return _accept.version(s.title, s.heading_attrs, *(t for _, t in s.body), *(c for _, c in s.cells),
                           *(c for _, c in s.comments), *(src for _, _, src in s.images))


def png_number(deck: Deck, s: Slide) -> int:
    """render_check.sh の _check/slide-NN.png の NN（YAML に title があれば表紙が1枚目）。"""
    return s.index + (1 if deck.front.get("title") else 0)


VERSION_RE = _accept.VERSION_RE


def write_standalone(deck: Deck) -> list[Path]:
    """本編の各枚の見える文を _check/standalone/slide-NN.md に書く（前の文は消し、返事は残す。shared/acceptance.py）。"""
    return _accept.write_texts(deck.path.parent / "_check" / "standalone", "slide",
                               [(f"slide-{s.index:02d}", text) for s, text in standalone_texts(deck)])


_reply = _accept.read_reply


def acceptance(deck: Deck) -> tuple[list[str], list[str]]:
    """検収の記録（_check/standalone/ の slide-NN.reader.md と slide-NN.glance.md）を今の枚と比べる。(WARNING の行, 対照の行)。
    照合の決まりは解説動画の場面と同じ（shared/acceptance.py の compare）。"""
    units = [_accept.Unit(label=f"{s.index}", title=f"{s.index}枚目", stem=f"slide-{s.index:02d}", version=slide_version(s),
                          takeaway=s.takeaway, focus=s.focus, source=slide_source(deck, s)) for s, _ in standalone_texts(deck)]
    return _accept.compare(units, deck.path.parent / "_check" / "standalone")


def slide_source(deck: Deck, s: Slide) -> str:
    """枚の qmd（見出しから次の見出しの前まで）。直す前に戻すときに使う。"""
    end = min((x.line for x in deck.slides if x.line > s.line), default=len(deck.all_lines) + 1)
    return "\n".join(deck.all_lines[s.line - 1:end - 1]).rstrip() + "\n"


def design(deck: Deck) -> tuple[list[str], list[str]]:
    """図のある本編の枚のデザインのレビュー（shared/figure_design.py）。文と表だけの枚は見ない。"""
    shots = [_design.Shot(f"{s.index}枚目", f"slide-{s.index:02d}", slide_version(s),
                          deck.path.parent / "_check" / f"slide-{png_number(deck, s):02d}.png", source=slide_source(deck, s))
             for s in deck.slides if not s.appendix and (figure_sources(s)[1] or any(i.strip().startswith("{=html}") for i, _ in s.cells))]
    if not shots:
        return [], [f"{deck.path}: 見る図が無い"]
    return _design.check(shots, deck.path.parent / "_check/standalone", "slide")


FACT_CALL_RE = re.compile(r"\b(?:parts\.(?:flow|bars|echart_bars|echart|stack|stat|interval|cards|steps|pictos)|figs\.\w+|archfig\.draw|schedule\.draw|plt\.|ax\.)")


def figure_sources(s: Slide) -> tuple[str, str, list[str], list[str]]:
    """枚の図のソース：(種類, コード, 箱, 矢印)。流れ図（parts.flow の D2・{mermaid}）は箱と矢印の一覧も出す。
    写真を並べた図（imgfig）は、元の写真との確認が別にあるので入れない。"""
    kinds, code, boxes, arrows = [], [], [], []
    for info, body in s.cells:
        if MERMAID_RE.match(info):
            got = _facts.mermaid_parts(body)
            kinds.append("Mermaid")
        elif FACT_CALL_RE.search(body):
            got = ([], [])
            for src in re.findall(r'parts\.flow\(\s*r?"""(.*?)"""', body, re.S):
                b, a = _facts.d2_parts(src)
                got = (got[0] + b, got[1] + a)
            kinds.append("D2" if got[0] else "コード")
        else:
            continue
        code.append(body)
        boxes += got[0]
        arrows += got[1]
    if "コード" in kinds:              # 箱と矢印だけでは足りない図があれば、ソースをそのまま渡す
        boxes, arrows = [], []
    return "・".join(dict.fromkeys(kinds)), "\n".join(code), boxes, arrows


def facts(deck: Deck) -> tuple[list[str], list[str]]:
    """図の中身と、同じ枚の見える文・ノート・主張の表の行の照合（shared/figure_facts.py）。"""
    table = load_claims_for(deck.path.parent)[0] or {}
    figs = []
    for s in deck.slides:
        kind, code, boxes, arrows = figure_sources(s)
        if not code:
            continue
        text = [strip_md(s.title), *(re.sub(r"<!--.*?-->", "", t).rstrip() for _, t in s.body), *(t for _, t in s.notes)]
        text += [c for _, c in s.comments if c.strip().startswith(("evidence", "denominator"))] + _facts.claim_lines(table, s.claims)
        png = deck.path.parent / "_check" / f"slide-{png_number(deck, s):02d}.png"
        figs.append(_facts.Fig(f"{s.index}枚目", f"slide-{s.index:02d}", png, kind, code, "\n".join(t for t in text if t.strip()), boxes, arrows))
    if not figs:
        return [], [f"{deck.path}: 照合する図が無い"]
    return _facts.check(figs, deck.path.parent / "_check/standalone", "slide", deck.path, "slides")


def changed_slides(deck: Deck) -> list[int] | None:
    """git の HEAD の版と比べて、変わった・増えた枚の PNG の番号。HEAD の版が読めなければ None。"""
    text = brief.head_text(deck.path)
    if text is None:
        return None
    before = {slide_version(s) for s in parse_deck(deck.path, text).slides}
    return [png_number(deck, s) for s in deck.slides if slide_version(s) not in before]


def pace_of(deck: Deck) -> str:
    return deck.meta.get("pace", (0, "careful"))[1]


# ---- 対象ファイル ---------------------------------------------------------
repo_root = stophook.repo_root


def all_decks(root: Path) -> list[Path]:
    # "_" で始まるフォルダ（_template 等）は Quarto と同じく対象外
    return sorted(p for p in (root / "decks").glob("**/index.qmd")
                  if not any(part.startswith("_") for part in p.relative_to(root).parts))


def changed_decks(root: Path) -> list[Path]:
    """git で未コミットの変更がある decks/**/*.qmd。git が無ければ全 deck。"""
    try:
        r = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all", "--", "decks"],
                           cwd=root, capture_output=True, text=True, check=True)
    except Exception:
        return all_decks(root)
    paths = []
    for line in r.stdout.splitlines():
        p = line[3:].split(" -> ")[-1].strip().strip('"')
        if (p.endswith(".qmd") and (root / p).exists()
                and not any(part.startswith("_") for part in Path(p).parts)):
            paths.append(root / p)
    return sorted(set(paths))


# 書き換えの印・このセッションが書き換えたデッキ・同じ Stop の2回目は shared/stophook.py（台本の検査と共有）
WRITE_HINT = stophook.WRITE_HINT
EDIT_TOOLS = stophook.EDIT_TOOLS
session_decks = stophook.session_paths


def first_run(session: str, transcript: str) -> bool:
    """同じ Stop で2回呼ばれたら2回目は何もしない（shared/stophook.py）。"""
    return stophook.first_run(session, transcript, "lint_slides")


def check_unused_names(deck: Deck) -> list[Issue]:
    """{python} のセルで定義したのに、どのセルにも本文の `{python} 名前` にも使われない名前を通知する。

    枚を外したあとに計算だけが残ると、一次データが動いたときにその計算で描画が止まる。
    数えないもの: `_` で始まる名前、組で受ける代入（`fig, ax = plt.subplots()` の使わない片方）、import
    （読み込むだけで効くモジュールがある）。セルの設定の `#| …: !expr 名前` は使ったものとみなす。
    """
    cells: list[tuple[int, str]] = []
    lines = deck.all_lines
    i = 0
    while i < len(lines):
        m = FENCE_RE.match(lines[i])
        if m and m.group(3).strip().startswith("{python"):
            fence, start, buf = m.group(2), i + 1, []
            i += 1
            while i < len(lines) and not (lines[i].strip().startswith(fence) and lines[i].strip().strip(fence[0]) == ""):
                buf.append(lines[i])
                i += 1
            cells.append((start, "\n".join(buf)))
        i += 1
    defined: dict[str, int] = {}
    used: set[str] = set()
    for start, code in cells:
        for m in re.finditer(r"^\s*#\|[^\n]*!expr\s+([^\n]+)", code, re.M):
            used.update(re.findall(r"[A-Za-z_]\w*", m.group(1)))
        try:
            tree = ast.parse(code)
        except SyntaxError:
            continue
        for node in tree.body:
            names: list[str] = []
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names = [node.name]
            elif isinstance(node, ast.Assign):
                names = [t.id for t in node.targets if isinstance(t, ast.Name)]
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                names = [node.target.id]
            for n in names:
                defined.setdefault(n, start + node.lineno)
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                used.add(node.id)
    for line in lines:   # 本文の `{python} 名前`
        for expr in re.findall(r"`\{python\}\s*([^`]+)`", line):
            used.update(re.findall(r"[A-Za-z_]\w*", expr))
    unused = sorted((ln, n) for n, ln in defined.items() if n not in used and not n.startswith("_"))
    if not unused:
        return []
    names = "、".join(n for _, n in unused[:8]) + ("…" if len(unused) > 8 else "")
    return [Issue("warning", unused[0][0], None, "unused-name",
                  f"セルで定義したが使っていない名前が{len(unused)}個（{names}）。外した枚の計算の残りなら消す"
                  "（一次データを読む計算が残ると、データが動いたときに描画が止まる）")]


def check_text(path: Path, ng: dict[str, list[re.Pattern]]) -> list[Issue]:
    """qmd 以外の文（シートの見出し・説明の文・返事の下書き）に、語の検査だけを当てる（--text）。

    見るのは、使わないと決めた語（banned）・未確定の記述（placeholder）・読み手に決めさせる言い方・聞き手が見たか
    分からない資料への参照・作り手が付けた呼び名・上からの言い方・バズワード。枚の構造や字数は見ない。
    """
    issues: list[Issue] = []
    for ln, raw in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        for sev, rule, msg in textcheck.check_line(textcheck.clean(raw), ng):   # 台本の文と同じ検査（shared/textcheck.py）
            issues.append(Issue(sev, ln, None, rule, msg))
    issues.sort(key=lambda x: (x.severity != "block", x.line))
    return issues


# ---- hook -----------------------------------------------------------------
def hook_counter(session: str, reset: bool = False) -> int:
    return stophook.counter(session, "lint_slides", reset)


def run_hook() -> int:
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    cwd = Path(data.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    root = repo_root(cwd)
    session = str(data.get("session_id", "default"))
    transcript = str(data.get("transcript_path") or "")
    if transcript and not first_run(session, transcript):
        return 0
    ng = load_ng_words()

    decks = changed_decks(root)
    if transcript:
        mine = session_decks(Path(transcript), decks)
        if mine is not None:
            decks = mine
    blocks: list[str] = []
    for p in decks:
        deck = parse_deck(p)
        rel = p.relative_to(root) if p.is_relative_to(root) else p
        quick = pace_of(deck) == "quick"
        for i in check_deck(deck, ng, approved_baseline(p)):
            if i.severity == "block" and (not quick or i.rule in QUICK_BLOCKS):
                blocks.append(i.fmt(rel))

    if not blocks:
        hook_counter(session, reset=True)
        return 0
    n = hook_counter(session)
    if n > LIMITS["hook_max_blocks"]:
        # 無限ループ防止: 上限を超えたら止めずに本人へ通知する
        print(json.dumps({"systemMessage": f"lint_slides: {len(blocks)}件の違反が{LIMITS['hook_max_blocks']}回の修正後も残っています。"
                                           f"手動確認が必要です。先頭: {blocks[0]}"}, ensure_ascii=False))
        hook_counter(session, reset=True)
        return 0
    head = blocks[:10]
    more = f"\n…ほか{len(blocks) - 10}件" if len(blocks) > 10 else ""
    reason = ("スライド lint が不合格です。該当スライドだけを Edit で直し（全再生成しない）、"
              "素材不足が原因なら書き足さず本人に不足情報を尋ねてください。\n" + "\n".join(head) + more)
    print(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))
    return 0


# ---- main -----------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*", type=Path)
    ap.add_argument("--hook", action="store_true", help="Claude Code Stop hook として動く")
    ap.add_argument("--titles", action="store_true", help="タイトル連読リストだけを出す")
    ap.add_argument("--text", action="store_true",
                    help="qmd 以外の文（シートの見出し・説明の文・返事の下書き）に、語の検査だけを当てる")
    ap.add_argument("--standalone", action="store_true",
                    help="本編の各枚の見える文を _check/standalone/slide-NN.md に1枚1ファイルで書き出す（slide-reader に1枚ずつ読ませる）")
    ap.add_argument("--accept", action="store_true",
                    help="検収の記録（slide-reader の返事・PNG だけを見た読み手の返事）を今の枚と比べる（check_deck.sh が描画のあとに呼ぶ）")
    ap.add_argument("--facts", action="store_true", help="図の語・数値・矢印が、同じ枚の文・ノート・主張の表にあるかの照合")
    ap.add_argument("--design", action="store_true", help="図のデザインのレビュー（作り手とは別の担当が5項目を見る）")
    ap.add_argument("--quick", action="store_true", help="<!-- pace: quick --> と同じに扱う（止めるのは placeholder・image-missing・banned-word だけ）")
    ap.add_argument("--full", action="store_true", help="<!-- pace: quick --> のデッキでも、全部の block で止める")
    ap.add_argument("--changed", action="store_true",
                    help="git の HEAD と比べて変わった枚の PNG の番号をカンマ区切りで出す（check_deck.sh --quick が使う）")
    args = ap.parse_args()

    if args.hook:
        return run_hook()

    if args.text:
        if not args.files:
            print("--text には見るファイルを渡す", file=sys.stderr)
            return 1
        ng, worst = load_ng_words(doc_type="text"), 0
        for f in args.files:
            found = check_text(f, ng)
            for i in found:
                print(i.fmt(f))
            nb = sum(i.severity == "block" for i in found)
            print(f"-- {f}: block {nb} / warning {len(found) - nb}（語の検査だけ。文の意味・構成は見ない）")
            worst = 2 if nb else worst
        return worst

    files = args.files or all_decks(repo_root(Path.cwd()))
    if not files:
        print("対象の .qmd がない", file=sys.stderr)
        return 0
    ng = load_ng_words()
    worst = 0
    for f in files:
        deck = parse_deck(f)
        if args.titles:
            print(title_list(deck))
            continue
        if args.standalone:
            paths = write_standalone(deck)
            print(f"-- {f}: 本編 {len(paths)}枚を書き出した。1枚ずつ、他の枚を渡さずに slide-reader に読ませ、"
                  "返事を slide-NN.reader.md に保存する。PNG は slide-glance に1枚ずつ見せ、返事を slide-NN.glance.md に保存する")
            for (s, _), p in zip(standalone_texts(deck), paths):
                png = deck.path.parent / "_check" / f"slide-{png_number(deck, s):02d}.png"
                print(f"   {p}  ／ PNG {png}（版 {slide_version(s)}）")
            continue
        if args.accept or args.facts or args.design:
            warns, lines = (acceptance if args.accept else facts if args.facts else design)(deck)
            print("\n".join(warns + lines))
            continue
        if args.changed:
            nums = changed_slides(deck)
            print(",".join(map(str, nums)) if nums else "")
            continue
        issues = check_deck(deck, ng, approved_baseline(f))
        rulelog.record("slides", f, ((i.severity, i.rule) for i in issues))
        nb = sum(i.severity == "block" for i in issues)
        nw = len(issues) - nb
        for i in issues:
            print(i.fmt(f))
        print(f"-- {f}: block {nb} / warning {nw}")
        if (args.quick or pace_of(deck) == "quick") and not args.full:
            held = [i for i in issues if i.severity == "block" and i.rule not in QUICK_BLOCKS]
            nb -= len(held)
            print(f"-- pace: quick（急ぎ）。止めるのは {'・'.join(QUICK_BLOCKS)} だけ。ほかの block {len(held)}件は直さずに出せるが、"
                  "省いた検査と一緒に報告に書く")
        print(scope_line(deck))
        terms = source_terms(deck)
        if terms:
            print("-- 設計書の語をそのまま使った箇所（聴衆に通じる語かを人が見る。lint は判定しない）:")
            print("\n".join(terms))
        print()
        print(title_list(deck))
        print()
        if nb:
            worst = 2
    return worst


if __name__ == "__main__":
    sys.exit(main())
