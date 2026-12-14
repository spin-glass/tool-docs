// 1本の動画から、指定した時刻のコマを PNG にする（1回だけ束ねて何枚も撮る）。
//   node scripts/stills.mjs <動画のフォルダ名> <出力フォルダ> <名前>=<秒> [<名前>=<秒> ...]
// 例: node scripts/stills.mjs 2026-12-14-model-switch /tmp/x flow=28.4 rank=39.4 → /tmp/x/flow.png ...
// 声が無くても撮れる（VideoFrame は声が無いと音なしで描く）。
import { bundle } from "@remotion/bundler";
import { renderStill, selectComposition } from "@remotion/renderer";
import { mkdirSync } from "node:fs";
import { webpackOverride } from "../webpack-override.mjs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const videos = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const [id, outDir, ...pairs] = process.argv.slice(2);
if (!id || !outDir || pairs.length === 0) {
  console.error("使い方: node scripts/stills.mjs <動画のフォルダ名> <出力フォルダ> <名前>=<秒> ...");
  process.exit(2);
}
const shots = pairs.map((p) => {
  const i = p.lastIndexOf("=");
  const sec = Number(p.slice(i + 1));
  if (i <= 0 || !Number.isFinite(sec)) {
    console.error(`<名前>=<秒> の形でない: ${p}`);
    process.exit(2);
  }
  return { name: p.slice(0, i), sec };
});
mkdirSync(outDir, { recursive: true });
const serveUrl = await bundle({ entryPoint: path.join(videos, "src/index.ts"), rootDir: videos, publicDir: path.join(videos, "public"), webpackOverride });
const composition = await selectComposition({ serveUrl, id: path.basename(id) });
for (const s of shots) {
  const frame = Math.min(composition.durationInFrames - 1, Math.max(0, Math.round(s.sec * composition.fps)));
  const output = path.join(outDir, `${s.name}.png`);
  await renderStill({ composition, serveUrl, output, frame });
  console.log(`${output}\t${s.sec}s\tframe ${frame}`);
}
