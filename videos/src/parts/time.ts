import { Easing, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

// timeline.json（tts.py が作る）の形。時刻はすべて秒。
export type Word = { t: number; d: number; w: string };
export type Sentence = { start: number; end: number; speechEnd: number; text: string; scene: string; words: Word[] };
export type SceneSpan = { id: string; start: number; end: number };
export type Timeline = {
  fps: number;
  duration: number;
  scenes: SceneSpan[];
  sentences: Record<string, Sentence>;
  cues: Record<string, number>;
};
export type Span = { start: number; end: number };

export const EASE = Easing.bezier(0.33, 0, 0.2, 1);

/** t0 秒から dur 秒かけて 0→1（前後は 0 と 1 に止める）。 */
export const prog = (sec: number, t0: number, dur = 0.5) =>
  interpolate(sec, [t0, t0 + dur], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: EASE });

export const lerp = (a: number, b: number, p: number) => a + (b - a) * p;

/** いまの位置（秒）。 */
export const useSec = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return frame / fps;
};

/** t0 秒にばねで 0→1（少し行き過ぎて戻る）。出てくる箱・札に使う。 */
export const usePop = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return (t0: number) => spring({ frame: frame - Math.round(t0 * fps), fps, config: { damping: 13, stiffness: 140 } });
};

/**
 * timeline.json から、合図（cue）・文（sent）・場面の表示区間（sceneSpan）を引く関数を作る。
 * 合図と文の名前は JSON の鍵から型になるので、台本に無い名前を書くと型の検査（npm run typecheck）で止まる。
 */
export const makeTimeline = <T extends Timeline>(tl: T) => {
  const cue = (k: keyof T["cues"] & string): number => tl.cues[k];
  const sent = (k: keyof T["sentences"] & string): Sentence => tl.sentences[k];
  /** 場面の表示区間。前後の場面との間の中点で切り替える。 */
  const sceneSpan = (id: string): Span => {
    const i = tl.scenes.findIndex((s) => s.id === id);
    if (i < 0) throw new Error(`timeline に無い場面: ${id}`);
    const s = tl.scenes[i];
    const start = i === 0 ? 0 : (tl.scenes[i - 1].end + s.start) / 2;
    const end = i === tl.scenes.length - 1 ? tl.duration : (s.end + tl.scenes[i + 1].start) / 2;
    return { start, end };
  };
  return { tl, cue, sent, sceneSpan };
};
