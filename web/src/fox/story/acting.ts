import type { Mood } from "../fox";
import { smooth, track } from "./ease";
import { DROPS, FEE, FROM, KNOWS, LANDS, LASER, LIFTS, PAY, READS, TAKES_OUT, TICK, TOUCHES, TYPES } from "./script";

const B = FROM[1];
/** How far it bows its head over its phone, and how far the hat then goes back. */
const BOWED = 0.43, BRIM_UP = -0.13;
const [SEND, PULL, OPEN] = TOUCHES.map((touch) => touch.at);
/** It looks at the first change, down at its own phone, and up again: that cannot be right. */
const AGAIN = PAY.to + 0.55;
/** When it looks up from its own phone at a row of the big one, and down again. Only while the changes come to light. */
const UP = [
  { from: OPEN + 0.5, to: AGAIN, y: PAY.y },
  { from: AGAIN + 0.55, to: KNOWS.down, y: FEE.y },
] as const;

/** Where its eyes are on its own screen (-1..1 each way, up is 1): on whatever is happening there. */
const LINES = TYPES.map(({ from, to }, i) => [[from - 0.06, -0.8], [to, 0.5 + 0.2 * (i % 2)]] as [number, number][]).flat();
const EYE_X = [[0, 0], ...LINES, [SEND - 0.1, 0.9], [SEND + 0.2, 0.9], [SEND + 0.5, 0.1], [LIFTS, 0.1], [LIFTS + 0.4, -0.3], [PULL - 0.1, 0.1], [READS.from, -0.7], [READS.from + 0.35, 0.7], [READS.from + 0.5, -0.7], [READS.from + 0.85, 0.7], [READS.from + 1, -0.7], [TICK - 0.1, 0.6], [TICK + 0.1, 0.4], [OPEN, 0], [KNOWS.down, -0.3], [KNOWS.smirk, 0.2]] as [number, number][];
const EYE_Y = [[0, 0], [TYPES[0].from, -0.4], [TYPES[1].from, -0.6], [TYPES[2].from, -0.8], [SEND, -1], [SEND + 0.2, -1], [SEND + 0.5, 0], [LIFTS, 0], [LIFTS + 0.4, 0.5], [PULL, 0.8], [LANDS, -0.2], [READS.from, 0.8], [READS.to, -0.8], [TICK + 0.1, -0.7], [OPEN, 0], [KNOWS.down, 0.6], [KNOWS.smirk, -0.4]] as [number, number][];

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
  const start = hump(PAY.from + 0.45, PAY.from + 0.62, AGAIN + 0.12);
  const cross = smooth(FEE.to, DROPS + 0.1, t);
  const knows = smooth(KNOWS.down, KNOWS.down + 0.35, t);
  const up = Math.min(1, UP.reduce((sum, { from, to }) => sum + smooth(from, from + 0.2, t) * (1 - smooth(to, to + 0.2, t)), 0));
  // The head goes down as the phone comes out, not before.
  const eyes = smooth(TAKES_OUT.from, TAKES_OUT.to, t), reads = eyes * (1 - up);
  return {
    eyes,
    reads,
    // Reading, the head goes where the phone is, whatever else there is to see.
    own: -reads,
    eyeX: track(EYE_X, t),
    eyeY: track(EYE_Y, t),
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
    lids: -0.14 * reads - 0.06 * typing - 0.12 * waiting + 0.36 * start - 0.26 * cross * (1 - knows) + 0.04 * knows,
    neck: BOWED * reads - 0.04 * pleased + 0.04 * waiting + track([[TICK, 0], [TICK + 0.13, 0.08], [TICK + 0.4, 0]], t) - 0.36 * start + 0.04 * cross * (1 - knows),
    // The brim goes up out of the way of its eyes.
    hat: BRIM_UP * reads,
    push: -0.2 * start + 0.1 * cross * (1 - knows),
    tilt: 0.2 * pleased + 0.12 * knows,
    bend: -0.16 * start + 0.08 * cross * (1 - knows),
    ears: 0.3 * pleased + 0.22 * waiting + 0.4 * start - 1.6 * cross + 1.6 * knows,
    hatUp: 0.2 * start,
    sway: 0.75 * tapping * Math.sin((t - READS.from) * 13) + 0.5 * pleased - 0.4 * cross + 0.6 * knows,
    raise: 0.25 * pleased + 0.3 * start - 0.35 * cross * (1 - knows),
    fan: 0.15 * pleased + 0.45 * start + 0.9 * cross * (1 - knows) + 0.25 * knows,
  };
}

/** The row of the big phone it looks at, or nothing: then it is with its own phone. */
export function sees(t: number) {
  return UP.find(({ from, to }) => t >= from && t < to) ?? null;
}

/** For the light its eyes have to be charged first. */
export function moodAt(t: number): Mood {
  if (LASER && t > PAY.from - 1.2 && t < FEE.to + 0.15) return t < PAY.from - 0.2 ? "notice" : "scan";
  return "calm";
}
