import type { Video } from "./video";
// 動画の一覧。1本＝1フォルダで、フォルダ名を id にする。`npm run new -- <yyyy-mm-dd-name>` が雛形を写してここに足す。
// tests/test_videos.py が漏れを見る。
import v_2026_12_14_model_switch from "../2026-12-14-model-switch";

export const VIDEOS: Video[] = [
  v_2026_12_14_model_switch,
];
