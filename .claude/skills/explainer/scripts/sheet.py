"""コマを並べた一枚絵（名前を左上に）。check_video.sh が合図ごとのコマの一覧 _check/cues.png に使う。

使い方: uv run -q --no-project --with pillow python -I sheet.py <出力.png> <コマ.png> ...
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

COLS, W, H, PAD = 4, 480, 270, 8


def main() -> int:
    out, files = Path(sys.argv[1]), [Path(p) for p in sys.argv[2:] if Path(p).is_file()]
    if not files:
        sys.exit("コマが無い")
    rows = (len(files) + COLS - 1) // COLS
    sheet = Image.new("RGB", (COLS * (W + PAD) + PAD, rows * (H + PAD) + PAD), "#d0d7de")
    draw = ImageDraw.Draw(sheet)
    for i, f in enumerate(files):
        x, y = PAD + (i % COLS) * (W + PAD), PAD + (i // COLS) * (H + PAD)
        sheet.paste(Image.open(f).convert("RGB").resize((W, H)), (x, y))
        draw.rectangle([x, y + H - 18, x + 8 * len(f.stem) + 10, y + H], fill="#111418")   # 左下（左上の段の札を隠さない）
        draw.text((x + 5, y + H - 15), f.stem, fill="#ffffff")
    sheet.save(out)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
