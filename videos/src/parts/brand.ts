import brand from "../brand.json";

// 色の正本は _brand.yml。brand.json は `npm run brand`（brand.py --json）で作る生成物で、手で直さない。
// tests/test_videos.py が _brand.yml との一致を見る。
export const C = {
  blue: brand.blue,
  orange: brand.orange,
  orangeText: brand["orange-text"],
  gray: brand.gray,
  red: brand.red,
  teal: brand.teal,
  ink: brand.ink,
  heading: brand.heading,
  muted: brand.muted,
  line: brand.line,
  track: brand.track,
  bluePale: brand["blue-pale"],
  white: brand.white,
} as const;
