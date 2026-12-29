#!/usr/bin/env python3
"""図の見本（tests/fixtures/figure_cases/）で、モデルが図を見る確認を評価する。

  python3 scripts/figure_cases.py render                       # 12枚の PNG を作る（モデルは呼ばない）
  python3 scripts/figure_cases.py run --role glance [--reps 3] # 担当に1枚ずつ見せて答えを保存する（claude の CLI）
  python3 scripts/figure_cases.py show --role glance           # 答えと、期待する判定を並べて出す
  python3 scripts/figure_cases.py run --role match             # 照合役に、文の組（match_pairs.json）を1回でまとめて渡す
  python3 scripts/figure_cases.py run --role facts             # 事実の照合役に、見本の3つの文書（facts_cases.json）を渡す
  python3 scripts/figure_cases.py run --role design            # デザインの担当に、12枚を2つの文書に分けて渡す

保存先は --out（既定 ~/.cache/tool-docs/figure_cases）。担当の指示文は .claude/agents/<担当>.md をそのまま使う。
呼び出すたびに新しい会話で、見本の名前・言いたいこと・本文は、担当に要るもの以外は渡さない。標準ライブラリのみ。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "shared"))
import acceptance  # noqa: E402

CASES_DIR = ROOT / "tests/fixtures/figure_cases"
OUT = Path.home() / ".cache/tool-docs/figure_cases"
MAX_CALLS = 60          # 1回の run で呼ぶ上限
ROLES = {"glance": "slide-glance", "match": "takeaway-match", "facts": "figure-facts", "design": "figure-design"}


def load_cases(path: Path | None = None) -> list[dict]:
    return json.loads((path or CASES_DIR / "cases.json").read_text(encoding="utf-8"))


def mermaid_blocks(text: str) -> list[str]:
    return re.findall(r"^```mermaid\n(.*?)^```", text, re.M | re.S)


def blind_name(case_id: str) -> str:
    """読み手に渡す画像の名前。見本の名前が分からないようにする。"""
    return hashlib.sha256(f"figure-case:{case_id}".encode()).hexdigest()[:8]


def agent_prompt(name: str) -> str:
    """担当の指示文（frontmatter を除いた本文）。"""
    text = (ROOT / f".claude/agents/{name}.md").read_text(encoding="utf-8")
    return re.sub(r"\A---\n.*?\n---\n", "", text, count=1, flags=re.S).strip()


def render(out: Path) -> list[Path]:
    deck = out / "deck"
    shutil.rmtree(deck, ignore_errors=True)
    shutil.copytree(CASES_DIR / "slides", deck)
    sys.path[:0] = [str(ROOT / ".claude/skills/design-doc/scripts")]
    import check_doc
    env = {**os.environ, "TOOL_DOCS_ROOT": str(ROOT)}
    with ThreadPoolExecutor(2) as ex:
        a = ex.submit(subprocess.run, [str(ROOT / ".claude/skills/slides/scripts/render_check.sh"), str(deck)],
                      capture_output=True, text=True, env=env)
        b = ex.submit(check_doc.render_mermaid, mermaid_blocks((CASES_DIR / "doc.md").read_text(encoding="utf-8")), out / "doc", "doc")
        r, (figs, errors) = a.result(), b.result()
    if r.returncode or errors:
        raise SystemExit("描画に失敗した:\n" + "\n".join(errors) + "\n" + (r.stderr + r.stdout)[-2000:])
    png = out / "png"
    shutil.rmtree(png, ignore_errors=True)
    png.mkdir(parents=True)
    paths = []
    for c in load_cases():
        src = deck / f"_check/slide-{c['n'] + 1:02d}.png" if c["kind"] == "slide" else figs[c["n"] - 1]   # 表紙が1枚目
        paths.append(shutil.copy(src, png / f"{blind_name(c['id'])}.png"))
    return [Path(p) for p in paths]


def load_pairs() -> list[dict]:
    return load_cases(CASES_DIR / "match_pairs.json")


def match_request(pairs: list[dict]) -> str:
    """照合の依頼。検収（shared/acceptance.py の write_match_request）と同じ形。"""
    return "# 照合の依頼\n\n" + "\n".join(
        f"## {p['id']}（版 {acceptance.match_version(p['takeaway'], p['answer'])}）\n\n"
        f"- 言いたいこと: {p['takeaway']}\n- 読み手の答え: {p['answer']}\n" for p in pairs)


def request(role: str, case: dict, png: Path) -> str:
    """担当に渡す文。"""
    if role == "glance":
        return f"枚の名前: slide-01\n版: 00000000\nPNG: {png}"
    raise ValueError(role)


def call(system: str, prompt: str, model: str, folder: Path, tools: str) -> dict:
    """新しい会話で1回呼ぶ。設定・スキル・MCP は読まない。"""
    cmd = ["claude", "-p", prompt, "--model", model, "--system-prompt", system, "--tools", tools, "--allowedTools", tools,
           "--add-dir", str(folder), "--setting-sources", "", "--strict-mcp-config", "--no-session-persistence",
           "--output-format", "json"]
    r = subprocess.run(cmd, cwd=folder, capture_output=True, text=True, timeout=180, stdin=subprocess.DEVNULL)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {"is_error": True, "result": (r.stderr + r.stdout)[-500:]}


def answer_file(out: Path, role: str, case_id: str, rep: int) -> Path:
    return out / "answers" / role / f"{case_id}-{rep}.md"


def run(role: str, out: Path, model: str, reps: int, jobs: int, only: set[str]) -> int:
    if role == "match":
        folder = out / "match"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "match.md").write_text(match_request(load_pairs()), encoding="utf-8")
        todo = [("all", f"照合の依頼: {folder / 'match.md'}", folder, i) for i in range(1, reps + 1)]
    elif role == "design":
        todo = [(name, f"依頼: {path}", out, i) for name, path in design_requests(out).items() for i in range(1, reps + 1)]
    elif role == "facts":
        todo = [(name, f"依頼: {path}", out, i) for name, path in facts_requests(out).items() for i in range(1, reps + 1)]
    else:
        png = out / "png"
        todo = [(c["id"], request(role, c, png / f"{blind_name(c['id'])}.png"), png, i)
                for c in load_cases() if not only or c["id"] in only for i in range(1, reps + 1)]
    if len(todo) > MAX_CALLS:
        raise SystemExit(f"呼び出しが {len(todo)} 回になる（上限 {MAX_CALLS} 回）。--reps か --only で減らす")
    system = agent_prompt(ROLES[role])

    def one(job: tuple[str, str, Path, int]) -> bool:
        key, prompt, folder, i = job
        d = call(system, prompt, model, folder, "Read")
        f = answer_file(out, role, key, i)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(str(d.get("result", "")).strip() + "\n", encoding="utf-8")
        return not d.get("is_error")

    with ThreadPoolExecutor(jobs) as ex:
        ok = list(ex.map(one, todo))
    print(f"{role}: {sum(ok)}/{len(ok)} 回の答えを {out / 'answers' / role} に保存した（モデルの別名 {model}）")
    return 0 if all(ok) else 1


def field(text: str, name: str) -> str:
    m = re.search(rf"^\W*{re.escape(name)}\s*[:：]\s*(.+?)\s*$", text, re.M)
    return m.group(1).strip("* ") if m else ""


def facts_requests(out: Path) -> dict[str, Path]:
    """見本の文書ごとに、実際の検査（--facts）と同じ形の依頼を書く。{返事の名前: 依頼のファイル}"""
    sys.path[:0] = [str(ROOT / ".claude/skills/design-doc/scripts"), str(ROOT / ".claude/skills/slides/scripts")]
    import check_doc
    import lint_slides
    work = out / "facts"
    shutil.rmtree(work, ignore_errors=True)
    shutil.copytree(CASES_DIR / "slides", work / "slides")
    for name in ("doc.md", "facts.md"):
        shutil.copy(CASES_DIR / name, work / name)
        check_doc.facts(work / name)
    lint_slides.facts(lint_slides.parse_deck(work / "slides/index.qmd"))
    return {"slides": work / "slides/_check/standalone/slide-facts.md", "doc": work / "_check/standalone/doc-facts.md",
            "facts": work / "_check/standalone/facts-facts.md"}


def design_requests(out: Path) -> dict[str, Path]:
    """実際の検査（--design）と同じ形の依頼。画像は render で作ったものを使う。"""
    sys.path[:0] = [str(ROOT / ".claude/skills/design-doc/scripts"), str(ROOT / ".claude/skills/slides/scripts")]
    import check_doc
    import lint_slides
    work = out / "design"
    shutil.rmtree(work, ignore_errors=True)
    shutil.copytree(CASES_DIR / "slides", work / "slides")
    (work / "_check").mkdir()
    (work / "slides/_check").mkdir()
    shutil.copy(CASES_DIR / "doc.md", work / "doc.md")
    for c in load_cases():
        dst = f"slides/_check/slide-{c['n'] + 1:02d}.png" if c["kind"] == "slide" else f"_check/doc-fig-{c['n']:02d}.png"
        shutil.copy(out / "png" / f"{blind_name(c['id'])}.png", work / dst)
    check_doc.design(work / "doc.md")
    lint_slides.design(lint_slides.parse_deck(work / "slides/index.qmd"))
    return {"slides": work / "slides/_check/standalone/slide-design.md", "doc": work / "_check/standalone/doc-design.md"}


def show_design(out: Path) -> None:
    import figure_design
    for i in sorted({f.stem.rsplit("-", 1)[1] for f in (out / "answers/design").glob("*.md")}):
        got = {k[0]: v for f in (out / "answers/design").glob(f"*-{i}.md") for k, v in figure_design.read_replies(f).items()}
        print(f"{i}回目")
        for c in load_cases():
            r = got.get(f"slide-{c['n']:02d}" if c["kind"] == "slide" else f"doc-fig-{c['n']:02d}")
            said = [f"{figure_design.ITEMS[k][0]}（{why}）" for k, (word, why) in (r or {}).items() if word == "いいえ"]
            print(f"   {c['id']} 期待 {c['expect']['design'] or 'なし'}／いいえ: {'・'.join(said) if r else '返事なし'}")


def show_facts(out: Path) -> None:
    import figure_facts
    cases = load_cases(CASES_DIR / "facts_cases.json")
    reps = sorted({f.stem.rsplit("-", 1)[1] for f in (out / "answers/facts").glob("*.md")})
    for i in reps:
        got = {k[0]: v for f in (out / "answers/facts").glob(f"*-{i}.md") for k, v in figure_facts.read_replies(f).items()}
        missed = [c["id"] for c in cases if c["expect"] == "NG" and got.get(c["id"], ("",))[0] != "NG"]
        dropped = [c["id"] for c in cases if c["expect"] == "OK" and got.get(c["id"], ("",))[0] != "OK"]
        print(f"{i}回目: 合わない図の見逃し {len(missed)} {missed}／合う図を落とした数 {len(dropped)} {dropped}")
        for c in cases:
            print(f"   {c['id']} 期待 {c['expect']}（{c['why'] or '合う'}）返事 {'｜'.join(got.get(c['id'], ('なし', '')))}")


def show_match(out: Path) -> None:
    pairs = load_pairs()
    for f in sorted((out / "answers/match").glob("all-*.md")):
        got = acceptance.read_matches(f)
        n = 0
        for p in pairs:
            word, why = got.get((p["id"], acceptance.match_version(p["takeaway"], p["answer"])), ("返事なし", ""))
            n += word == p["expect"]
            if word != p["expect"]:
                print(f"  {p['id']} 期待 {p['expect']}／返事 {word}（{why}）「{p['takeaway']}」と「{p['answer']}」")
        print(f"{f.stem}: {len(pairs)}組のうち{n}組が期待どおり")


def show(role: str, out: Path) -> None:
    if role != "glance":
        return {"match": show_match, "facts": show_facts, "design": show_design}[role](out)
    for c in load_cases():
        want = {True: "通る", False: "通らない", None: "どちらもあり得る"}[c["expect"]["match"]]
        print(f"\n{c['id']}（{c['defect']}）言いたいこと「{c['takeaway']}」期待: {want}")
        for f in sorted((out / "answers" / role).glob(f"{c['id']}-*.md")):
            t = f.read_text(encoding="utf-8")
            print(f"  {f.stem[-1]}: {field(t, 'この枚が言っていること')}／読めない所: {field(t, '読めない所')}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["render", "run", "show"])
    ap.add_argument("--role", choices=sorted(ROLES), default="glance")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--model", default="opus", help="claude の CLI のモデルの別名")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--only", default="", help="見本の名前をカンマで区切る（s3,m2）")
    a = ap.parse_args()
    out = a.out.expanduser().resolve()
    if a.command == "render":
        for p in render(out):
            print(p)
        return 0
    if a.command == "run":
        if a.role in ("glance", "design") and not (out / "png").is_dir():
            raise SystemExit("先に render で画像を作る")
        return run(a.role, out, a.model, a.reps, a.jobs, {x for x in a.only.split(",") if x})
    show(a.role, out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
