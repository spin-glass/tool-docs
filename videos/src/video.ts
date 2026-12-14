import React from "react";
import type { Timeline } from "./parts";

export type Video = { id: string; timeline: Timeline; component: React.FC };

/** 動画のフォルダの index.tsx が書く1件。id はフォルダ名と同じにする（tests/test_videos.py が見る）。 */
export const defineVideo = (v: Video): Video => v;
