import React from "react";
import { AbsoluteFill } from "remotion";
import {
  Arrow,
  ArrowDefs,
  Badge,
  BigNumber,
  Box,
  C,
  Check,
  HBar,
  lerp,
  makeTimeline,
  NumberLine,
  NumDot,
  Pill,
  prog,
  Progress,
  Scene,
  usePop,
  UserIcon,
  useSec,
  VideoFrame,
} from "../src/parts";
import timeline from "./timeline.json";

const ID = "2026-12-14-model-switch";
const { tl, cue, sent, sceneSpan } = makeTimeline(timeline);

// ---- 場面1：問い -------------------------------------------------------

const Hook: React.FC<{ sec: number }> = ({ sec }) => {
  const pop = usePop();
  const h1 = sent("h1");
  const h2 = sent("h2");
  const q = pop(h1.start - 0.1);
  const illus = 1 - prog(sec, h2.start - 0.1, 0.4);
  const rollout = prog(sec, h1.start + 1.0, 1.6);
  const chips = ["差は有意？", "伸びは1割以上？", "コストは粗利の内？"];
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", top: 150, left: 0, right: 0, textAlign: "center", transform: `scale(${0.85 + 0.15 * q})`, opacity: q }}>
        <div style={{ fontSize: 88, fontWeight: 900, color: C.heading }}>新しいモデルを、</div>
        <div style={{ fontSize: 88, fontWeight: 900, color: C.heading }}>
          <span style={{ color: C.blue }}>全ユーザー</span>に出していい？
        </div>
      </div>
      {/* 絵：モデルA→B、ユーザーが順にBへ */}
      <div style={{ position: "absolute", top: 520, left: 0, right: 0, display: "flex", justifyContent: "center", alignItems: "center", gap: 36, opacity: illus * q }}>
        <div style={{ border: `4px solid ${C.gray}`, color: C.muted, fontSize: 44, fontWeight: 700, borderRadius: 18, padding: "18px 34px" }}>今のモデル A</div>
        <div style={{ fontSize: 64, color: C.muted }}>→</div>
        <div style={{ background: C.blue, color: C.white, fontSize: 44, fontWeight: 700, borderRadius: 18, padding: "18px 34px" }}>新しいモデル B</div>
        <div style={{ fontSize: 64, color: C.muted }}>→</div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(6, 64px)", gap: 6 }}>
          {Array.from({ length: 12 }).map((_, i) => (
            <UserIcon key={i} color={rollout * 12 > i ? C.blue : C.line} />
          ))}
        </div>
      </div>
      {/* 予告：3つの段 */}
      <div style={{ position: "absolute", top: 520, left: 0, right: 0, display: "flex", justifyContent: "center", gap: 40 }}>
        {chips.map((c, i) => {
          const p = pop(h2.start + 0.9 + i * 0.45);
          return (
            <div key={c} style={{ opacity: p, transform: `translateY(${(1 - p) * 30}px)`, border: `4px solid ${C.blue}`, borderRadius: 20, padding: "22px 34px", fontSize: 46, fontWeight: 700, color: C.heading, background: C.white, display: "flex", gap: 16, alignItems: "center" }}>
              <NumDot n={i + 1} />
              {c}
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

// ---- 場面2：判断の流れ（話している箱に寄る） ----------------------------

type Node = { id: string; x: number; y: number; w: number; h: number; lines: string[]; kind: "q" | "end" | "go" };
const NODES: Node[] = [
  { id: "q1", x: 290, y: 400, w: 400, h: 160, lines: ["クリック率の差は", "有意か"], kind: "q" },
  { id: "q2", x: 800, y: 400, w: 360, h: 160, lines: ["伸びは", "1割以上か"], kind: "q" },
  { id: "q3", x: 1265, y: 400, w: 380, h: 160, lines: ["コスト増は", "粗利の区間内か"], kind: "q" },
  { id: "all", x: 1745, y: 400, w: 300, h: 140, lines: ["全ユーザーを", "Bへ"], kind: "go" },
  { id: "keepA", x: 290, y: 720, w: 320, h: 120, lines: ["Aのまま"], kind: "end" },
  { id: "newB", x: 1045, y: 720, w: 340, h: 120, lines: ["新規だけBへ"], kind: "end" },
];

const Flow: React.FC<{ sec: number }> = ({ sec }) => {
  const pop = usePop();
  const s1 = sent("s1");
  const s4 = sent("s4");
  const overview = s4.speechEnd + 0.1;
  const span = sceneSpan("flow");

  // カメラ：注目する点と倍率のキーフレーム（話している箱に寄り、最後に引いて全体を見せる）
  const keys: { t: number; x: number; y: number; s: number }[] = [
    { t: span.start, x: 290, y: 420, s: 1.55 },
    { t: cue("flow_no"), x: 330, y: 560, s: 1.3 },
    { t: cue("flow_yes"), x: 560, y: 440, s: 1.3 },
    { t: cue("flow_q2"), x: 800, y: 440, s: 1.4 },
    { t: cue("flow_q3"), x: 1240, y: 450, s: 1.35 },
    { t: overview, x: 975, y: 545, s: 1.0 },
  ];
  let cam = keys[0];
  for (let i = 1; i < keys.length; i++) {
    if (sec >= keys[i].t) {
      const p = prog(sec, keys[i].t, 0.8);
      const a = keys[i - 1];
      const b = keys[i];
      cam = { t: b.t, x: lerp(a.x, b.x, p), y: lerp(a.y, b.y, p), s: lerp(a.s, b.s, p) };
    }
  }

  const appear: Record<string, number> = {
    q1: pop(s1.start),
    keepA: pop(cue("flow_keepA") - 0.2),
    q2: pop(cue("flow_q2") - 0.25),
    q3: pop(cue("flow_q3") - 0.1),
    newB: pop(overview + 0.3),
    all: pop(overview + 0.1),
  };
  const focus = sec < cue("flow_q2") - 0.25 ? "q1" : sec < cue("flow_q3") - 0.1 ? "q2" : sec < overview ? "q3" : "none";
  const focusOn = (id: string) => (id === "q1" ? sec >= cue("flow_q1") : true) && focus === id;
  const dim = (id: string) => (focus === "none" || focus === id || (id === "keepA" && sec < cue("flow_yes")) ? 1 : 0.4);

  const ov = prog(sec, overview, 0.6);
  return (
    <AbsoluteFill>
      <Badge n="1" label="判断の順番" />
      <Progress active={1} />
      <AbsoluteFill style={{ transform: `translate(960px, 500px) scale(${cam.s}) translate(${-cam.x}px, ${-cam.y}px)`, transformOrigin: "0 0" }}>
        <svg width={1920} height={1080} style={{ position: "absolute", left: 0, top: 0, overflow: "visible" }}>
          <ArrowDefs />
          <Arrow d="M290 480 L290 652" p={prog(sec, cue("flow_no"), 0.6)} label="いいえ" lx={360} ly={585} />
          <Arrow d="M490 400 L612 400" p={prog(sec, cue("flow_yes"), 0.5)} label="はい" lx={551} ly={380} color={ov > 0 ? C.blue : C.muted} width={ov > 0 ? 7 : 5} />
          <Arrow d="M980 400 L1067 400" p={prog(sec, cue("flow_q3") - 0.4, 0.4)} label="はい" lx={1024} ly={378} color={ov > 0 ? C.blue : C.muted} width={ov > 0 ? 7 : 5} />
          <Arrow d="M1455 400 L1587 400" p={prog(sec, overview, 0.4)} label="はい" lx={1521} ly={378} color={C.blue} width={7} />
          <Arrow d="M800 480 L800 720 L867 720" p={prog(sec, overview + 0.1, 0.5)} label="いいえ" lx={735} ly={610} />
          <Arrow d="M1265 480 L1265 720 L1223 720" p={prog(sec, overview + 0.2, 0.5)} label="いいえ" lx={1330} ly={610} />
        </svg>
        {NODES.map((n) => (
          <Box key={n.id} {...n} appear={appear[n.id]} dim={dim(n.id)} focus={n.kind === "q" && focusOn(n.id)} />
        ))}
        {/* 「ここで終わり」の札 */}
        <div style={{ position: "absolute", left: 290 + 170, top: 700, opacity: pop(cue("flow_keepA")) * (focus === "q1" ? 1 : 0), transform: `scale(${pop(cue("flow_keepA"))})` }}>
          <Pill bg={C.red} size={30} radius={10} padding="4px 14px">ここで終わり</Pill>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

// ---- 場面3：順位の入れ替わり -------------------------------------------

const ROWS = [
  { m: "B", auc: 0.781, ctr: 7.9 },
  { m: "C", auc: 0.769, ctr: 8.3 },
  { m: "A", auc: 0.742, ctr: 7.1 },
];

const Rank: React.FC<{ sec: number }> = ({ sec }) => {
  const pop = usePop();
  const s5 = sent("s5");
  const tAuc = cue("rank_auc");
  const tCtr = cue("rank_ctr");
  const tSwap = cue("rank_swap");
  const bars = prog(sec, tCtr, 0.9);
  const swap = prog(sec, tSwap, 0.9);
  const aucOrder = ["B", "C", "A"];
  const ctrOrder = ["C", "B", "A"];
  const rowY = (i: number) => 330 + i * 150;
  const barX = 980;
  const barW = 500;
  return (
    <AbsoluteFill>
      <Badge n="2" label="オフライン評価と実測" />
      <Progress active={2} />
      {/* 見出し */}
      <div style={{ position: "absolute", left: 600, top: 215, width: 300, textAlign: "center", fontSize: 32, fontWeight: 700, color: sec >= tCtr ? C.muted : C.blue, opacity: pop(tAuc - 0.3) }}>
        オフライン評価
        <br />
        （AUC）
      </div>
      <div style={{ position: "absolute", left: barX, top: 235, width: barW + 200, fontSize: 32, fontWeight: 700, color: swap > 0 ? C.orange : C.blue, opacity: pop(tCtr - 0.2) }}>実際に出したクリック率</div>
      {/* 1位の札（いちばん上の行に付く） */}
      <div style={{ position: "absolute", left: 120, top: rowY(0) - 32, opacity: pop(tAuc) }}>
        <Pill bg={swap > 0.5 ? C.orange : C.blue} size={36} radius={12} padding="8px 18px">1位</Pill>
      </div>
      {ROWS.map((r, k) => {
        const appear = pop(s5.start - 0.2 + k * 0.15);
        const y = lerp(rowY(aucOrder.indexOf(r.m)), rowY(ctrOrder.indexOf(r.m)), swap);
        const isC = r.m === "C";
        const isB = r.m === "B";
        const barColor = swap > 0.3 ? (isC ? C.orange : C.gray) : C.blue;
        const nameColor = swap > 0.3 && isC ? C.orange : C.heading;
        return (
          <div key={r.m} style={{ position: "absolute", left: 0, top: y - 50, width: 1920, height: 100, opacity: appear }}>
            <div style={{ position: "absolute", left: 270, top: 14, fontSize: 56, fontWeight: 900, color: nameColor }}>モデル{r.m}</div>
            <div style={{ position: "absolute", left: 600, width: 300, top: 14, textAlign: "center", fontSize: 56, fontWeight: 700, color: sec >= tCtr ? C.gray : isB && sec >= tAuc ? C.blue : C.ink }}>{r.auc.toFixed(3)}</div>
            <HBar left={barX} top={24} width={barW} value={r.ctr} max={9} p={bars} color={barColor} />
            <div style={{ position: "absolute", left: barX + barW + 30, top: 14, fontSize: 56, fontWeight: 900, color: swap > 0.3 && isC ? C.orange : C.ink, opacity: bars }}>{(r.ctr * bars).toFixed(1)}%</div>
          </div>
        );
      })}
      {/* 入れ替わりの矢印 */}
      <div style={{ position: "absolute", left: 1690, top: 300, opacity: prog(sec, tSwap + 0.6, 0.4), color: C.orange, fontWeight: 900, fontSize: 36, textAlign: "center", lineHeight: 1.2, whiteSpace: "nowrap" }}>
        <div style={{ fontSize: 72 }}>⇅</div>
        <div>入れ替わり</div>
      </div>
      <div style={{ position: "absolute", right: 60, top: 790, fontSize: 26, color: C.muted, opacity: pop(s5.start) }}>値は架空の例</div>
    </AbsoluteFill>
  );
};

// ---- 場面4：3段の数字 ---------------------------------------------------

const Numbers: React.FC<{ sec: number }> = ({ sec }) => {
  const pop = usePop();
  const s7 = sent("s7");
  const t1 = cue("steps_1");
  const t2 = cue("steps_2");
  const t3 = cue("steps_3");
  const tc = cue("steps_concl");
  const tz = cue("steps_2zero");
  const active = sec >= t3 - 0.2 ? 3 : sec >= t2 - 0.2 ? 2 : sec >= t1 - 0.2 ? 1 : 0;
  const concl = sec >= tc;
  const cards = [
    { n: 1, title: "クリック率の差" },
    { n: 2, title: "粗利の変化（95%区間）" },
    { n: 3, title: "推論コストの増分" },
  ];
  const cx = [340, 960, 1580];
  // 話している段だけを濃く、済んだ段は少し薄く、まだの段はもっと薄く。結論では言えない段（2）を薄く
  const cardOpacity = (n: number) => (concl ? (n === 2 ? 0.4 : 1) : active === 0 || n <= active ? (n === active || active === 0 ? 1 : 0.55) : 0.35);
  const pulse = sec >= tz ? 1 + 0.25 * Math.max(0, Math.sin((sec - tz) * 9)) * (1 - prog(sec, tz + 0.8, 0.4)) : 1;
  return (
    <AbsoluteFill>
      <Badge n="3" label="実際の数字で判断" />
      <Progress active={3} />
      {cards.map((c, i) => {
        const a = pop(s7.start + i * 0.25);
        const on = active === c.n || (concl && c.n === 1);
        return (
          <div key={c.n} style={{ position: "absolute", left: cx[i] - 280, top: 200, width: 560, height: 560, opacity: a * cardOpacity(c.n), transform: `translateY(${(1 - a) * 30}px)`, border: `${on ? 6 : 3}px solid ${on ? C.blue : C.line}`, borderRadius: 26, background: C.white }}>
            <div style={{ display: "flex", alignItems: "center", gap: 14, padding: "26px 28px 0" }}>
              <NumDot n={c.n} size={52} fontSize={30} bg={on ? C.blue : C.gray} />
              <span style={{ fontSize: 36, fontWeight: 700, color: on ? C.heading : C.muted }}>{c.title}</span>
            </div>
          </div>
        );
      })}
      {/* 1：+11% と 有意 */}
      <div style={{ position: "absolute", left: cx[0] - 280, top: 330, width: 560, textAlign: "center", opacity: prog(sec, t1 - 0.1, 0.3) * cardOpacity(1) }}>
        <BigNumber value={11} p={prog(sec, t1, 1.0)} unit="%" />
      </div>
      <div style={{ position: "absolute", left: cx[0] - 280, top: 590, width: 560, display: "flex", justifyContent: "center", opacity: pop(cue("steps_1sig")) * cardOpacity(1), transform: `scale(${pop(cue("steps_1sig"))})` }}>
        <Pill>
          <Check size={40} color={C.white} mark={C.blue} />
          有意（p&lt;0.001）
        </Pill>
      </div>
      {/* 2：数直線と区間 */}
      <div style={{ position: "absolute", left: cx[1] - 280, top: 340, width: 560, height: 300, opacity: prog(sec, t2 - 0.1, 0.4) * cardOpacity(2) }}>
        <NumberLine
          min={-600}
          max={200}
          ticks={[-600, -400, -200, 0, 200]}
          lo={-571}
          hi={137}
          p={prog(sec, tz - 0.3, 0.8)}
          labels={[prog(sec, tz + 0.3, 0.3), prog(sec, tz + 0.4, 0.3)]}
          pulse={pulse}
          unit="万円/月"
        />
      </div>
      <div style={{ position: "absolute", left: cx[1] - 280, top: 650, width: 560, display: "flex", justifyContent: "center", opacity: pop(cue("steps_2none")) * cardOpacity(2), transform: `scale(${pop(cue("steps_2none"))})` }}>
        <Pill bg={C.track} color={C.ink} size={36} padding="10px 26px">増減は言えない</Pill>
      </div>
      {/* 3：+3.6万円/月 */}
      <div style={{ position: "absolute", left: cx[2] - 280, top: 350, width: 560, textAlign: "center", opacity: prog(sec, t3 - 0.1, 0.3) * cardOpacity(3) }}>
        <BigNumber value={3.6} decimals={1} p={prog(sec, t3 + 0.3, 1.0)} unit="万円/月" unitBelow size={150} unitSize={50} color={C.ink} />
      </div>
      {/* 結論 */}
      <div style={{ position: "absolute", left: 0, right: 0, top: 790, display: "flex", justifyContent: "center", opacity: pop(tc), transform: `scale(${0.8 + 0.2 * pop(tc)})` }}>
        <Pill bg={C.red} size={44} padding="12px 40px">結論：根拠はクリック増。粗利では正当化しない</Pill>
      </div>
    </AbsoluteFill>
  );
};

// ---- 場面5：まとめ ------------------------------------------------------

const Recap: React.FC = () => {
  const pop = usePop();
  const items = [
    { t: cue("recap_1"), label: "有意か" },
    { t: cue("recap_2"), label: "伸びは十分か" },
    { t: cue("recap_3"), label: "コストに見合うか" },
  ];
  const last = pop(cue("recap_4"));
  return (
    <AbsoluteFill>
      <Badge n="✓" label="まとめ" />
      <Progress active={3} />
      <div style={{ position: "absolute", top: 330, left: 0, right: 0, display: "flex", justifyContent: "center", alignItems: "center", gap: 26 }}>
        {items.map((it, i) => {
          const p = pop(it.t - 0.1);
          return (
            <React.Fragment key={it.label}>
              {i > 0 && <div style={{ fontSize: 60, color: C.muted, opacity: p }}>→</div>}
              <div style={{ opacity: p, transform: `scale(${0.7 + 0.3 * p})`, border: `5px solid ${C.blue}`, borderRadius: 22, padding: "24px 36px", fontSize: 54, fontWeight: 900, color: C.heading, display: "flex", gap: 16, alignItems: "center" }}>
                <Check size={52} />
                {it.label}
              </div>
            </React.Fragment>
          );
        })}
      </div>
      <div style={{ position: "absolute", top: 600, left: 0, right: 0, textAlign: "center", opacity: last, transform: `translateY(${(1 - last) * 30}px)`, fontSize: 76, fontWeight: 900, color: C.blue }}>言えることだけを根拠にする</div>
    </AbsoluteFill>
  );
};

// ---- 全体 --------------------------------------------------------------

export const Scenes: React.FC = () => {
  const sec = useSec();
  return (
    <VideoFrame id={ID} tl={tl}>
      <Scene span={sceneSpan("hook")} sec={sec}>
        <Hook sec={sec} />
      </Scene>
      <Scene span={sceneSpan("flow")} sec={sec}>
        <Flow sec={sec} />
      </Scene>
      <Scene span={sceneSpan("rank")} sec={sec}>
        <Rank sec={sec} />
      </Scene>
      <Scene span={sceneSpan("steps")} sec={sec}>
        <Numbers sec={sec} />
      </Scene>
      <Scene span={sceneSpan("recap")} sec={sec}>
        <Recap />
      </Scene>
    </VideoFrame>
  );
};
