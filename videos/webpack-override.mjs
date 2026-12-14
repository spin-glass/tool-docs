// Remotion の webpack の設定に足すもの（remotion.config.ts と scripts/stills.mjs が使う）。
// - 共通の部品と動画の型を別名で読む：@tool-slides/parts → src/parts、@tool-slides/video → src/video.ts
// - リポジトリの外の動画（npm run link）の一覧：@local-videos → local.gen.ts（無ければ src/no-local.ts の空の一覧）
// - 外のフォルダからも react・remotion をこの node_modules で引く（外のフォルダに node_modules を置かない）
import { existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

// remotion.config.ts から読まれると CommonJS に束ねられて import.meta.url が無いので、そのときは今のフォルダ（npm run は videos/ で動く）
export const VIDEOS = typeof import.meta.url === "string" ? path.dirname(fileURLToPath(import.meta.url)) : process.cwd();
export const LOCAL_FILE = path.join(VIDEOS, "local.gen.ts");

export const webpackOverride = (c) => ({
  ...c,
  resolve: {
    ...c.resolve,
    modules: [path.join(VIDEOS, "node_modules"), ...(c.resolve?.modules ?? ["node_modules"])],
    alias: {
      ...(c.resolve?.alias ?? {}),
      "@tool-slides/parts": path.join(VIDEOS, "src/parts/index.ts"),
      "@tool-slides/video": path.join(VIDEOS, "src/video.ts"),
      "@local-videos": existsSync(LOCAL_FILE) ? LOCAL_FILE : path.join(VIDEOS, "src/no-local.ts"),
    },
  },
});
