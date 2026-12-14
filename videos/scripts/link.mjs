// リポジトリの外の動画のフォルダ（仕事の動画など、公開リポジトリに入れないもの）を、この Remotion の一覧に足す。
// 一覧は local.gen.ts（git に入れない）。部品・react・remotion はこの videos/ のものを使うので、外のフォルダに node_modules は要らない。
//   npm run link -- <外のフォルダ>            足す（フォルダ名＝id。index.tsx の id と同じにする）
//   npm run link -- --remove <外のフォルダ>   外す
//   npm run link -- --list                    一覧
// 外のフォルダの場面は、部品を `@tool-slides/parts`、型を `@tool-slides/video` から読む（雛形と同じ）。
import { existsSync, readFileSync, realpathSync, unlinkSync, writeFileSync } from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { LOCAL_FILE, VIDEOS } from "../webpack-override.mjs";

const ID_RE = /^\d{4}-\d{2}-\d{2}-[a-z0-9-]+$/;

export const linked = () => {
  if (!existsSync(LOCAL_FILE)) return [];
  return [...readFileSync(LOCAL_FILE, "utf8").matchAll(/^import v\d+ from "(.+)";$/gm)].map((m) => m[1]);
};

const write = (dirs) => {
  if (dirs.length === 0) {
    if (existsSync(LOCAL_FILE)) unlinkSync(LOCAL_FILE);
    return;
  }
  const lines = [
    "// 生成物（npm run link）。リポジトリの外の動画の一覧。git に入れない（.gitignore）。手で直さない",
    'import type { Video } from "@tool-slides/video";',
    ...dirs.map((d, i) => `import v${i} from "${d}";`),   // フォルダの index.tsx
    "",
    `export const LOCAL: Video[] = [${dirs.map((_, i) => `v${i}`).join(", ")}];`,
    "",
  ];
  writeFileSync(LOCAL_FILE, lines.join("\n"));
};

// リンクをたどった本当のパス（/var と /private/var のように、同じフォルダを別の名前で2回足さない）
const real = (p) => (existsSync(p) ? realpathSync(p) : path.resolve(p));

export const link = (arg) => {
  const dir = real(arg);
  const id = path.basename(dir);
  if (!ID_RE.test(id)) throw new Error(`フォルダ名は <yyyy-mm-dd-name>（英小文字・数字・-）: ${id}`);
  if (!existsSync(path.join(dir, "index.tsx"))) throw new Error(`index.tsx が無い: ${dir}（npm run new -- <外のパス> で雛形から作る）`);
  if (dir.startsWith(VIDEOS + path.sep)) throw new Error("videos/ の中の動画は src/videos.ts に並べる（link は外のフォルダだけ）");
  if (existsSync(path.join(VIDEOS, id))) throw new Error(`同じ名前の動画が videos/ にある: ${id}`);
  if (!readFileSync(path.join(dir, "index.tsx"), "utf8").includes(`id: "${id}"`)) throw new Error(`index.tsx の id をフォルダ名 ${id} にする`);
  const dirs = linked().filter((d) => d !== dir && path.basename(d) !== id);
  write([...dirs, dir]);
  return id;
};

const main = () => {
  const [a, b] = process.argv.slice(2);
  try {
    if (a === "--list") {
      const dirs = linked();
      console.log(dirs.length ? dirs.join("\n") : "（外の動画は無い）");
    } else if (a === "--remove" && b) {
      const dir = real(b);
      write(linked().filter((d) => d !== dir && d !== path.resolve(b)));
      console.log(`外した: ${dir}`);
    } else if (a) {
      const id = link(a);
      console.log(`足した: ${real(a)}（id ${id}）。声は videos/public/${id}/、検収は check_video.sh <そのフォルダ>`);
    } else {
      console.error("使い方: npm run link -- <外のフォルダ> | --remove <外のフォルダ> | --list");
      process.exit(2);
    }
  } catch (e) {
    console.error(e.message);
    process.exit(2);
  }
};

if (import.meta.url === pathToFileURL(process.argv[1]).href) main();
