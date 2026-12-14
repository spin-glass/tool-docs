import { defineVideo } from "@tool-slides/video";
import { Scenes } from "./Scenes";
import timeline from "./timeline.json";

// 見本：新しいモデルを全ユーザーに出すかの判断の順番（1分21秒）。値は公開済みのデッキ decks/2026-10-25-gsap-demo と同じ架空の例。
export default defineVideo({ id: "2026-12-14-model-switch", timeline, component: Scenes });
