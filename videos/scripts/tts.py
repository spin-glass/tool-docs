"""台本（narration.json）から、文ごとの音声と語の時刻を作り、1本の音声と timeline.json にまとめる。

使い方（videos/ で）: npm run tts -- <動画のフォルダ名>
  = uv run --no-project --with edge-tts python -I scripts/tts.py <動画のフォルダ>
- 出力: <フォルダ>/timeline.json（語の時刻。小さいのでコミットする）、public/<フォルダ名>/narration.wav（git に入れない）
- 声は Edge（ja-JP-NanamiNeural）。文ごとに <フォルダ>/cache/ へ保存し、文が変わらなければ作り直さない。
- 語の時刻は Edge の WordBoundary（100ns 単位）。cues は「文の id と、その文の中の語」で、語を言い始める時刻（秒）に変える。
"""
import asyncio
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import edge_tts

if len(sys.argv) != 2:
    sys.exit("使い方: npm run tts -- <動画のフォルダ名>")
VIDEOS = Path(__file__).resolve().parent.parent
ROOT = Path(sys.argv[1])
if not ROOT.is_absolute() and not ROOT.exists():
    ROOT = VIDEOS / ROOT
ROOT = ROOT.resolve()
SCRIPT = json.loads((ROOT / "narration.json").read_text())
CACHE = ROOT / "cache"
PUBLIC = VIDEOS / "public" / ROOT.name
CACHE.mkdir(exist_ok=True)
PUBLIC.mkdir(parents=True, exist_ok=True)

GAP_SENTENCE = 0.35  # 文と文のあいだ
GAP_SCENE = 0.7      # 場面と場面のあいだ
LEAD = 0.4           # 最初の無音


async def synth(text: str, voice: str) -> tuple[Path, list]:
    key = hashlib.sha256(f"{voice}|{text}".encode()).hexdigest()[:16]
    mp3, js = CACHE / f"{key}.mp3", CACHE / f"{key}.json"
    if mp3.exists() and js.exists():
        return mp3, json.loads(js.read_text())
    words = []
    com = edge_tts.Communicate(text, voice, boundary="WordBoundary")
    with mp3.open("wb") as f:
        async for chunk in com.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append({"t": chunk["offset"] / 1e7, "d": chunk["duration"] / 1e7, "w": chunk["text"]})
    js.write_text(json.dumps(words, ensure_ascii=False))
    return mp3, words


def duration(p: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                         capture_output=True, text=True, check=True).stdout
    return float(out)


def word_time(text: str, words: list, target: str) -> float:
    """文 text の中で target が始まる位置を、その位置を含む語の開始時刻に変える。"""
    idx = text.index(target)
    pos = 0
    for w in words:
        j = text.find(w["w"], pos)
        if j < 0:
            continue
        if j <= idx < j + len(w["w"]) or j > idx:
            return w["t"]
        pos = j + len(w["w"])
    raise ValueError(f"語が見つからない: {target} in {text}")


async def main():
    voice = SCRIPT["voice"]
    t = LEAD
    timeline = {"fps": 30, "scenes": [], "sentences": {}, "cues": {}}
    inputs = []  # (path, start)
    for si, scene in enumerate(SCRIPT["scenes"]):
        if si > 0:
            t += GAP_SCENE - GAP_SENTENCE
        s_start = t
        for sent in scene["sentences"]:
            mp3, words = await synth(sent["text"], voice)
            d = duration(mp3)
            speech_end = t + (words[-1]["t"] + words[-1]["d"] if words else d)
            timeline["sentences"][sent["id"]] = {"start": round(t, 3), "end": round(t + d, 3), "speechEnd": round(speech_end, 3),
                                                 "text": sent["text"], "scene": scene["id"], "words": words}
            inputs.append((mp3, t))
            t += d + GAP_SENTENCE
        t += scene.get("hold", 0)  # 話し終えてから図を見せる間
        timeline["scenes"].append({"id": scene["id"], "start": round(s_start, 3), "end": round(t - GAP_SENTENCE, 3)})
    total = t + 0.8
    timeline["duration"] = round(total, 3)
    for name, (sid, target) in SCRIPT["cues"].items():
        s = timeline["sentences"][sid]
        timeline["cues"][name] = round(s["start"] + word_time(s["text"], s["words"], target), 3)
    # 音声を1本に（各文を開始時刻へ置いて重ねる）
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for p, _ in inputs:
        cmd += ["-i", str(p)]
    parts = [f"[{i}:a]adelay={int(st * 1000)}|{int(st * 1000)}[a{i}]" for i, (_, st) in enumerate(inputs)]
    mix = "".join(f"[a{i}]" for i in range(len(inputs)))
    cmd += ["-filter_complex", ";".join(parts) + f";{mix}amix=inputs={len(inputs)}:normalize=0,apad=whole_dur={total}[out]",
            "-map", "[out]", "-ar", "48000", "-ac", "2", str(PUBLIC / "narration.wav")]
    subprocess.run(cmd, check=True)
    (ROOT / "timeline.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=1) + "\n")
    print(f"{len(inputs)} 文, {total:.1f} 秒")
    for k, v in timeline["cues"].items():
        print(f"  {k}: {v}")


asyncio.run(main())
