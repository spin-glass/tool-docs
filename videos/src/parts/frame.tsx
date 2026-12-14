import React from "react";
import { AbsoluteFill, Audio, getStaticFiles, staticFile, useVideoConfig } from "remotion";
import { C } from "./brand";
import { FONT_FAMILY } from "./font";
import { prog, Span, Timeline, useSec } from "./time";

/**
 * 1本の外枠：白地・書体・声・字幕。声は public/<id>/narration.wav（id は登録した動画の id＝フォルダ名）。
 * 声が無いときは音なしで描く（1コマの確認用。mp4 の書き出しは scripts/render.sh が声の有無を先に見る）。
 */
export const VideoFrame: React.FC<{ tl: Timeline; children: React.ReactNode }> = ({ tl, children }) => {
  const sec = useSec();
  const { id } = useVideoConfig();
  const audio = `${id}/narration.wav`;
  const hasAudio = (getStaticFiles() ?? []).some((f) => f.name === audio);
  return (
    <AbsoluteFill style={{ background: C.white, fontFamily: FONT_FAMILY }}>
      {hasAudio ? <Audio src={staticFile(audio)} /> : null}
      {children}
      <Subtitle tl={tl} sec={sec} />
    </AbsoluteFill>
  );
};

/** 場面：表示区間の前後 0.15 秒で薄く入れ替わる。区間の外では描かない。 */
export const Scene: React.FC<{ span: Span; sec: number; children: React.ReactNode }> = ({ span, sec, children }) => {
  if (sec < span.start - 0.3 || sec > span.end + 0.3) return null;
  const op = Math.min(prog(sec, span.start - 0.15, 0.3), 1 - prog(sec, span.end - 0.15, 0.3));
  return <AbsoluteFill style={{ opacity: op }}>{children}</AbsoluteFill>;
};

/** 字幕を2行までに割る。24字を超えたら、真ん中に近い読点で切る。 */
export const splitLines = (text: string): string[] => {
  if (text.length <= 24) return [text];
  const cands = [...text.matchAll(/、/g)].map((m) => (m.index ?? 0) + 1);
  if (cands.length === 0) return [text.slice(0, Math.ceil(text.length / 2)), text.slice(Math.ceil(text.length / 2))];
  const mid = text.length / 2;
  const cut = cands.reduce((a, b) => (Math.abs(b - mid) < Math.abs(a - mid) ? b : a));
  return [text.slice(0, cut), text.slice(cut)];
};

/** 焼き込みの字幕。いま話している文を下に出す。 */
export const Subtitle: React.FC<{ tl: Timeline; sec: number }> = ({ tl, sec }) => {
  const s = Object.values(tl.sentences).find((x) => sec >= x.start - 0.05 && sec <= x.end + 0.25);
  if (!s) return null;
  return (
    <div style={{ position: "absolute", left: 0, right: 0, bottom: 44, display: "flex", justifyContent: "center" }}>
      <div
        style={{
          background: "rgba(17,20,24,0.80)",
          color: C.white,
          fontWeight: 700,
          fontSize: 44,
          lineHeight: 1.35,
          padding: "10px 30px",
          borderRadius: 12,
          textAlign: "center",
        }}
      >
        {splitLines(s.text).map((l, i) => (
          <div key={i}>{l}</div>
        ))}
      </div>
    </div>
  );
};
