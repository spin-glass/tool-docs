// 新しい動画のフォルダを雛形（_template）から作り、src/videos.ts に足す。
//   npm run new -- <yyyy-mm-dd-name>   例: npm run new -- 2026-12-20-model-monitoring
import { cpSync, existsSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const videos = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const id = process.argv[2];
if (!id || !/^\d{4}-\d{2}-\d{2}-[a-z0-9-]+$/.test(id)) {
  console.error("使い方: npm run new -- <yyyy-mm-dd-name>（英小文字・数字・-）");
  process.exit(2);
}
const dir = path.join(videos, id);
if (existsSync(dir)) {
  console.error(`もうある: videos/${id}`);
  process.exit(2);
}
cpSync(path.join(videos, "_template"), dir, { recursive: true });
const index = path.join(dir, "index.tsx");
writeFileSync(index, readFileSync(index, "utf8").replace('id: "_template"', `id: "${id}"`));
const name = "v_" + id.replace(/-/g, "_");
const reg = path.join(videos, "src/videos.ts");
let src = readFileSync(reg, "utf8");
src = src.replace(/\n\nexport const VIDEOS/, `\nimport ${name} from "../${id}";\n\nexport const VIDEOS`);
src = src.replace(/\n\];\s*$/, `\n  ${name},\n];\n`);
writeFileSync(reg, src);
console.log(`videos/${id}/ を作り、src/videos.ts に足した。次は ${id}/script.md の前段と骨子を書く（explainer スキル）`);
