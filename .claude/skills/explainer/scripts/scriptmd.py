"""scriptmd.py — 解説動画の台本（videos/<id>/script.md）を読む。標準ライブラリのみ。

形（references/script_format.md）:

    ---
    audience: …                    # 前段の項目（shared/brief.py）
    status: ghost | approved
    ---

    ## flow：判断の順番 {hold=1.6}    # 場面の id：段の名前。hold＝話し終えてから図を見せる秒
    問い: どの順で確認するか           # 骨子（承認を取る所）
    形: 流れ
    一言: 有意か→1割以上か→コストの順に止まる
    目が行く所: いま話している問いの箱

    - s2: まず[クリック率]{flow_q1}の差が有意か。   # 文の id：話す文。[語]{合図} は語を言い始める時刻
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

HEADING_RE = re.compile(r"^##\s+([A-Za-z][\w-]*)\s*[：:]\s*(.*?)\s*(?:\{([^}]*)\})?\s*$")
FIELD_RE = re.compile(r"^(問い|形|一言|目が行く所)\s*[:：]\s*(.*?)\s*$")
SENTENCE_RE = re.compile(r"^\s*[-*]\s+([A-Za-z][\w]*)\s*[:：]\s*(.+?)\s*$")
CUE_RE = re.compile(r"\[([^\]\[]+)\]\{([A-Za-z][\w]*)\}")
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
FIELDS = ("問い", "形", "一言", "目が行く所")


@dataclass
class Cue:
    name: str
    word: str
    offset: int          # 話す文の中で語が始まる位置（文字）


@dataclass
class Sentence:
    id: str
    text: str            # 話す文（合図の印を外したもの）
    raw: str
    line: int
    cues: list[Cue] = field(default_factory=list)


@dataclass
class Scene:
    id: str
    label: str
    line: int
    hold: float = 0.0
    attrs: str = ""
    fields: dict[str, tuple[int, str]] = field(default_factory=dict)
    sentences: list[Sentence] = field(default_factory=list)
    stray: list[tuple[int, str]] = field(default_factory=list)   # 骨子でも文でもない行


@dataclass
class Script:
    path: Path
    front: dict[str, tuple[int, str]]
    scenes: list[Scene]
    lines: list[str]
    text: str = ""

    @property
    def status(self) -> str:
        return self.front.get("status", (0, ""))[1]


def parse_sentence(sid: str, raw: str, line: int) -> Sentence:
    cues, out, pos = [], [], 0
    for m in CUE_RE.finditer(raw):
        out.append(raw[pos:m.start()])
        offset = sum(len(x) for x in out)
        cues.append(Cue(m.group(2), m.group(1), offset))
        out.append(m.group(1))
        pos = m.end()
    out.append(raw[pos:])
    return Sentence(sid, "".join(out), raw, line, cues)


def parse(path: Path, text: str | None = None) -> Script:
    path = Path(path)
    text = path.read_text(encoding="utf-8") if text is None else text
    lines = text.splitlines()
    front: dict[str, tuple[int, str]] = {}
    i = 0
    if lines and lines[0].strip() == "---":
        for j in range(1, len(lines)):
            if lines[j].strip() in ("---", "..."):
                i = j + 1
                break
            m = re.match(r"^\s*([\w-]+)\s*:\s*(.*?)\s*$", lines[j])
            if m:
                v = m.group(2)
                if not v.startswith(("\"", "'")):
                    v = re.sub(r"\s+#.*$", "", v)
                front[m.group(1)] = (j + 1, v.strip().strip("\"'"))
    body = COMMENT_RE.sub(lambda m: "\n" * m.group(0).count("\n"), "\n".join(lines[i:]))
    scenes: list[Scene] = []
    for k, raw in enumerate(body.split("\n")):
        ln = i + k + 1
        if not raw.strip():
            continue
        m = HEADING_RE.match(raw)
        if m:
            attrs = m.group(3) or ""
            hm = re.search(r"\bhold\s*=\s*([\d.]+)", attrs)
            scenes.append(Scene(m.group(1), m.group(2), ln, float(hm.group(1)) if hm else 0.0, attrs))
            continue
        if not scenes:
            continue
        sc = scenes[-1]
        m = FIELD_RE.match(raw)
        if m:
            sc.fields[m.group(1)] = (ln, m.group(2))
            continue
        m = SENTENCE_RE.match(raw)
        if m:
            sc.sentences.append(parse_sentence(m.group(1), m.group(2), ln))
            continue
        sc.stray.append((ln, raw.strip()))
    return Script(path, front, scenes, lines, text)


def narration(script: Script) -> dict:
    """tts.py が読む形（場面・文・合図）。合図は 名前 → (文の id, 文の中の位置, 語)。"""
    cues = {}
    for sc in script.scenes:
        for s in sc.sentences:
            for c in s.cues:
                cues[c.name] = (s.id, c.offset, c.word)
    return {
        "voice": script.front.get("voice", (0, "ja-JP-NanamiNeural"))[1],
        "scenes": [{"id": sc.id, "hold": sc.hold, "sentences": [{"id": s.id, "text": s.text} for s in sc.sentences]}
                   for sc in script.scenes],
        "cues": cues,
    }
