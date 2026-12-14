import React from "react";
import { Composition } from "remotion";
import { VIDEOS } from "./videos";

// 1本＝1フォルダ。videos.ts に並べた動画を、フォルダ名と同じ id で登録する（1920×1080）。
export const Root: React.FC = () => (
  <>
    {VIDEOS.map((v) => (
      <Composition
        key={v.id}
        id={v.id}
        component={v.component}
        durationInFrames={Math.ceil(v.timeline.duration * v.timeline.fps)}
        fps={v.timeline.fps}
        width={1920}
        height={1080}
      />
    ))}
  </>
);
