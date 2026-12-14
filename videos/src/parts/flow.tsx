import React from "react";
import { C } from "./brand";

/** 矢印の先（灰と青）。Arrow を使う svg の中に1回置く。 */
export const ArrowDefs: React.FC = () => (
  <defs>
    <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">
      <path d="M0 0L10 5L0 10z" fill={C.muted} />
    </marker>
    <marker id="arrowBlue" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="4" markerHeight="4" orient="auto-start-reverse">
      <path d="M0 0L10 5L0 10z" fill={C.blue} />
    </marker>
  </defs>
);

/** 線を p（0→1）に合わせて描き、描き終えたら矢印の先を付ける。label は線の横の短い語（はい・いいえ）。 */
export const Arrow: React.FC<{
  d: string;
  p: number;
  label?: string;
  lx?: number;
  ly?: number;
  color?: string;
  width?: number;
}> = ({ d, p, label, lx, ly, color = C.muted, width = 5 }) => (
  <g opacity={p > 0 ? 1 : 0}>
    <path
      d={d}
      pathLength={1}
      fill="none"
      stroke={color}
      strokeWidth={width}
      strokeDasharray={1}
      strokeDashoffset={1 - p}
      markerEnd={p > 0.98 ? (color === C.blue ? "url(#arrowBlue)" : "url(#arrow)") : undefined}
    />
    {label && (
      <text x={lx} y={ly} fontSize={34} fontWeight={700} fill={color} opacity={p} textAnchor="middle">
        {label}
      </text>
    )}
  </g>
);

/**
 * 流れ図の箱。中心 (x, y)。kind: q＝問い・処理（白地に青枠）、end＝結果（淡い青、灰枠）、go＝推す結果（青地に白字）。
 * appear は出てくる度合い（0→1）、dim は薄さ（1＝そのまま）、focus は「いま話している箱」（太枠と淡い光）。
 */
export const Box: React.FC<{
  x: number;
  y: number;
  w: number;
  h: number;
  lines: string[];
  kind?: "q" | "end" | "go";
  appear?: number;
  dim?: number;
  focus?: boolean;
}> = ({ x, y, w, h, lines, kind = "q", appear = 1, dim = 1, focus = false }) => {
  const fill = kind === "go" ? C.blue : kind === "end" ? C.bluePale : focus ? C.bluePale : C.white;
  return (
    <div
      style={{
        position: "absolute",
        left: x - w / 2,
        top: y - h / 2,
        width: w,
        height: h,
        opacity: appear * dim,
        transform: `scale(${0.7 + 0.3 * appear})`,
        background: fill,
        border: `${focus ? 7 : 3}px solid ${kind === "end" ? C.gray : C.blue}`,
        borderRadius: 20,
        boxShadow: focus ? "0 0 0 10px rgba(11,92,173,0.15)" : "none",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        color: kind === "go" ? C.white : C.heading,
        fontWeight: kind === "q" ? 700 : 900,
        fontSize: kind === "q" ? 40 : 42,
        lineHeight: 1.3,
      }}
    >
      {lines.map((l) => (
        <div key={l}>{l}</div>
      ))}
    </div>
  );
};
