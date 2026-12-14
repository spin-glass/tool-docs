import { defineVideo } from "@tool-slides/video";
import { Scenes } from "./Scenes";
import timeline from "./timeline.json";

// 雛形。npm run new -- <yyyy-mm-dd-name> が写して id をフォルダ名にする。
export default defineVideo({ id: "_template", timeline, component: Scenes });
