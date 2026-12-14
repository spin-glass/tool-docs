"""声を文ごとに切って聞き取り（Whisper）、台本の文と比べる。英字・記号・小数・読み方の分かれる語の読み違いを探す。

使い方: uv run -q --no-project --python 3.12 --with mlx-whisper==0.4.3 python -I asr.py <動画のフォルダ> [モデル]
  モデルの既定は mlx-community/whisper-large-v3-turbo（Apple Silicon の mlx。初回は約1.6GB を取ってくる）
出力: <フォルダ>/_check/asr.md（文ごとに 台本／聞き取り／一致の度合い／違う所）と asr.json
違う所は「読み違い」か「聞き取りの表記の違い（粗利→あらり、1割→一割）」かを人か Claude が見て決める。止めはしない。
"""
import difflib
import json
import re
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

VIDEOS = Path(__file__).resolve().parents[4] / "videos"
PUNCT = re.compile(r"[\s、。，．,.!?！？「」『』（）()・…:：;；\"'“”‘’ー-]")
LOOK = 0.9   # これより低い文を「見る」にする


def norm(s: str) -> str:
    return PUNCT.sub("", unicodedata.normalize("NFKC", s)).lower()


def diffs(a: str, b: str) -> list[str]:
    sm = difflib.SequenceMatcher(None, a, b)
    return [f"{a[i1:i2] or '∅'}→{b[j1:j2] or '∅'}" for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal"]


def main() -> int:
    import mlx_whisper   # uv run --with mlx-whisper で入る（Apple Silicon）
    root = Path(sys.argv[1]).resolve()
    model = sys.argv[2] if len(sys.argv) > 2 else "mlx-community/whisper-large-v3-turbo"
    wav = VIDEOS / "public" / root.name / "narration.wav"
    if not wav.is_file():
        sys.exit(f"声が無い: {wav}（npm run tts -- {root.name}）")
    tl = json.loads((root / "timeline.json").read_text(encoding="utf-8"))
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for sid, s in tl["sentences"].items():
            clip = Path(tmp) / f"{sid}.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(max(0.0, s["start"] - 0.05)), "-to", str(s["end"] + 0.1),
                            "-i", str(wav), "-ar", "16000", "-ac", "1", str(clip)], check=True)
            res = mlx_whisper.transcribe(str(clip), path_or_hf_repo=model, language="ja",
                                         condition_on_previous_text=False, verbose=None)
            heard = "".join(seg["text"] for seg in res["segments"]).strip()
            a, b = norm(s["text"]), norm(heard)
            ratio = difflib.SequenceMatcher(None, a, b).ratio() if a or b else 1.0
            rows.append({"id": sid, "scene": s["scene"], "script": s["text"], "heard": heard, "ratio": round(ratio, 3),
                         "diffs": diffs(a, b)})
    out = root / "_check"
    out.mkdir(exist_ok=True)
    (out / "asr.json").write_text(json.dumps({"model": model, "sentences": rows}, ensure_ascii=False, indent=1) + "\n",
                                  encoding="utf-8")
    look = [r for r in rows if r["ratio"] < LOOK]
    md = [f"# 聞き取り（{model}）", "",
          f"{len(rows)}文のうち、台本と違う所のある文 {sum(bool(r['diffs']) for r in rows)}、一致の度合いが {LOOK} 未満の文 {len(look)}。",
          "違う所は、読み違いか、聞き取りの表記の違い（粗利→あらり、1割→一割）かを見て決める。読み違いなら文を言い換えて npm run tts。", "",
          "| 文 | 場面 | 一致 | 台本 | 聞き取り | 違う所 |", "|---|---|---|---|---|---|"]
    for r in rows:
        mark = "**見る** " if r["ratio"] < LOOK else ""
        md.append(f"| {r['id']} | {r['scene']} | {mark}{r['ratio']} | {r['script']} | {r['heard']} | {'、'.join(r['diffs'][:6])} |")
    (out / "asr.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"聞き取り: {len(rows)}文、一致の度合いが {LOOK} 未満 {len(look)}文 → {out / 'asr.md'}")
    for r in look:
        print(f"  {r['id']}: 台本「{r['script']}」／聞き取り「{r['heard']}」（{'、'.join(r['diffs'][:4])}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
