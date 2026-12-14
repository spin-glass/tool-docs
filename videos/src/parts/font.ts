import { loadFont } from "@remotion/fonts";
import { staticFile } from "remotion";

// 書体はスライドと同じ Noto Sans JP の可変フォント。public/fonts/ には scripts/font.sh が置く（brand.py --font）。
// loadFont は読み終えるまで描画を待つ。描画のたびに Google Fonts から取りに行かない。
export const FONT_FAMILY = "Noto Sans JP";
loadFont({ family: FONT_FAMILY, url: staticFile("fonts/NotoSansJP.ttf"), weight: "100 900", format: "truetype" });
