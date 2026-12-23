"""解説動画（videos/、Remotion）の土台を確かめる。

- 色: videos/src/brand.json が _brand.yml（brand.py）と同じか（手で写さない）
- 登録: 動画のフォルダが src/videos.ts に並び、index.tsx の id がフォルダ名と同じか
- timeline.json: 合図・文・場面の時刻が動画の長さの中にあるか
- 型の検査（tsc）と見本の1コマの描画: videos/node_modules があるときだけ（無ければ飛ばし、理由を出す）

    .venv/bin/python -m unittest tests.test_videos -v
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VIDEOS = ROOT / "videos"
sys.path.insert(0, str(ROOT / ".claude/skills/slides/scripts"))
import brand  # noqa: E402

FOLDER = re.compile(r"^\d{4}-\d{2}-\d{2}-[a-z0-9-]+$")
HAS_NODE = (VIDEOS / "node_modules" / "remotion").is_dir() and shutil.which("node") is not None
SKIP_NODE = "videos/node_modules が無いので型の検査と1コマの描画を飛ばす（cd videos && npm ci）"


def video_dirs() -> list[Path]:
    return sorted(d for d in VIDEOS.iterdir() if d.is_dir() and FOLDER.match(d.name))


class BrandJson(unittest.TestCase):
    def test_same_as_brand_yml(self):
        got = json.loads((VIDEOS / "src/brand.json").read_text(encoding="utf-8"))
        self.assertEqual(got, brand.palette(), "_brand.yml を変えたら videos で npm run brand")

    def test_font_is_shared_with_slides(self):
        # 動画の書体はスライドと同じ取得口（brand.py --font）から置く
        self.assertIn("brand.py --font", (VIDEOS / "scripts/font.sh").read_text(encoding="utf-8"))


class Registry(unittest.TestCase):
    def test_every_folder_is_registered(self):
        reg = (VIDEOS / "src/videos.ts").read_text(encoding="utf-8")
        dirs = video_dirs()
        self.assertTrue(dirs, "見本の動画のフォルダが無い")
        for d in dirs:
            with self.subTest(d.name):
                self.assertIn(f'"../{d.name}"', reg, f"src/videos.ts に {d.name} を足す")
                index = (d / "index.tsx").read_text(encoding="utf-8")
                self.assertIn(f'id: "{d.name}"', index, "id はフォルダ名と同じにする")

    def test_pinned_versions(self):
        pkg = json.loads((VIDEOS / "package.json").read_text(encoding="utf-8"))
        deps = {**pkg["dependencies"], **pkg.get("devDependencies", {})}
        for name, ver in deps.items():
            with self.subTest(name):
                self.assertRegex(ver, r"^\d+\.\d+\.\d+$", "版は固定する（^ や ~ を付けない）")
        remotion = {v for k, v in deps.items() if k == "remotion" or k.startswith("@remotion/")}
        self.assertEqual(len(remotion), 1, f"remotion と @remotion/* は同じ版にそろえる: {remotion}")

    def test_generated_media_is_ignored(self):
        name = video_dirs()[0].name
        paths = ["videos/public/x/narration.wav", "videos/node_modules", f"videos/{name}/cache/a.mp3", f"videos/{name}/out/a.mp4",
                 f"videos/{name}/_check/scene-01.png", "videos/local.gen.ts"]
        out = subprocess.run(["git", "check-ignore", *paths], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(sorted(out.stdout.split()), sorted(paths), "声・mp4・node_modules は git に入れない（.gitignore）")


class Timelines(unittest.TestCase):
    def test_times_inside_duration(self):
        for d in video_dirs():
            with self.subTest(d.name):
                tl = json.loads((d / "timeline.json").read_text(encoding="utf-8"))
                dur = tl["duration"]
                self.assertGreater(dur, 0)
                starts = [s["start"] for s in tl["scenes"]]
                self.assertEqual(starts, sorted(starts), "場面は時刻の順")
                for s in tl["scenes"]:
                    self.assertLessEqual(s["start"], s["end"])
                    self.assertLessEqual(s["end"], dur)
                for k, s in tl["sentences"].items():
                    self.assertLessEqual(s["end"], dur, k)
                    self.assertIn(s["scene"], {x["id"] for x in tl["scenes"]}, k)
                for k, t in tl["cues"].items():
                    self.assertTrue(0 <= t <= dur, f"合図 {k} が動画の外: {t}")


class Aliases(unittest.TestCase):
    def test_scenes_read_parts_by_alias(self):
        # リポジトリの外の動画と同じ書き方にする（外のフォルダから ../src は引けない）
        for d in [*video_dirs(), VIDEOS / "_template"]:
            for f in d.glob("*.tsx"):
                text = f.read_text(encoding="utf-8")
                self.assertNotIn("../src/", text, f)
        reg = (VIDEOS / "src/videos.ts").read_text(encoding="utf-8")
        self.assertIn('from "@local-videos"', reg)
        self.assertIn("...LOCAL,", reg)


@unittest.skipUnless(HAS_NODE, SKIP_NODE)
class Outside(unittest.TestCase):
    """リポジトリの外の動画（npm run new -- <外のパス>）。手元に local.gen.ts があれば触らずに飛ばす。"""

    def test_outside_folder(self):
        local = VIDEOS / "local.gen.ts"
        if local.exists():
            self.skipTest("videos/local.gen.ts がある（手元の外の動画の一覧を書き換えない）")
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "2026-12-31-outside-test"
            try:
                out = subprocess.run(["node", "scripts/new.mjs", str(dst)], cwd=VIDEOS, capture_output=True, text=True, timeout=60)
                self.assertEqual(out.returncode, 0, out.stderr)
                self.assertTrue(local.exists())
                self.assertIn(f'"{dst.resolve()}"', local.read_text(encoding="utf-8"))   # リンクをたどった本当のパス
                self.assertFalse((dst / "node_modules").exists())
                for f in dst.glob("*.tsx"):                     # 改名前に作った動画（別名が @tool-slides/…）も動く
                    text = f.read_text(encoding="utf-8")
                    self.assertIn("@tool-docs/", text)
                    f.write_text(text.replace("@tool-docs/", "@tool-slides/"), encoding="utf-8")
                out = subprocess.run(["npx", "tsc", "--noEmit"], cwd=VIDEOS, capture_output=True, text=True, timeout=300)
                self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
                subprocess.run(["sh", "scripts/font.sh"], cwd=VIDEOS, check=True, capture_output=True, timeout=300)
                out = subprocess.run(["node", "scripts/stills.mjs", dst.name, tmp, "a=5"], cwd=VIDEOS,
                                     capture_output=True, text=True, timeout=600)
                self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
                self.assertTrue((Path(tmp) / "a.png").is_file())
                bad = subprocess.run(["node", "scripts/link.mjs", str(VIDEOS / video_dirs()[0].name)], cwd=VIDEOS,
                                     capture_output=True, text=True)
                self.assertNotEqual(bad.returncode, 0)          # videos/ の中の動画は link しない
            finally:
                subprocess.run(["node", "scripts/link.mjs", "--remove", str(dst)], cwd=VIDEOS, capture_output=True)
            self.assertFalse(local.exists())                    # 最後の1本を外したら一覧ごと消す


@unittest.skipUnless(HAS_NODE, SKIP_NODE)
class Render(unittest.TestCase):
    def test_typecheck(self):
        # 合図・文の名前を台本に無いものにすると、ここで止まる（makeTimeline の型）
        out = subprocess.run(["npx", "tsc", "--noEmit"], cwd=VIDEOS, capture_output=True, text=True, timeout=300)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)

    def test_sample_still(self):
        d = video_dirs()[0]
        tl = json.loads((d / "timeline.json").read_text(encoding="utf-8"))
        sec = tl["scenes"][1]["end"]          # 2つ目の場面の終わり（箱と線が出そろったところ）
        subprocess.run(["sh", "scripts/font.sh"], cwd=VIDEOS, check=True, capture_output=True, timeout=300)
        with tempfile.TemporaryDirectory() as tmp:
            out = subprocess.run(["node", "scripts/stills.mjs", d.name, tmp, f"still={sec}"], cwd=VIDEOS,
                                 capture_output=True, text=True, timeout=600)
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            from PIL import Image
            im = Image.open(Path(tmp) / "still.png").convert("RGB")
            self.assertEqual(im.size, (1920, 1080))
            colors = im.resize((192, 108)).getcolors(192 * 108)
            self.assertGreater(len(colors), 20, "白一色のコマ（場面か書体が描けていない）")
            blue = brand.color("blue").lstrip("#")
            rgb = tuple(int(blue[i:i + 2], 16) for i in (0, 2, 4))
            self.assertTrue(any(c == rgb for _, c in colors), "_brand.yml の青が使われていない")


if __name__ == "__main__":
    unittest.main()
