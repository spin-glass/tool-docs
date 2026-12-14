// 新しい動画のフォルダを雛形（_template）から作り、一覧に足す。
//   npm run new -- <yyyy-mm-dd-name>        videos/ の中に作り、src/videos.ts に足す（公開してよい動画）
//   npm run new -- <外のパス>/<yyyy-mm-dd-name>  リポジトリの外に作り、local.gen.ts に足す（仕事の動画など。npm run link と同じ）
import { cpSync, existsSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const videos = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const arg = process.argv[2] || "";
const outside = arg.includes("/");
const id = path.basename(arg);
if (!/^\d{4}-\d{2}-\d{2}-[a-z0-9-]+$/.test(id)) {
  console.error("使い方: npm run new -- <yyyy-mm-dd-name> か <外のパス>/<yyyy-mm-dd-name>（英小文字・数字・-）");
  process.exit(2);
}
const dir = outside ? path.resolve(arg) : path.join(videos, id);
if (existsSync(dir)) {
  console.error(`もうある: ${dir}`);
  process.exit(2);
}
cpSync(path.join(videos, "_template"), dir, { recursive: true });
const index = path.join(dir, "index.tsx");
writeFileSync(index, readFileSync(index, "utf8").replace('id: "_template"', `id: "${id}"`));
if (outside) {
  const { link } = await import("./link.mjs");
  try {
    link(dir);
  } catch (e) {
    console.error(e.message);
    process.exit(2);
  }
  console.log(`${dir} を作り、local.gen.ts に足した（git に入れない）。次は script.md の前段と骨子を書く（explainer スキル）`);
} else {
  const name = "v_" + id.replace(/-/g, "_");
  const reg = path.join(videos, "src/videos.ts");
  let src = readFileSync(reg, "utf8");
  src = src.replace(/\n\nexport const VIDEOS/, `\nimport ${name} from "../${id}";\n\nexport const VIDEOS`);
  src = src.replace(/\n  \.\.\.LOCAL,\n\];\s*$/, `\n  ${name},\n  ...LOCAL,\n];\n`);
  writeFileSync(reg, src);
  console.log(`videos/${id}/ を作り、src/videos.ts に足した。次は ${id}/script.md の前段と骨子を書く（explainer スキル）`);
}
