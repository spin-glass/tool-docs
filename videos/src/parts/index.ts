// 解説動画の共通の部品。名前と考え方はスライドの parts.py（cards・steps・flow・stat・bars・stack）に揃える。
// 画面の決まり（1文1変化、話している所を指す、短い語と大きな数字、問い・現在地・まとめ）は explainer スキルの references にある。
export { C } from "./brand";
export { FONT_FAMILY } from "./font";
export { EASE, lerp, makeTimeline, prog, usePop, useSec } from "./time";
export type { Sentence, SceneSpan, Span, Timeline, Word } from "./time";
export { Scene, Subtitle, VideoFrame, splitLines } from "./frame";
export { Badge, Check, NumDot, Pill, Progress, UserIcon } from "./marks";
export { Arrow, ArrowDefs, Box } from "./flow";
export { BigNumber, HBar, NumberLine } from "./numbers";
