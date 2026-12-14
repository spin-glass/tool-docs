import React from "react";
import { C } from "./brand";

/** 大きな数字。p（0→1）で 0 から value まで数え上げる。unit は横（%）か下（万円/月）。 */
export const BigNumber: React.FC<{
  value: number;
  p: number;
  decimals?: number;
  sign?: boolean;
  unit?: string;
  unitBelow?: boolean;
  size?: number;
  unitSize?: number;
  color?: string;
}> = ({ value, p, decimals = 0, sign = true, unit, unitBelow = false, size = 170, unitSize = 70, color = C.blue }) => {
  const v = value * p;
  const s = `${sign && value > 0 ? "+" : ""}${decimals > 0 ? v.toFixed(decimals) : Math.round(v)}`;
  return (
    <>
      <span style={{ fontSize: size, fontWeight: 900, color }}>{s}</span>
      {unit && !unitBelow && <span style={{ fontSize: unitSize, fontWeight: 900, color }}>{unit}</span>}
      {unit && unitBelow && <div style={{ fontSize: unitSize, fontWeight: 900, color }}>{unit}</div>}
    </>
  );
};

/**
 * 数直線と区間。「−571〜+137」を文字で書かず、0 に赤い線を引いて、区間が 0 をまたぐかを形で見せる。
 * p＝区間を伸ばす度合い、labels＝両端の値の濃さ、pulse＝0 の線の太さの倍率（話した瞬間に脈打たせる）。
 */
export const NumberLine: React.FC<{
  min: number;
  max: number;
  ticks: number[];
  lo: number;
  hi: number;
  p: number;
  labels?: [number, number];
  pulse?: number;
  unit?: string;
  width?: number;
  height?: number;
}> = ({ min, max, ticks, lo, hi, p, labels = [1, 1], pulse = 1, unit, width = 560, height = 300 }) => {
  const nx = (v: number) => 40 + ((v - min) / (max - min)) * (width - 100);
  const y = height / 2;
  const fmt = (v: number) => (v > 0 ? `+${v}` : v < 0 ? `−${-v}` : "0");
  return (
    <svg width={width} height={height}>
      <line x1={nx(min)} x2={nx(max)} y1={y} y2={y} stroke={C.ink} strokeWidth={3} />
      {ticks.map((v) => (
        <g key={v}>
          <line x1={nx(v)} x2={nx(v)} y1={v === 0 ? y - 80 : y - 10} y2={v === 0 ? y + 80 : y + 10} stroke={v === 0 ? C.red : C.ink} strokeWidth={v === 0 ? 5 * pulse : 3} />
          <text x={nx(v)} y={v === 0 ? y + 118 : y + 46} fontSize={v === 0 ? 40 : 26} fontWeight={v === 0 ? 900 : 400} fill={v === 0 ? C.red : C.muted} textAnchor="middle">
            {v > 0 ? `+${v}` : v}
          </text>
        </g>
      ))}
      <rect x={nx(lo)} y={y - 22} height={44} rx={22} width={(nx(hi) - nx(lo)) * p} fill={C.gray} opacity={0.9} />
      <text x={nx(lo)} y={y - 40} fontSize={36} fontWeight={900} fill={C.ink} opacity={labels[0]} textAnchor="middle">{fmt(lo)}</text>
      <text x={nx(hi)} y={y - 40} fontSize={36} fontWeight={900} fill={C.ink} opacity={labels[1]} textAnchor="middle">{fmt(hi)}</text>
      {unit && <text x={width - 20} y={height - 10} fontSize={24} fill={C.muted} textAnchor="end">{unit}</text>}
    </svg>
  );
};

/** 横棒1本（地と棒）。p（0→1）で伸びる。 */
export const HBar: React.FC<{ value: number; max: number; p: number; width: number; height?: number; color?: string; left?: number; top?: number }> = ({
  value,
  max,
  p,
  width,
  height = 52,
  color = C.blue,
  left = 0,
  top = 0,
}) => (
  <>
    <div style={{ position: "absolute", left, top, width, height, borderRadius: height / 2, background: C.track, opacity: p > 0 ? 1 : 0 }} />
    <div style={{ position: "absolute", left, top, width: (width * p * value) / max, height, borderRadius: height / 2, background: color }} />
  </>
);
