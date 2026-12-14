import React from "react";
import { C } from "./brand";

/** 左上の「いまどの段か」：番号の札と段の名前。 */
export const Badge: React.FC<{ n: string; label: string }> = ({ n, label }) => (
  <div style={{ position: "absolute", left: 56, top: 44, display: "flex", alignItems: "center", gap: 16 }}>
    <div style={{ background: C.blue, color: C.white, fontWeight: 900, fontSize: 30, borderRadius: 10, padding: "6px 16px" }}>{n}</div>
    <div style={{ color: C.heading, fontWeight: 700, fontSize: 34 }}>{label}</div>
  </div>
);

/** 右上の進み具合：total 個の棒のうち active 個を青に。 */
export const Progress: React.FC<{ active: number; total?: number }> = ({ active, total = 3 }) => (
  <div style={{ position: "absolute", right: 56, top: 54, display: "flex", gap: 10 }}>
    {Array.from({ length: total }, (_, k) => k + 1).map((i) => (
      <div key={i} style={{ width: 64, height: 10, borderRadius: 5, background: i <= active ? C.blue : C.track }} />
    ))}
  </div>
);

/** 札（角丸の短い語）：判定・結論・「ここで終わり」など。 */
export const Pill: React.FC<{
  children: React.ReactNode;
  bg?: string;
  color?: string;
  size?: number;
  radius?: number;
  padding?: string;
}> = ({ children, bg = C.blue, color = C.white, size = 38, radius = 999, padding = "10px 30px" }) => (
  <span
    style={{
      background: bg,
      color,
      fontSize: size,
      fontWeight: 900,
      borderRadius: radius,
      padding,
      display: "inline-flex",
      gap: 12,
      alignItems: "center",
      whiteSpace: "nowrap",
    }}
  >
    {children}
  </span>
);

/** 丸の中のチェック。 */
export const Check: React.FC<{ size?: number; color?: string; mark?: string }> = ({ size = 44, color = C.blue, mark = C.white }) => (
  <svg width={size} height={size} viewBox="0 0 24 24">
    <circle cx="12" cy="12" r="11" fill={color} />
    <path d="M6.5 12.5l3.5 3.5 7.5-8" stroke={mark} strokeWidth="2.6" fill="none" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);

/** 人のアイコン。 */
export const UserIcon: React.FC<{ color: string; size?: number }> = ({ color, size = 64 }) => (
  <svg width={size} height={size} viewBox="0 0 64 64">
    <circle cx="32" cy="20" r="12" fill={color} />
    <path d="M10 58c0-13 10-22 22-22s22 9 22 22z" fill={color} />
  </svg>
);

/** 番号の丸（1・2・3）。 */
export const NumDot: React.FC<{ n: number | string; size?: number; bg?: string; fontSize?: number }> = ({ n, size = 58, bg = C.blue, fontSize = 34 }) => (
  <span
    style={{
      background: bg,
      color: C.white,
      borderRadius: 999,
      width: size,
      height: size,
      display: "inline-flex",
      alignItems: "center",
      justifyContent: "center",
      fontSize,
      fontWeight: 900,
      flexShrink: 0,
    }}
  >
    {n}
  </span>
);
