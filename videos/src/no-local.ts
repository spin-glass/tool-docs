import type { Video } from "./video";

// リポジトリの外の動画が無いとき（local.gen.ts が無いとき）の空の一覧。webpack-override.mjs と tsconfig.json の paths が選ぶ。
export const LOCAL: Video[] = [];
