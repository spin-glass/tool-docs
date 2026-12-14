import React from "react";
import { AbsoluteFill } from "remotion";
import { Badge, C, Check, makeTimeline, Pill, Progress, Scene, usePop, useSec, VideoFrame } from "@tool-slides/parts";
import timeline from "./timeline.json";

// 雛形。場面は台本（script.md）の `## <id>：<段の名前>` と同じ id で、話す語の合図 cue("名前") の時刻に画面を変える。
// 画面の決まり（1文1変化、話している所を指す、短い語と大きな数字、問い・現在地・まとめ）は shared/screen_rules.md。
const { tl, cue, sceneSpan } = makeTimeline(timeline);

const Hook: React.FC = () => {
  const pop = usePop();
  const q = pop(cue("hook_q"));
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", top: 300, left: 0, right: 0, textAlign: "center", opacity: q, transform: `scale(${0.85 + 0.15 * q})` }}>
        <div style={{ fontSize: 88, fontWeight: 900, color: C.heading }}>（問い）</div>
      </div>
    </AbsoluteFill>
  );
};

const Recap: React.FC = () => {
  const pop = usePop();
  const p = pop(cue("recap_1"));
  return (
    <AbsoluteFill>
      <Badge n="✓" label="まとめ" />
      <Progress active={1} total={1} />
      <div style={{ position: "absolute", top: 400, left: 0, right: 0, display: "flex", justifyContent: "center", opacity: p }}>
        <Pill size={54} padding="20px 40px">
          <Check size={52} color={C.white} mark={C.blue} />
          （持ち帰る一言）
        </Pill>
      </div>
    </AbsoluteFill>
  );
};

export const Scenes: React.FC = () => {
  const sec = useSec();
  return (
    <VideoFrame tl={tl}>
      <Scene span={sceneSpan("hook")} sec={sec}>
        <Hook />
      </Scene>
      <Scene span={sceneSpan("recap")} sec={sec}>
        <Recap />
      </Scene>
    </VideoFrame>
  );
};
