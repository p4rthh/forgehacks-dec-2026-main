import { clamp } from "../spring";
import type { Act } from "./pose";
import { mix, smooth, track, turning } from "./ease";

// The last screen, as a timetable: the fox sneaks in from the left with its magnifying glass, looks for something, finds the button and
// points at it, again and again. Only numbers in here. detective.ts puts them on the fox.

/** Seconds after it sets off. It stops and looks round, goes on, lifts the glass to its eye, and sees the button. */
export const BEATS = { stop: 1.85, left: 1.98, right: 2.5, go: 3.02, close: 4.06, peek: 4.2, peer: 4.62, see: 5.02, point: 5.36 } as const;

/** One step takes this long, and the foot is in the air for this much of it. After the stop it hurries: the second pair. */
const STEP = 0.35, SWING = 0.3, QUICK = 0.27, HOP = 0.23;
/** How far past the edge of the window it starts, so that not even the glass shows; and how far inside it stops first. Fox units. */
const HIDDEN = 2.7, INSIDE = 2.35;
/** Half as wide as it stands at each stop. The right foot (1) is the one further from the reader as it walks. */
const LANE = 0.2;

type Side = -1 | 1;
type Step = { side: Side; off: number; on: number; x: number; z: number; turn: number; heel: number };
/** Where it stands in the end: turned to the button, its weight between its feet. */
const HOME = { [-1]: { x: -0.36, z: 0.3, turn: 0.3 }, 1: { x: 0.62, z: 0.04, turn: 1.05 } } as const;

/** Where a foot is: the ball of the foot on the page, how high, which way it points, and how far its heel is up. */
export type Foot = { x: number; y: number; z: number; turn: number; heel: number };

export class Walk {
  readonly steps: Step[] = [];
  /** `reach` is how far it is from the left edge of the window to where it ends. */
  constructor(reach: number) {
    this.long = reach + HIDDEN;
    this.last = clamp(reach - INSIDE, 1.1, 2.6);
    const lands = [0, 1, 2, 3, 4].map((i) => 0.1 + (i + 1) * STEP).concat([0, 1, 2, 3].map((i) => BEATS.go + 0.2 + i * QUICK));
    lands.forEach((on, i) => {
      const side: Side = i % 2 ? -1 : 1, next = lands[i + 2] ?? Infinity, rests = i === 3 || i === 4, home = i > 6;
      // It lands ahead of the body and leaves the ground as far behind it.
      const middle = this.at(rests ? BEATS.stop + 0.3 : (on + Math.min(next - SWING, on + STEP * 2)) / 2);
      const own = HOME[side];
      this.steps.push({
        side, on, off: on - (i > 4 ? HOP : SWING),
        x: home ? own.x : middle + (i === 4 ? 0.68 : i === 3 ? -0.06 : 0.3),
        z: home ? own.z : -side * LANE + 0.04,
        turn: home ? own.turn : i === 4 ? 1.0 : 1.35,
        // Caught in the middle of a step: the foot behind stays on its toes.
        heel: i === 3 ? 0.42 : 0,
      });
    });
  }
  private long: number;
  private last: number;

  /** Where it is on its way, in fox units: 0 is where it ends. */
  at(t: number) {
    const first = turning(-0.5, -0.1, BEATS.stop - 0.5, BEATS.stop + 0.12, t), then = turning(BEATS.go - 0.08, BEATS.go + 0.25, BEATS.close - 0.4, BEATS.close + 0.1, t);
    return -this.last - (this.long - this.last) * (1 - first) + this.last * then;
  }

  foot(side: Side, t: number): Foot {
    const mine = this.steps.filter((s) => s.side === side), i = mine.findIndex((s) => t < s.on);
    // Before the first step of this foot, it stood a step further back.
    const now = i < 0 ? mine[mine.length - 1] : mine[i], stride = this.steps[2].x - this.steps[0].x;
    const from = i < 0 ? now : (mine[i - 1] ?? { ...now, x: now.x - stride });
    if (i < 0 || t <= now.off) {
      const heel = i < 0 ? now.heel * smooth(0, 0.2, t - now.on) : mix(from.heel * smooth(0, 0.2, t - from.on), 0.6, smooth(now.off - 0.16, now.off, t));
      return { ...(i < 0 ? now : from), y: 0, heel: Math.max(heel, 0.3 * (1 - smooth(0, 0.12, t - (i < 0 ? now.on : from.on)))) };
    }
    const k = (t - now.off) / (now.on - now.off), go = smooth(0, 1, k);
    return {
      x: mix(from.x, now.x, go), z: mix(from.z, now.z, go), turn: mix(from.turn, now.turn, go),
      // Up quickly, a moment over the spot, and down on its toes without a sound.
      y: 0.46 * Math.sin(Math.PI * k ** 0.85) ** 1.3,
      heel: track([[0, 0.6], [0.3, 0.75], [0.7, 0.05], [1, 0.3]], k),
    };
  }

  /** 1 while it walks, 0 while it stands. */
  moving(t: number) {
    return 1 - smooth(BEATS.stop - 0.2, BEATS.stop + 0.1, t) + smooth(BEATS.go - 0.1, BEATS.go + 0.2, t) * (1 - smooth(BEATS.close - 0.25, BEATS.close + 0.05, t));
  }
  /** Goes round once in two steps: at 0 the right foot comes down, half-way round the left. */
  phase(t: number) {
    const first = t < BEATS.stop + 0.4;
    return first ? (Math.PI * (t - 0.1 - STEP)) / STEP : Math.PI * (1 + (t - BEATS.go - 0.2) / QUICK);
  }
}

/** What the paw does at the button: jabs at these seconds, looks at the reader in between, then lets the arm sink and waits, with one more glance at the reader. */
type Round = { jabs: readonly number[]; look: readonly [number, number]; nod: number; down: number };
const ROUNDS: readonly Round[] = [
  { jabs: [0.06, 0.6, 2.2], look: [0.98, 1.74], nod: 1.3, down: 3.1 },
  { jabs: [0.3, 1.86, 2.26], look: [0.68, 1.5], nod: 1.1, down: 3.2 },
  { jabs: [0.26, 0.66], look: [1.14, 2.3], nod: 1.62, down: 2.7 },
];
/** Seconds between two rounds. They and the rounds are of different numbers, so it is a while before anything repeats. */
const RESTS = [2.1, 3.0, 2.5, 3.6] as const;

/** Where the pointing is, so many seconds after it saw the button. */
export function pointing(since: number) {
  let n = 0, t = since;
  for (;;) {
    const round = ROUNDS[n % ROUNDS.length], long = round.down + RESTS[n % RESTS.length];
    if (!(t >= long)) {
      // Up from its rest before the first jab. The very first time the arm comes from nowhere, so it is quicker.
      const up = n ? smooth(-0.1, 0.24, t) : 1, down = smooth(round.down, round.down + 0.7, t);
      let pull = 0, push = 0;
      for (const at of round.jabs) {
        pull += smooth(at - 0.3, at - 0.08, t) * (1 - smooth(at - 0.08, at + 0.04, t));
        push += smooth(at - 0.06, at + 0.05, t) * (1 - smooth(at + 0.1, at + 0.45, t));
      }
      const [a, b] = round.look, c = round.down + 0.95;
      return { n, up: up * (1 - down), pull, push, look: smooth(a, a + 0.2, t) * (1 - smooth(b, b + 0.2, t)) + smooth(c, c + 0.3, t) * (1 - smooth(c + 0.65, c + 0.95, t)), nod: smooth(round.nod - 0.12, round.nod, t) * (1 - smooth(round.nod, round.nod + 0.3, t)) };
    }
    t -= long;
    n++;
  }
}

/** How the glass is held: which way round the fox, how high, how far out, and how the handle leans. */
export type Hold = { round: number; high: number; out: number; lean: number };

const T = BEATS;
const blink = (at: number, t: number) => smooth(at - 0.06, at, t) * (1 - smooth(at + 0.05, at + 0.15, t));

/** How it stands without any of this: turned this far, its back leaning this far. Everything below is counted from facing the reader, upright. */
const STANDS = { yaw: -0.74, back: -0.16 } as const;

/** Everything it does with its body at a moment. `aim` is the way to the button: 0 to the right, π/2 straight up. */
export function searching(walk: Walk, t: number, aim: number) {
  const moving = walk.moving(t), phase = walk.phase(t), swing = Math.cos(phase) * moving, bob = Math.cos(phase * 2) * moving;
  const p = pointing(Math.max(0, t - T.point)), found = smooth(T.see, T.see + 0.16, t), points = smooth(T.point - 0.28, T.point + 0.02, t);
  const look = p.look * points, up = Math.sin(aim), rest = points * (1 - p.up);
  /** Small, dips first, then tall. */
  const dip = smooth(T.see - 0.06, T.see + 0.05, t) * (1 - smooth(T.see + 0.07, T.see + 0.2, t)), tall = smooth(T.see + 0.08, T.see + 0.22, t) * (1 - smooth(T.point + 0.1, T.point + 0.7, t));
  const low = 1 - smooth(T.see + 0.02, T.see + 0.24, t), peers = smooth(T.close - 0.05, T.peek + 0.12, t) * (1 - smooth(T.see, T.see + 0.2, t));
  const slow = Math.sin(t * 1.9);

  const yaw = track([[0, 1.2], [T.stop - 0.2, 1.18], [T.left + 0.2, 0.6], [T.right, 0.66], [T.right + 0.32, 0.92], [T.go + 0.2, 1.18], [T.close - 0.25, 1.1], [T.peek + 0.1, 0.34], [T.see, 0.34], [T.point, mix(0.66, 0.36, up)]], t);
  const button = mix(0.62, -0.02, up);
  const head = mix(track([[0, 1.0], [T.stop, 0.95], [T.left + 0.3, -0.62], [T.right - 0.08, -0.68], [T.right + 0.4, 1.22], [T.go, 1.26], [T.go + 0.3, 0.98], [T.close - 0.2, 0.92], [T.peek + 0.06, 0.28], [T.peer - 0.05, 0.24], [T.peer + 0.2, 0.42], [T.see, 0.42]], t), button, found);
  const eyes = track([[0, 0.05], [T.left - 0.16, 0.04], [T.left, -0.13], [T.right - 0.12, -0.12], [T.right + 0.02, 0.14], [T.go, 0.12], [T.go + 0.2, 0.05], [T.peek, -0.02], [T.peek + 0.1, -0.11], [T.peer - 0.12, -0.115], [T.peer + 0.02, 0.09], [T.see - 0.1, 0.1], [T.see, 0.145]], t);

  const bend = 0.3 * low + 0.02 * bob + 0.1 * peers + 0.14 * dip - 0.12 * tall + points * (0.09 + 0.1 * p.push - 0.09 * p.pull - 0.05 * look) * (1 - 0.7 * up);
  const act: Act = {
    yaw: yaw - STANDS.yaw - 0.09 * swing + points * (0.08 * p.push - 0.14 * p.pull - 0.12 * look),
    twist: 0.16 * swing + points * (0.12 * p.pull - 0.16 * p.push),
    x: points * (mix(0.12, -0.1, up) * p.up + 0.13 * p.push - 0.12 * p.pull - 0.07 * look),
    // Lowest just after a foot comes down, highest as the other passes it.
    lift: -0.1 * low - 0.045 * bob - 0.1 * peers - 0.2 * dip + 0.06 * tall - points * (0.05 + 0.04 * p.pull + 0.03 * p.push) - 0.02 * rest,
    bend,
    own: -0.92,
    // The back leans, the head does not.
    neck: 0.1 - 0.92 * (STANDS.back + bend) + 0.14 * low * (1 - peers) + 0.05 * bob - 0.02 * peers + 0.16 * dip - 0.1 * tall + mix(0, -0.2 * up, found) * (1 - look) + points * (0.06 * p.push + 0.18 * p.nod * look),
    neckTurn: head * (1 - look) + 0.08 * look - yaw,
    tilt: -0.05 * swing + 0.13 * hold(T.left + 0.1, T.right, t) - 0.12 * hold(T.right + 0.14, T.go + 0.1, t) + 0.1 * peers - 0.13 * look + found * mix(mix(0.07, 0.3, up), 0.2 * up, look),
    push: 0.1 * low + 0.12 * peers - 0.06 * tall + 0.04 * points * p.push,
    ears: -0.34 * low * (1 - hold(T.left, T.go, t)) - 0.12 * bob + 0.12 * hold(T.left + 0.1, T.go, t) - 0.5 * dip + 0.42 * tall + 0.1 * points - 0.16 * look,
    hat: 0.05 * low, hatUp: 0.12 * tall,
    collar: 0.35 * low, flare: 0.03 * moving + 0.03 * p.push * points,
    sway: 0.5 * swing + 0.35 * hold(T.left, T.right, t) - 0.3 * hold(T.right + 0.1, T.go, t) - 0.3 * points * p.push + 0.18 * points * slow,
    raise: -0.34 * low + 0.12 * bob + 0.36 * tall + 0.08 * points, curl: -0.2 * low, fan: 0.4 * tall + 0.16 * look,
    lids: -0.24 * low * (1 - peers) * (1 - 1.5 * hold(T.left, T.go - 0.1, t)) + 0.24 * peers + 0.22 * tall - 0.2 * look - 0.06 * rest - 1.1 * (blink(T.left + 0.02, t) + blink(T.right + 0.1, t) + blink(T.peek - 0.04, t)) - points * 1.1 * blink(2.2, (t - T.point) % 3.7),
    browL: 0.3 * peers + 0.8 * tall + 0.7 * look, browR: 0.7 * tall + 0.25 * look,
    smile: -0.5 * low + 0.7 * points + 0.5 * look, eyes: 1, reads: 0,
  };
  const glass: Hold = {
    round: track([[0, 1.25], [T.stop - 0.1, 1.2], [T.left + 0.3, -0.3], [T.right + 0.04, -0.36], [T.right + 0.38, 1.0], [T.go + 0.1, 1.06], [T.go + 0.4, 1.25], [T.close - 0.2, 1.1], [T.peek, 0.1], [T.see, 0], [T.point, -0.62]], t) + 0.16 * Math.sin(phase / 2) * moving,
    high: track([[0, 1.9], [T.stop - 0.1, 1.85], [T.left + 0.25, 2.1], [T.right, 2.08], [T.right + 0.3, 2.0], [T.go + 0.3, 1.9], [T.close - 0.15, 2.0], [T.peek, 2.7], [T.see, 2.7], [T.point + 0.05, 2.0]], t) + points * (p.n % 2 ? 0.42 : 0) + 0.05 * bob - 0.05 * points * p.push + 0.02 * points * slow,
    out: track([[0, 1.8], [T.stop, 1.75], [T.left + 0.25, 1.6], [T.right + 0.3, 1.7], [T.go + 0.3, 1.8], [T.peek, 1.7], [T.see, 1.6], [T.point, 1.5]], t),
    lean: track([[0, 0.6], [T.stop, 0.6], [T.left + 0.25, 0.1], [T.right, 0.1], [T.right + 0.3, 0.65], [T.go + 0.3, 0.6], [T.peek, 0.45], [T.see, 0.45], [T.point, -0.3]], t) + points * (p.n % 2 ? 0.45 : 0),
  };
  return {
    act, glass,
    gaze: { x: mix(mix(eyes, mix(0.13, 0.11, up), smooth(T.see + 0.2, T.see + 0.4, t)), -0.01, look), y: mix(-0.02 * low * (1 - peers), 0.045 * up, found) * (1 - look) },
    /** How far the glass is at its eye. */
    eye: smooth(T.close - 0.02, T.peek + 0.08, t) * (1 - smooth(T.see, T.see + 0.24, t)),
    /** The arm: how far it is up at the button, and how far run out. */
    arm: { up: points * mix(0.42, 1, p.up), out: 1 + 0.1 * p.push - 0.34 * p.pull - 0.1 * look, finger: smooth(T.see + 0.14, T.point - 0.02, t) },
    /** The free arm goes with it as it walks. */
    swing,
  };
}
const hold = (a: number, b: number, t: number) => smooth(a, a + 0.22, t) * (1 - smooth(b, b + 0.22, t));
