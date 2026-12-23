import { mix } from "./ease";

// "How it works", as one film. Every number here is a moment in seconds from the arrival of the big phone, or a place
// on its screen in its own units (36 wide, 69 high). The phone, the touches on it and the fox all read this.

/** The red light passes over each number before it changes. Without it they change by themselves, at the same moments. */
export const LASER = true;

const INTRO = 1.5, OFFER = 3.7, CONTRACT = 3.7, RESULT = 6.2;
/** Where each step begins. The phone arrives before the first. */
export const FROM = [INTRO, INTRO + OFFER, INTRO + OFFER + CONTRACT] as const;
/** Where each step comes to rest. */
export const TO = [FROM[1], FROM[2], FROM[2] + RESULT] as const;
const [A, B, C] = FROM;

/** One picture for each step, for where nothing moves: the message as it was sent, the page read, the changes. */
export const STILLS = [A + 2.45, TO[1], TO[2]] as const;

/** The big phone's one entrance. */
export const ARRIVES = 1.05;
/** The fox takes out its own phone. */
export const TAKES_OUT = { from: 0.62, to: 1.3 } as const;

/** Letters typed on the small phone: when each line of the offer begins and ends. */
export const TYPES = [
  { from: A + 0.12, to: A + 0.46 },
  { from: A + 0.54, to: A + 0.96 },
  { from: A + 1.04, to: A + 1.24 },
] as const;
/** The fox's paw touches the small phone, and at the same moment something on the big one gives way: send, pull down, open. */
export const TOUCHES = [
  { at: A + 1.45, x: 31.6, y: 63.8, pull: 0 },
  { at: B + 0.12, x: 26, y: 36, pull: 18 },
  { at: C + 0.2, x: 18, y: 43, pull: 0 },
] as const;
const [SEND, PULL, OPEN] = TOUCHES.map((touch) => touch.at);
/** The message leaves the chat and becomes the offer in SameDeal. */
export const LIFTS = A + 2.5;
/** The sheet comes to rest, and then it is read from top to bottom. */
export const LANDS = PULL + 0.62;
export const READS = { from: B + 1.15, to: B + 2.65 } as const;
export const TICK = B + 2.75;
/** The two changes: the light passes, the number gives way, the new one is there. */
export const PAY = { from: C + 1.6, to: C + 2.1, y: 33.2 } as const;
export const FEE = { from: C + 3.4, to: C + 3.85, y: 56.8 } as const;
const ROLLS = PAY.from + 0.3;
export const DROPS = FEE.to + 0.32;
/** Something heavy has just landed: the phone gives a little. */
export const JOLTS = [{ at: LANDS, by: 0.35 }, { at: DROPS + 0.1, by: 1 }] as const;
const ACROSS = { from: 2.4, to: 33 } as const;
/** How far across the light is at a moment. */
export const across = (row: { from: number; to: number }, t: number) => mix(ACROSS.from, ACROSS.to, Math.min(1, Math.max(0, (t - row.from) / (row.to - row.from))));
/** The fox looks back down at its own phone, and smiles. */
export const KNOWS = { down: C + 4.85, smirk: C + 5.2 } as const;

/** What a new screen opens out of. */
const BUBBLE = { left: 3.6, top: 28, right: 34, bottom: 46.5, round: 2.4 }, PAPER = { left: 4.5, top: 22.5, right: 31.5, bottom: 59.5, round: 0.9 };

type Ease = (k: number) => number;
const out: Ease = (k) => 1 - (1 - k) ** 4;
const both: Ease = (k) => (k < 0.5 ? 8 * k ** 4 : 1 - (-2 * k + 2) ** 4 / 2);
const even: Ease = (k) => k;
/** Only for things that fall. */
const fall: Ease = (k) => k * k;

/** x, y: ems. s: scale; sx, sy: one way only. r: degrees. o: opacity. wipe, read: how much shows, from the left or the top. short: ems missing from the bottom. open: a screen, from what it opens out of to all of it. */
type Prop = "x" | "y" | "s" | "sx" | "sy" | "r" | "o" | "wipe" | "read" | "short" | "open";
/** It is `value` from `at` on. With an ease, it got there from the value before, in `over` seconds. */
type Key = readonly [at: number, value: number, over?: number, ease?: Ease];
type Part = Partial<Record<Prop, readonly Key[]>> & { out?: typeof PAPER };

/** What was promised begins where the new number will be, and as large. */
const BIG = { y: 1.28, s: 2.24 } as const, NEAR = 2;
const typed = (i: number): Part => ({ wipe: [[0, 0], [TYPES[i].from, 1, TYPES[i].to - TYPES[i].from, even]] });
const GO = SEND + 0.1, DOWN = PULL + 0.04;

const PARTS: Record<string, Part> = {
  // 1. A friend asks, the fox answers. The answer has weight: it squashes as it is pushed off.
  dots: { o: [[0, 1], [A - 0.12, 0, 0.1, even]] },
  dot0: { y: [[0, 0], [0.55, -0.5, 0.16, out], [0.71, 0, 0.2, both], [1.0, -0.5, 0.16, out], [1.16, 0, 0.2, both]] },
  dot1: { y: [[0, 0], [0.65, -0.5, 0.16, out], [0.81, 0, 0.2, both], [1.1, -0.5, 0.16, out], [1.26, 0, 0.2, both]] },
  dot2: { y: [[0, 0], [0.75, -0.5, 0.16, out], [0.91, 0, 0.2, both], [1.18, -0.4, 0.1, out]] },
  asks: { o: [[0, 0], [A - 0.08, 1, 0.12, out]], s: [[0, 0.94], [A - 0.08, 1, 0.24, out]] },
  send: { s: [[0, 1], [SEND, 0.88, 0.1, out], [SEND + 0.12, 1, 0.24, out]] },
  // It starts as an empty line at the bottom, and grows upward with every line that is typed.
  bubble: {
    x: [[0, 1.2], [GO, 3.2, 0.46, both], [LIFTS, 1.9, 0.66, both]],
    y: [[0, 58.9], [TYPES[1].from - 0.1, 54.8, 0.2, out], [TYPES[2].from - 0.1, 50.3, 0.2, out], [GO, 28, 0.46, both], [LIFTS, 31, 0.66, both], [DOWN, 84, 0.6, both]],
    short: [[0, 9.7], [TYPES[1].from - 0.1, 5.1, 0.2, out], [TYPES[2].from - 0.1, 0, 0.2, out]],
    s: [[0, 0.88], [GO, 1, 0.46, both], [LIFTS, 1.07, 0.26, out], [LIFTS + 0.34, 1.06, 0.34, both]],
  },
  weight: {
    sx: [[0, 1], [SEND, 1.035, 0.1, out], [GO + 0.06, 0.95, 0.2, out], [GO + 0.36, 1.03, 0.12, out], [GO + 0.5, 1, 0.26, out]],
    sy: [[0, 1], [SEND, 0.93, 0.1, out], [GO + 0.06, 1.07, 0.2, out], [GO + 0.36, 0.95, 0.12, out], [GO + 0.5, 1, 0.26, out]],
  },
  caret: { o: [[0, 1], [0.55, 0], [1.0, 1], [TYPES[0].from + 0.04, 0]] },
  green: { o: [[0, 0], [GO + 0.08, 1, 0.24, out], [LIFTS + 0.16, 0, 0.36, even]] },
  tail: { o: [[0, 0], [GO + 0.3, 1, 0.12, out]] },
  line0: typed(0),
  line1: typed(1),
  line2: typed(2),
  time: { o: [[0, 0], [GO + 0.36, 1, 0.16, out], [LIFTS, 0, 0.16, even]] },
  seen: { o: [[0, 0], [A + 2.15, 1, 0.12, out]] },

  // SameDeal opens out from behind it: one move, not a change of picture.
  // A screen that is covered goes away, or its colour shows as a hair line round the next one.
  chat: { o: [[0, 1], [LIFTS + 0.62, 0]] },
  app: { open: [[0, 0], [LIFTS + 0.04, 1, 0.66, both]], o: [[0, 1], [OPEN + 0.82, 0]], out: BUBBLE },

  // 2. The sheet drops in with the same pull that takes the offer away, and is read from top to bottom.
  paper: {
    y: [[0, -62], [DOWN, 0, LANDS - DOWN, fall]],
    r: [[0, -7], [DOWN, -3.4, LANDS - DOWN, even], [LANDS, 0, 0.42, out]],
    sy: [[0, 1], [LANDS, 0.965, 0.07, out], [LANDS + 0.08, 1, 0.3, out]],
    s: [[0, 1], [OPEN, 0.97, 0.12, out], [OPEN + 0.14, 1, 0.16, out]],
  },
  inked: { read: [[0, 0], [READS.from, 0.55, 0.75, both], [READS.from + 0.8, 1, 0.7, both]] },
  edge: { y: [[0, 0], [READS.from, 0.55 * 37, 0.75, both], [READS.from + 0.8, 37, 0.7, both]], o: [[0, 0], [READS.from, 1, 0.12, out], [READS.to - 0.12, 0, 0.12, even]] },
  tick: { o: [[0, 0], [TICK, 1, 0.1, out]], s: [[0, 1.5], [TICK, 0.94, 0.16, fall], [TICK + 0.17, 1, 0.26, out]], r: [[0, -16], [TICK, 0, 0.18, out]] },

  // 3. The sheet opens out. What was promised stands there, and then it changes.
  result: { open: [[0, 0], [OPEN + 0.14, 1, 0.75, both]], out: PAPER },
  // A "1" is narrower than a "2": the number moves up to where it began.
  pay: { x: [[0, 0], [ROLLS, -1.25, 0.8, both]] },
  digit0: { y: [[0, 0], [ROLLS, -1, 0.8, both]] },
  digit1: { y: [[0, 0], [ROLLS + 0.06, -6, 0.95, both]] },
  payLit: { wipe: [[0, 0], [ROLLS + 0.5, 1, 0.5, both]] },
  // The small word above stays close to its number.
  payWhat: { y: [[0, NEAR], [ROLLS, 0, 0.5, both]] },
  feeWhat: { y: [[0, NEAR], [FEE.to + 0.1, 0, 0.4, both]] },
  payWas: { o: [[0, 0], [ROLLS, 1], [ROLLS + 0.1, 0.64, 0.4, even]], y: [[0, BIG.y], [ROLLS, 0, 0.5, both]], s: [[0, BIG.s], [ROLLS, 1, 0.5, both]] },
  payStrike: { sx: [[0, 0], [ROLLS + 0.55, 1, 0.24, out]] },
  feeWas: { o: [[0, 1], [FEE.to + 0.1, 0.64, 0.4, even]], y: [[0, BIG.y], [FEE.to + 0.1, 0, 0.4, both]], s: [[0, BIG.s], [FEE.to + 0.1, 1, 0.4, both]] },
  feeStrike: { sx: [[0, 0], [FEE.from + 0.06, 1, FEE.to - FEE.from, both]] },
  feeIs: { o: [[0, 0], [DROPS - 0.06, 1, 0.08, out]], s: [[0, 1.55], [DROPS - 0.06, 1, 0.16, fall]], sy: [[0, 1], [DROPS + 0.1, 0.9, 0.06, out], [DROPS + 0.17, 1, 0.3, out]] },

  // The logo is awake. It watches the sheet fall and the reading go down, blinks at the tick, and narrows its eyes at the end.
  pupils: {
    x: [[0, 0], [LANDS - 0.3, 0.5, 0.2, out], [OPEN + 0.5, 0, 0.3, both], [PAY.from, -0.7, 0.12, out], [PAY.from + 0.14, 0.7, 0.42, both], [PAY.to + 0.5, 0, 0.3, both], [KNOWS.down, 0.9, 0.26, out]],
    y: [[0, 0.1], [LIFTS + 0.3, 0.5, 0.3, out], [PULL, -0.6, 0.14, out], [DOWN + 0.3, 0.7, 0.34, both], [TICK, 0.35, 0.2, out], [KNOWS.down, 0, 0.26, out]],
  },
  lids: { y: [[0, 0], [TICK + 0.22, 4, 0.08, even], [TICK + 0.34, 0, 0.14, out], [FEE.to + 0.05, 1.45, 0.3, out], [DROPS + 0.55, 1.75, 0.3, out]] },

  touch: {
    x: [[0, TOUCHES[0].x], [PULL - 0.2, TOUCHES[1].x], [OPEN - 0.2, TOUCHES[2].x]],
    y: [[0, TOUCHES[0].y], [PULL - 0.2, TOUCHES[1].y], [DOWN, TOUCHES[1].y + TOUCHES[1].pull, 0.42, both], [OPEN - 0.2, TOUCHES[2].y]],
    s: [[0, 1.25], [SEND, 1, 0.12, out], [SEND + 0.14, 1.25, 0.2, out], [PULL, 1, 0.12, out], [PULL + 0.46, 1.25, 0.2, out], [OPEN, 1, 0.12, out], [OPEN + 0.14, 1.25, 0.2, out]],
    o: [[0, 0], [SEND, 1, 0.08, out], [SEND + 0.14, 0, 0.18, even], [PULL, 1, 0.08, out], [PULL + 0.46, 0, 0.18, even], [OPEN, 1, 0.08, out], [OPEN + 0.14, 0, 0.18, even]],
  },
};
// The new screens have their own copy of the logo; both do the same.
/** Everything that moves on the screen. */
export const MOVING = Object.keys(PARTS);

/** The value of these keys at a moment. A key that is cut short by the next one hands over from wherever it had got to. */
function valueAt(keys: readonly Key[], t: number): number {
  let value = keys[0][1];
  for (let i = 1; i < keys.length && t >= keys[i][0]; i++) {
    const [at, to, over = 0, ease = even] = keys[i];
    const until = i + 1 < keys.length ? Math.min(t, keys[i + 1][0]) : t;
    value = over > 0 && until < at + over ? mix(value, to, ease((until - at) / over)) : to;
  }
  return value;
}

const n = (value: number) => +value.toFixed(4);
export type Look = { transform?: string; opacity?: string; clipPath?: string; visibility?: "hidden" | "inherit" };
/** How a part of the phone looks at a moment, as styles. One em is one unit wherever the letters have no size of their own. */
export function look(name: string, t: number): Look {
  const part = PARTS[name];
  const of = (prop: Prop, none: number) => (part[prop] ? n(valueAt(part[prop], t)) : none);
  const style: Look = {};
  const o = of("o", 1), wipe = of("wipe", 1), read = of("read", 1), short = of("short", 0), open = of("open", 1), s = of("s", 1);
  if (part.x || part.y || part.s || part.sx || part.sy || part.r)
    style.transform = `translate(${of("x", 0)}em, ${of("y", 0)}em)${part.r ? ` rotate(${of("r", 0)}deg)` : ""} scale(${n(s * of("sx", 1))}, ${n(s * of("sy", 1))})`;
  if (part.o) style.opacity = `${o}`;
  if (part.wipe) style.clipPath = wipe >= 1 ? "none" : `inset(-20% ${n((1 - wipe) * 104 - 4)}% -20% -4%)`;
  if (part.read) style.clipPath = read >= 1 ? "none" : `inset(0 0 ${n((1 - read) * 100)}% 0)`;
  if (part.short) style.clipPath = short <= 0 ? "none" : `inset(0 0 ${short}em 0 round 2.4em)`;
  if (part.out) {
    const k = 1 - open, { left, top, right, bottom, round } = part.out;
    style.clipPath = open >= 1 ? "none" : `inset(${n(top * k)}em ${n((36 - right) * k)}em ${n((69 - bottom) * k)}em ${n(left * k)}em round ${n(mix(4.8, round, k))}em)`;
  }
  if (part.o || part.wipe || part.read || part.out) style.visibility = o > 0 && wipe > 0 && read > 0 && open > 0 ? "inherit" : "hidden";
  return style;
}

/** What colour the small phone throws on the fox: the chat, SameDeal, the answer. */
export const GLOW = [
  { at: 0, color: [0.3, 0.86, 0.58] },
  { at: LIFTS + 0.3, color: [0.16, 0.4, 1] },
  { at: OPEN + 0.4, color: [0.86, 0.91, 1] },
] as const;
