import type { Mood } from "../fox";
import { smooth, track } from "./ease";
import { DROPS, FEE, FROM, KNOWS, LANDS, LASER, LIFTS, PAY, READS, TAKES_OUT, TICK, TOUCHES, TYPES } from "./script";

const B = FROM[1];
const [SEND, PULL, OPEN] = TOUCHES.map((touch) => touch.at);
/** It looks at the first change, down at its own phone, and up again: that cannot be right. */
const AGAIN = PAY.to + 0.55;

/** What it does with its body in front of the big phone, on top of how it stands. One feeling at a time. */
export function acting(t: number) {
  const hump = (from: number, peak: number, to: number) => smooth(from, peak, t) * (1 - smooth(peak, to, t));
  const typing = TYPES.reduce((sum, line) => sum + smooth(line.from - 0.05, line.from, t) * (1 - smooth(line.to, line.to + 0.06, t)), 0);
  const press = hump(SEND - 0.12, SEND + 0.02, SEND + 0.22) + hump(OPEN - 0.12, OPEN + 0.02, OPEN + 0.22);
  const pull = hump(PULL - 0.12, PULL + 0.06, PULL + 0.55);
  // Pleased with the offer: one brow goes up, the head goes over.
  const pleased = smooth(SEND + 0.3, SEND + 0.55, t) * (1 - smooth(B - 0.05, B + 0.2, t));
  const waiting = smooth(PULL + 0.3, READS.from, t) * (1 - smooth(TICK, TICK + 0.2, t));
  const tapping = smooth(READS.from - 0.1, READS.from + 0.15, t) * (1 - smooth(TICK - 0.1, TICK + 0.1, t));
  const start = hump(PAY.from + 0.45, PAY.from + 0.62, AGAIN + 0.55);
  const cross = smooth(FEE.to, DROPS + 0.1, t);
  const knows = smooth(KNOWS.glance, KNOWS.glance + 0.35, t);
  return {
    grip: smooth(TAKES_OUT.from + 0.28, TAKES_OUT.to, t),
    coat: hump(TAKES_OUT.from, TAKES_OUT.from + 0.26, TAKES_OUT.from + 0.6),
    // Two thumbs, one after the other.
    tapL: typing * Math.max(0, Math.sin(t * 30)),
    tapR: typing * Math.max(0, -Math.sin(t * 30)) + press + pull * 0.6,
    pull: track([[PULL, 0], [PULL + 0.42, 1], [PULL + 0.75, 0]], t),
    browL: 0.6 * start - 1.2 * cross * (1 - knows),
    browR: 1.9 * pleased + 0.8 * start - 1.2 * cross * (1 - knows) + 1.3 * knows,
    smile: 0.8 * pleased - 0.5 * waiting - 0.6 * start - 0.62 * cross * (1 - knows) + 0.95 * smooth(KNOWS.smirk, KNOWS.smirk + 0.3, t),
    lidR: 0.45 * pleased + 0.12 * knows,
    lids: -0.16 * typing - 0.3 * waiting + 0.36 * start - 0.4 * cross * (1 - knows) - 0.2 * knows,
    neck: 0.1 * smooth(TAKES_OUT.from + 0.3, TAKES_OUT.to, t) - 0.18 * pleased + 0.1 * waiting + track([[TICK, 0], [TICK + 0.13, 0.26], [TICK + 0.4, 0]], t) - 0.36 * start + 0.14 * cross * (1 - knows) + 0.08 * knows,
    // The last look comes out of the corner of its eyes: the head stays half with the phone.
    neckTurn: -0.42 * knows,
    push: -0.2 * start + 0.18 * cross * (1 - knows),
    tilt: 0.28 * pleased - 0.2 * knows,
    bend: -0.16 * start + 0.08 * cross * (1 - knows),
    ears: 0.3 * pleased + 0.22 * waiting + 0.4 * start - 1.6 * cross + 1.6 * knows,
    hatUp: 0.2 * start,
    sway: 0.75 * tapping * Math.sin((t - READS.from) * 13) + 0.5 * pleased - 0.4 * cross + 0.6 * knows,
    raise: 0.25 * pleased + 0.3 * start - 0.35 * cross * (1 - knows),
    fan: 0.15 * pleased + 0.45 * start + 0.9 * cross * (1 - knows) + 0.25 * knows,
  };
}

/** What it looks at, from each moment on: its own phone, a place on the big one, or the reader. */
const SEES: readonly (readonly [at: number, what: "hand" | "you" | readonly [x: number, y: number]])[] = [
  [0, [18, 40]],
  [TAKES_OUT.from + 0.1, "hand"],
  [SEND + 0.12, [21, 40]],
  [LIFTS + 0.95, "hand"],
  [B, "hand"],
  [PULL + 0.12, [18, 24]],
  [LANDS - 0.2, [18, 44]],
  [LANDS + 0.45, "hand"],
  [TICK, [28, 56]],
  [OPEN - 0.15, "hand"],
  [OPEN + 0.5, [18, PAY.y]],
  [AGAIN, "hand"],
  [AGAIN + 0.34, [18, PAY.y]],
  [FEE.from - 0.35, [18, FEE.y]],
  [KNOWS.glance, "you"],
];
export function sees(t: number) {
  let what = SEES[0][1];
  for (const [at, next] of SEES) if (t >= at) what = next;
  return what;
}

/** For the light its eyes have to be charged first. */
export function moodAt(t: number): Mood {
  if (t >= KNOWS.glance) return "solved";
  if (LASER && t > PAY.from - 1.2 && t < FEE.to + 0.15) return t < PAY.from - 0.2 ? "notice" : "scan";
  return "calm";
}
