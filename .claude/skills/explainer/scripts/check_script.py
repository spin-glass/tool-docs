#!/usr/bin/env python3
"""解説動画の台本（videos/<id>/script.md）の検査。標準ライブラリのみ。

使い方:
  python3 check_script.py videos/<id>/script.md   # 違反と骨子の連読（場面｜問い｜形｜一言）
  python3 check_script.py videos/<id>             # フォルダでも同じ
  python3 check_script.py                         # videos/*/script.md を全部（_ で始まるフォルダは見ない）
  python3 check_script.py --hook                  # Stop hook。このセッションが書き換えた台本だけを見て、block があれば止める
  python3 check_script.py --standalone videos/<id> # 場面ごとの文を _check/standalone/scene-NN.md に（slide-reader に1場面ずつ渡す）
                                                  # と、場面ごとに撮るコマの時刻（scene-NN=秒）を1行に出す（check_video.sh が使う）
  python3 check_script.py --accept videos/<id>     # 検収の記録（scene-NN.reader.md・scene-NN.glance.md）を今の場面と比べる

見るもの:
  前段の項目（audience・action・minutes・voice・status。shared/brief.py。スライドと同じ決まり）
  骨子（場面ごとの 問い・形・一言・目が行く所）と、承認（status: approved）の前に文を書いていないか
  文（語の検査は shared/textcheck.py でスライドと同じ。字幕の2行に収まるか、合図 [語]{名前} の重なり）
  画面の決まり（shared/screen_rules.md）：場面に合図が無い（画面が変わらない）、最初が問い・最後がまとめでない
  承認後の骨子の変更（git の HEAD の版と比べる。承認し直しは <!-- reapproved: 本人「…」 YYYY-MM-DD -->）
  timeline.json が台本より古くないか（文や合図を変えたら npm run tts）

終了コード: 0=block なし / 2=block あり
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
SHARED = REPO / "shared"
if not (SHARED / "textcheck.py").is_file():
    sys.exit(f"tool-docs の shared/ が見つからない: {SHARED}（スキルはコピーせず、リポジトリへのリンクで入れる）")
sys.path[:0] = [str(HERE), str(SHARED)]
import acceptance  # noqa: E402
import rulelog  # noqa: E402
import brief  # noqa: E402
import scriptmd  # noqa: E402
import stophook  # noqa: E402
import textcheck  # noqa: E402

REQUIRED = ("audience", "action", "minutes", "voice", "status")
MISSING = "`{key}:` がない（script.md の先頭）。聞き手・見たあとにしてほしいこと・長さ・声・status を本人と決めてから書く"
LIMITS = {
    "sentence_chars_warn": 48,   # 字幕は24字ずつ2行まで（VideoFrame の splitLines）
    "takeaway_chars_warn": 25,   # 一言（slides の takeaway と同じ）
    "hedge_per_scene_warn": 2,
    "hook_max_blocks": 3,
}


@dataclass
class Issue:
    severity: str
    line: int
    rule: str
    message: str

    def fmt(self, path: Path | str) -> str:
        return f"{self.severity.upper():7} {path}:{self.line} {self.rule}: {self.message}"


def outline_of(script: scriptmd.Script) -> list[tuple[str, str]]:
    """承認を取った骨子（場面の id と一言）。"""
    return [(sc.id, sc.fields.get("一言", (0, ""))[1]) for sc in script.scenes]


def timeline_issues(script: scriptmd.Script) -> list[Issue]:
    tl_path = script.path.parent / "timeline.json"
    if script.status != "approved" or not any(sc.sentences for sc in script.scenes):
        return []
    if not tl_path.is_file():
        return [Issue("warning", 1, "timeline-missing", f"timeline.json が無い。npm run tts -- {script.path.parent.name}")]
    try:
        tl = json.loads(tl_path.read_text(encoding="utf-8"))
    except Exception as e:
        return [Issue("block", 1, "timeline-broken", f"timeline.json が読めない: {e}")]
    want = {s.id: s.text for sc in script.scenes for s in sc.sentences}
    got = {k: v.get("text") for k, v in tl.get("sentences", {}).items()}
    cues = {c.name for sc in script.scenes for s in sc.sentences for c in s.cues}
    scenes = [sc.id for sc in script.scenes]
    if want != got or cues != set(tl.get("cues", {})) or scenes != [s["id"] for s in tl.get("scenes", [])]:
        return [Issue("warning", 1, "timeline-stale",
                      f"timeline.json が台本と合わない（文・合図・場面を変えた）。npm run tts -- {script.path.parent.name}")]
    return []


def check_script(script: scriptmd.Script, ng: dict, baseline: scriptmd.Script | None = None) -> list[Issue]:
    issues: list[Issue] = []
    # 前段（スライドと同じ決まり）
    for sev, ln, rule, msg in brief.check(script.front, REQUIRED, ng, MISSING, minutes_integer=False):
        issues.append(Issue(sev, ln, rule, msg))
    approved = script.status == "approved"
    if approved and "decided-by" not in script.front:
        issues.append(Issue("warning", 1, "decided-by-missing",
                            "status: approved なのに decided-by が無い。骨子を承認した本人の原文と日付を `decided-by: 本人「…」 YYYY-MM-DD` に残す"))
    if not script.scenes:
        issues.append(Issue("block", 1, "scene-missing", "場面が無い。`## <id>：<段の名前>` と 問い・形・一言 を書いて骨子の承認を取る"))
        return issues

    seen_scene: dict[str, int] = {}
    seen_sent: dict[str, int] = {}
    seen_cue: dict[str, int] = {}
    for sc in script.scenes:
        if sc.id in seen_scene:
            issues.append(Issue("block", sc.line, "scene-id", f"場面の id `{sc.id}` が {seen_scene[sc.id]} 行目と重なる"))
        seen_scene.setdefault(sc.id, sc.line)
        if not sc.label:
            issues.append(Issue("warning", sc.line, "scene-label", f"場面 `{sc.id}` に段の名前が無い（左上の札に出す語）"))
        for key in ("問い", "形", "一言"):
            if key not in sc.fields or not sc.fields[key][1]:
                issues.append(Issue("warning", sc.line, "outline-missing",
                                    f"場面 `{sc.id}` に `{key}:` が無い。骨子は場面ごとに 問い・形・一言 を書いて承認を取る"))
        if "一言" in sc.fields and textcheck.zen_len(sc.fields["一言"][1]) > LIMITS["takeaway_chars_warn"]:
            ln, v = sc.fields["一言"]
            issues.append(Issue("warning", ln, "takeaway-long", f"一言が全角{LIMITS['takeaway_chars_warn']}字を超える: {v}"))
        for key, (ln, v) in sc.fields.items():
            for sev, rule, msg in textcheck.check_line(textcheck.clean(v), ng, "script"):
                issues.append(Issue(sev, ln, rule, msg))
        for ln, raw in sc.stray:
            issues.append(Issue("warning", ln, "stray-line",
                                f"骨子（問い・形・一言・目が行く所）でも文（`- id: 文`）でもない行: {raw[:30]}。メモは <!-- --> に入れる"))
        if sc.sentences and not approved:
            issues.append(Issue("block", sc.sentences[0].line, "ghost-body",
                                f"骨子の承認（status: approved）の前に文を書いている（場面 `{sc.id}`）。骨子だけを見せて承認を取る"))
        if approved and not sc.sentences:
            issues.append(Issue("block", sc.line, "sentence-missing", f"場面 `{sc.id}` に話す文が無い"))
        hedge_words: list[str] = []
        for s in sc.sentences:
            if s.id in seen_sent:
                issues.append(Issue("block", s.line, "sentence-id", f"文の id `{s.id}` が {seen_sent[s.id]} 行目と重なる"))
            seen_sent.setdefault(s.id, s.line)
            for c in s.cues:
                if c.name in seen_cue:
                    issues.append(Issue("block", s.line, "cue-duplicate", f"合図 `{c.name}` が {seen_cue[c.name]} 行目と重なる"))
                seen_cue.setdefault(c.name, s.line)
            if any(ch in s.text for ch in "[]{}"):
                issues.append(Issue("warning", s.line, "cue-markup", "合図の書き方が崩れている。`[語]{名前}`（名前は英字で始める）"))
            if textcheck.zen_len(s.text) > LIMITS["sentence_chars_warn"]:
                issues.append(Issue("warning", s.line, "sentence-long",
                                    f"文が全角{LIMITS['sentence_chars_warn']}字を超える（字幕が2行に収まらない）。2文に分ける"))
            for sev, rule, msg in textcheck.check_line(textcheck.clean(s.text), ng, "script"):
                issues.append(Issue(sev, s.line, rule, msg))
            hedge_words += textcheck.hedges(s.text, ng)
        if len(hedge_words) >= LIMITS["hedge_per_scene_warn"]:
            issues.append(Issue("warning", sc.line, "hedge",
                                f"場面 `{sc.id}` にヘッジ・言い訳語が{len(hedge_words)}個（{'、'.join(hedge_words[:4])}）。言い切れる所は言い切る"))
        # 画面の決まり 1（1文1変化）：文が3つ以上あって合図が無い場面は、文の切れ目でしか画面が変わらない
        if approved and len(sc.sentences) >= 3 and not any(s.cues for s in sc.sentences):
            issues.append(Issue("warning", sc.line, "cue-missing",
                                f"場面 `{sc.id}` は文が{len(sc.sentences)}つあるのに合図 `[語]{{名前}}` が無い。話す語の瞬間に画面を変える（shared/screen_rules.md の1）"))
    # 画面の決まり 5（冒頭に問い、最後にまとめ）
    first, last = script.scenes[0], script.scenes[-1]
    if "問い" not in first.fields.get("形", (0, ""))[1]:
        issues.append(Issue("warning", first.line, "question-missing",
                            "最初の場面の形が「問い」でない。冒頭で問いを見せる（shared/screen_rules.md の5）"))
    if len(script.scenes) > 1 and "まとめ" not in last.fields.get("形", (0, ""))[1]:
        issues.append(Issue("warning", last.line, "recap-missing",
                            "最後の場面の形が「まとめ」でない。最後に持ち帰ることを並べる（shared/screen_rules.md の5）"))
    # 承認後の骨子の変更
    if baseline is not None and baseline.status == "approved" and approved \
            and not (brief.reapprovals(script.text) - brief.reapprovals(baseline.text)):
        before, after = outline_of(baseline), outline_of(script)
        if before != after:
            changed = [f"{i}「{t}」" for i, t in after if (i, t) not in before][:3]
            issues.append(Issue("warning", script.scenes[0].line, "approved-outline-changed",
                                f"承認済みの骨子から場面か一言が変わった（{'、'.join(changed) or '場面が減った'}）。本人に変更を見せて承認を取り直し、"
                                "`<!-- reapproved: 本人「…」 YYYY-MM-DD -->` を書く"))
    issues += timeline_issues(script)
    issues.sort(key=lambda i: (i.severity != "block", i.line))
    return issues


# ---- 検収（shared/acceptance.py。スライドの1枚と同じ照合を、1場面ずつ） --------------------------
def check_dir(script: scriptmd.Script) -> Path:
    return script.path.parent / "_check"


def scene_text(script: scriptmd.Script, sc: scriptmd.Scene) -> str:
    """slide-reader に渡す1場面の文：聞き手の欄と、段の名前と、話す文（骨子・合図の印・他の場面は入れない）。"""
    f = script.front
    head = [f"<!-- {label}: {f[key][1]} -->" for label, key in (("聴衆", "audience"), ("聴衆の目的", "purpose"),
                                                                  ("見たあとにすること", "action")) if key in f]
    return "\n".join([*head, "", f"## {sc.label or sc.id}", "", *(s.text for s in sc.sentences)]).rstrip() + "\n"


def scene_version(script: scriptmd.Script, sc: scriptmd.Scene) -> str:
    return acceptance.version(sc.id, sc.label, *(s.text for s in sc.sentences))


def scene_shots(script: scriptmd.Script) -> list[tuple[str, float]]:
    """場面ごとに撮るコマ：一言を言い終え、図を見せる間の終わり（timeline.json の場面の end の少し前）。"""
    tl = json.loads((script.path.parent / "timeline.json").read_text(encoding="utf-8"))
    ends = {s["id"]: s["end"] for s in tl.get("scenes", [])}
    return [(f"scene-{n:02d}", round(max(0.0, ends[sc.id] - 0.05), 3)) for n, sc in enumerate(script.scenes, 1) if sc.id in ends]


def scene_units(script: scriptmd.Script) -> list[acceptance.Unit]:
    out = []
    for n, sc in enumerate(script.scenes, 1):
        stem = f"scene-{n:02d}"
        v = scene_version(script, sc)
        png = check_dir(script) / f"{stem}.png"
        gv = acceptance.version(v, hashlib.sha256(png.read_bytes()).hexdigest()) if png.is_file() else None
        out.append(acceptance.Unit(label=sc.id, title=f"場面{n} {sc.id}", stem=stem, version=v,
                                   takeaway=sc.fields.get("一言", (0, None))[1], focus=sc.fields.get("目が行く所", (0, None))[1],
                                   glance_version=gv))
    return out


def write_standalone(script: scriptmd.Script) -> list[Path]:
    items = [(f"scene-{n:02d}", f"<!-- 場面: scene-{n:02d}・版: {scene_version(script, sc)} -->\n" + scene_text(script, sc))
             for n, sc in enumerate(script.scenes, 1)]
    return acceptance.write_texts(check_dir(script) / "standalone", "scene", items)


def accept(script: scriptmd.Script) -> tuple[list[str], list[str]]:
    warns, lines = acceptance.compare(scene_units(script), check_dir(script) / "standalone", unit="場面", stem_pattern="scene-NN")
    versions = [f"  {u.stem}: 文の版 {u.version}・コマの版 {u.glance_version or '（_check/' + u.stem + '.png が無い）'}"
                for u in scene_units(script)]
    return warns, [*lines, "slide-reader には文の版、slide-glance にはコマの版を渡す:", *versions]


def baseline_of(path: Path) -> scriptmd.Script | None:
    text = brief.head_text(path)
    return scriptmd.parse(path, text) if text is not None else None


def outline_list(script: scriptmd.Script) -> str:
    rows = [f"骨子（{script.status or 'status なし'}）:"]
    for n, sc in enumerate(script.scenes, 1):
        f = {k: v for k, (_, v) in sc.fields.items()}
        rows.append(f" {n}. {sc.id}｜{sc.label}　問い: {f.get('問い', '?')}　形: {f.get('形', '?')}　一言: {f.get('一言', '?')}")
        if sc.sentences:
            rows.append(f"      文 {len(sc.sentences)}・合図 {sum(len(s.cues) for s in sc.sentences)}")
    return "\n".join(rows)


def resolve(p: Path) -> Path:
    return p / "script.md" if p.is_dir() else p


def all_scripts(root: Path) -> list[Path]:
    return sorted(p for p in (root / "videos").glob("*/script.md") if not p.parent.name.startswith("_"))


def changed_scripts(root: Path) -> list[Path]:
    import subprocess
    try:
        r = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all", "--", "videos"],
                           cwd=root, capture_output=True, text=True, check=True)
    except Exception:
        return all_scripts(root)
    out = []
    for line in r.stdout.splitlines():
        p = Path(line[3:].split(" -> ")[-1].strip().strip('"'))
        if p.name == "script.md" and (root / p).exists() and not any(x.startswith("_") for x in p.parts):
            out.append(root / p)
    return sorted(set(out))


def run_hook() -> int:
    data = stophook.read_input()
    import os
    cwd = Path(data.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    root = stophook.repo_root(cwd)
    session = str(data.get("session_id", "default"))
    transcript = str(data.get("transcript_path") or "")
    if transcript and not stophook.first_run(session, transcript, "check_script"):
        return 0
    paths = changed_scripts(root)
    if transcript:
        mine = stophook.session_paths(Path(transcript), paths)
        if mine is not None:
            paths = mine
    ng = textcheck.load_ng_words(doc_type="script")
    blocks = []
    for p in paths:
        rel = p.relative_to(root) if p.is_relative_to(root) else p
        blocks += [i.fmt(rel) for i in check_script(scriptmd.parse(p), ng, baseline_of(p)) if i.severity == "block"]
    if not blocks:
        stophook.counter(session, "check_script", reset=True)
        return 0
    if stophook.counter(session, "check_script") > LIMITS["hook_max_blocks"]:
        print(json.dumps({"systemMessage": f"check_script: {len(blocks)}件の違反が{LIMITS['hook_max_blocks']}回の修正後も残っています。"
                                           f"手動確認が必要です。先頭: {blocks[0]}"}, ensure_ascii=False))
        stophook.counter(session, "check_script", reset=True)
        return 0
    reason = ("解説動画の台本の検査が不合格です。該当の場面・文だけを直し（全部を書き直さない）、素材が足りないなら書き足さず"
              "本人に尋ねてください。\n" + "\n".join(blocks[:10]) + (f"\n…ほか{len(blocks) - 10}件" if len(blocks) > 10 else ""))
    print(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="*", type=Path)
    ap.add_argument("--hook", action="store_true", help="Claude Code の Stop hook として動く")
    ap.add_argument("--standalone", action="store_true", help="場面ごとの文を _check/standalone/ に書き、撮るコマの時刻を出す")
    ap.add_argument("--accept", action="store_true", help="検収の記録を今の場面と比べる")
    args = ap.parse_args()
    if args.hook:
        return run_hook()
    if args.standalone or args.accept:
        for p in [resolve(p) for p in args.files]:
            script = scriptmd.parse(p)
            if args.standalone:
                write_standalone(script)
                print(" ".join(f"{stem}={sec}" for stem, sec in scene_shots(script)))
            else:
                warns, lines = accept(script)
                print("\n".join([*warns, *lines]))
        return 0
    paths = [resolve(p) for p in args.files] or all_scripts(stophook.repo_root(Path.cwd()))
    ng = textcheck.load_ng_words(doc_type="script")
    worst = 0
    for p in paths:
        if not p.is_file():
            print(f"BLOCK   {p}: 台本が無い", file=sys.stderr)
            worst = 2
            continue
        script = scriptmd.parse(p)
        issues = check_script(script, ng, baseline_of(p))
        rulelog.record("script", p, ((i.severity, i.rule) for i in issues))
        for i in issues:
            print(i.fmt(p))
        print(outline_list(script))
        nb = sum(i.severity == "block" for i in issues)
        print(f"{p}: block {nb}・warning {len(issues) - nb}\n")
        if nb:
            worst = 2
    return worst


if __name__ == "__main__":
    sys.exit(main())
