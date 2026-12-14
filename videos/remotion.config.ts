import { Config } from "@remotion/cli/config";
import { webpackOverride } from "./webpack-override.mjs";

// 共通の部品の別名と、リポジトリの外の動画（npm run link）を読む設定（webpack-override.mjs）
Config.overrideWebpackConfig(webpackOverride);
