import { Matrix4, type PerspectiveCamera, Quaternion, Vector3 } from "three";
import { HEAD_SCALE } from "../shapes";
import { CATCH, COIL, FLIGHT_EXTRA, LIFT, ON, THROW } from "./beats";
import { gathering, mix, smooth } from "./ease";

/** The headline stands this far behind the fox, so the hat is large in the paw and smaller in the letters. */
export const PLANE = -4.6;
/** From the middle of the hat to the blade, on the head. */
export const RADIUS = 1.2 * HEAD_SCALE;
/** In the air the hat is this much of its size: in the letters it is no higher than one line of them. */
const SMALL = 0.75;
/** Whole turns while it flies, always about as fast. */
const TURNS = 6 + Math.round(6 * FLIGHT_EXTRA);
/** The curve is written without the extra time: here it is caught, and on the head. */
const CAUGHT = CATCH - FLIGHT_EXTRA, WORN = ON - FLIGHT_EXTRA;
/** Who gets the extra time: each cut, so that the eye can follow the blade through the letters, the far turn, and the way home. */
const SHARES = { cut: 0.3, turn: 0.25, home: 0.15 };
/** In a cut the hat is seen edge on. Tipped this much, a little of its top shows. */
const TIP = 0.15;
/** About where the throwing arm begins. */
const SHOULDER = { x: 0, z: 0.45 };
/** Which way the fox's head is turned while it wears the hat. */
export const HOME_YAW = -0.62;

type Row = readonly number[];
/** A curve through its keys that never jumps in speed or in how the speed changes. `from` and `to` are its speeds at the ends. */
class Curve {
  private bends: number[][];
  constructor(readonly at: number[], private rows: Row[], from: Row = [], to: Row = []) {
    const n = at.length, size = rows[0].length;
    this.bends = rows.map(() => new Array(size).fill(0));
    for (let c = 0; c < size; c++) {
      const main: number[] = [], sup: number[] = [], right: number[] = [];
      for (let i = 0; i < n; i++) {
        const h0 = i ? at[i] - at[i - 1] : 0, h1 = i < n - 1 ? at[i + 1] - at[i] : 0;
        const d0 = i ? (rows[i][c] - rows[i - 1][c]) / h0 : from[c] ?? 0, d1 = i < n - 1 ? (rows[i + 1][c] - rows[i][c]) / h1 : to[c] ?? 0;
        const k = i ? h0 / main[i - 1] : 0;
        main.push(2 * (h0 + h1) - k * (sup[i - 1] ?? 0));
        sup.push(h1);
        right.push(6 * (d1 - d0) - k * (right[i - 1] ?? 0));
      }
      for (let i = n - 1; i >= 0; i--) this.bends[i][c] = (right[i] - (i < n - 1 ? sup[i] * this.bends[i + 1][c] : 0)) / main[i];
    }
  }
  read(t: number, out: number[]) {
    const { at, rows, bends } = this, last = at.length - 1;
    t = Math.min(at[last], Math.max(at[0], t));
    let i = 1;
    while (i < last && t > at[i]) i++;
    const h = at[i] - at[i - 1], a = (at[i] - t) / h, b = 1 - a;
    for (let c = 0; c < rows[0].length; c++)
      out[c] = a * rows[i - 1][c] + b * rows[i][c] + ((a * a * a - a) * bends[i - 1][c] + (b * b * b - b) * bends[i][c]) * ((h * h) / 6);
    return out;
  }
}

/** Where the headline is, in window pixels, with the page at its top. */
export type Target = { left: number; right: number; top: number; bottom: number; /** Where its middle line ends, 0..1 across. */ middle: number };
/** Where the blade is in the letters, in window pixels, and when. From right to left, or back. Always one straight line. */
export type Trace = { x: number; y: number; at: number }[];

const UP = new Vector3(0, 1, 0);

/** A flat sheet in space that holds one cut and everything the hat does near it. However the hat moves in it, the cut is straight. */
class Sheet {
  readonly along: Vector3;
  readonly up = new Vector3();
  /** Toward the reader, in the sheet. */
  readonly out = new Vector3();
  constructor(readonly start: Vector3, end: Vector3, eye: Vector3) {
    this.along = end.clone().sub(start);
    const d = this.along.clone().normalize(), ray = start.clone().add(end).multiplyScalar(0.5).sub(eye).normalize();
    this.up.crossVectors(d, ray).normalize();
    if (this.up.y < 0) this.up.negate();
    this.up.addScaledVector(ray, -TIP);
    this.up.addScaledVector(d, -d.dot(this.up)).normalize();
    this.out.crossVectors(d, this.up).normalize();
    if (this.out.z < 0) this.out.negate();
  }
  /** `u` along the cut, 0..1 over the words, and `off` toward the reader. */
  at(u: number, off: number) {
    return this.start.clone().addScaledVector(this.along, u).addScaledVector(this.out, off);
  }
}

/** The shape of a flight. All in shares of the words' box, and in the hat's radius. */
export type Plan = {
  /** How far down each cut is at the left and at the right end of the words. */
  first: readonly [number, number];
  second: readonly [number, number];
  /** How far in front of the letters it goes in, and behind them it comes out. */
  near: number;
  deep: number;
  /** The far turn: across, down, and how far behind the letters. */
  turn: readonly [number, number, number];
};

/** The way of the hat: off the head, back, through the headline, round behind it, through it again and home. */
export class Flight {
  /** Which part of the brim the far paw settles on the head, and the near one takes off it: angles round the hat, 0 in front. */
  readonly grips = [-1.15, 1.5] as const;
  readonly traces: [Trace, Trace] = [[], []];
  /** When the blade touches the first letter. */
  hit = 0;
  /** Through the headline from right to left, round behind it, and back. */
  private cut = { from: 0.83, to: 1.03 };
  private back = { from: 1.26, to: 1.46 };
  /** Where the flight slows down, and by how much. */
  private slows: { from: number; to: number; by: number }[] = [];
  private legs: Curve[] = [];
  private ups: { at: number; up: Vector3 }[] = [];
  private row: number[] = [];
  private ahead: number[] = [];
  private along = new Vector3();
  private lean = new Vector3();
  private spin = new Quaternion();

  get ready() {
    return this.legs.length > 0;
  }

  /** `camera` stands where it does on the first screen. `below`: the fox is under the headline, not beside it. */
  plan(camera: PerspectiveCamera, width: number, height: number, target: Target, below: boolean, shape?: Plan) {
    const p = new Vector3(), eye = camera.position;
    /** A point of the headline, 0..1 across and down. */
    const over = (u: number, v: number, off = 0) => {
      p.set((mix(target.left, target.right, u) / width) * 2 - 1, 1 - (mix(target.top, target.bottom, v) / height) * 2, 0.5).unproject(camera).sub(eye);
      return p.clone().multiplyScalar((PLANE + off - eye.z) / p.z).add(eye);
    };
    // Each cut goes through more than one line of the words: down toward the longer one.
    shape ??= target.middle > 0.85 ? { first: [0.12, 0.56], second: [0.97, 0.61], near: 0.95, deep: 1.25, turn: [-0.02, 0.45, -4] } : { first: [0.45, 0.1], second: [0.52, 0.86], near: 0.8, deep: 1.1, turn: [-0.02, 0.5, -4] };
    // On a narrow screen the words are further from the fox, and shorter.
    const CUT = (this.cut = below ? { from: 0.91, to: 1.07 } : { from: 0.83, to: 1.03 }), BACK = (this.back = below ? { from: 1.23, to: 1.39 } : { from: 1.26, to: 1.46 });
    // It slows down as it bites into the letters, is a little quicker behind them, and is back at full pace at the paw.
    const paces = [0, SHARES.cut / (CUT.to - CUT.from), SHARES.turn / (BACK.from - CUT.to), SHARES.cut / (BACK.to - BACK.from), SHARES.home / (CAUGHT - BACK.to), 0];
    this.slows = [[CUT.from, CUT.from + 0.06], [CUT.to - 0.03, CUT.to + 0.05], [BACK.from - 0.05, BACK.from + 0.03], [BACK.to - 0.02, BACK.to + 0.06], [CAUGHT - 0.08, CAUGHT]].map(([from, to], i) => ({ from, to, by: paces[i + 1] - paces[i] }));
    const all = this.late(CAUGHT);
    for (const slow of this.slows) slow.by *= FLIGHT_EXTRA / all;
    const { near, deep } = shape, r = RADIUS * SMALL;
    const [a, b] = [shape.first, shape.second].map(([v0, v1]) => new Sheet(over(0, v0), over(1, v1), eye));
    const beyond = (sheet: Sheet, off: number) => (Math.sqrt(Math.max(0, 1 - Math.min(1, off) ** 2)) * r + 0.25) / sheet.along.length();
    const a0 = a.at(1 + beyond(a, near), near * r), a1 = a.at(-beyond(a, deep) - 0.05, -deep * r);
    const b0 = b.at(-beyond(b, deep) - 0.05, -deep * r), b1 = b.at(1 + beyond(b, near), near * r);
    const speed = (from: Vector3, to: Vector3, time: number, k: number) => to.clone().sub(from).multiplyScalar(k / time);
    // Fastest in the letters, and still in the sheet as it leaves them.
    const span = CUT.to - CUT.from, into = speed(a0, a1, span, 1.1), leaves = speed(a0, a1, span, 0.8).addScaledVector(a.out, -9);
    const comes = speed(b0, b1, BACK.to - BACK.from, 0.8).addScaledVector(b.out, 9), goes = speed(b0, b1, BACK.to - BACK.from, 1.05);
    const rows = (...points: Vector3[]) => points.map((q) => q.toArray());

    // Off the head and down to the side on the arc of the arm. Then forward across the chest, faster and faster, and away.
    const coil = new Vector3(1.5, 1.85, 0.5), swing = [new Vector3(1.15, 1.77, 1.3), new Vector3(0.2, 1.75, 1.85), below ? new Vector3(-0.75, 2.25, 2.2) : new Vector3(-1.25, 2.3, 1.75)];
    const flies = below ? [over(0.8, 1.3, 1.6)] : [new Vector3(-2.35, 3.2, 0.75), new Vector3(-2.85, 3.42, -0.9), new Vector3(-2.98, 3.12, -2.5)];
    const caught = below ? new Vector3(-1.98, 2.3, 1.75) : new Vector3(-2.68, 2.3, 1.05), gives = below ? new Vector3(-1.8, 2.05, 1.7) : new Vector3(-2.5, 2.05, 1.3);
    const still = [0, 0, 0];
    const lands = gives.clone().sub(caught).multiplyScalar(1 / 0.07);
    /** Through all of these at an even pace. */
    const even = (from: number, to: number, points: Vector3[], first: Row, last: Row) => {
      let run = 0;
      const far = points.map((q, i) => (run += i ? q.distanceTo(points[i - 1]) : 0));
      return new Curve(far.map((d) => mix(from, to, d / run)), rows(...points), first, last);
    };
    const side = below ? [over(0.8, 1.15, 2.4), new Vector3(-2.0, 4.6, 1.8)] : [new Vector3(-3.45, 2.85, -1.9), new Vector3(-3.4, 2.6, -0.2)];
    /** From rest up to full speed at the release, and on at that speed: when it is at each of these. */
    const sped = (points: Vector3[]) => {
      let run = 0;
      const far = points.map((q, i) => (run += i ? q.distanceTo(points[i - 1]) : 0)), up = THROW - COIL, full = run / (up / 2 + CUT.from - THROW);
      return far.map((d) => (d < (full * up) / 2 ? COIL + Math.sqrt((2 * d * up) / full) : THROW + (d - (full * up) / 2) / full));
    };
    const thrown = [coil, ...swing, ...flies, a0];
    this.legs = [
      new Curve([LIFT, mix(LIFT, COIL, 0.28), mix(LIFT, COIL, 0.52), mix(LIFT, COIL, 0.77), COIL], rows(new Vector3(-0.25, 3.05, 0.8), new Vector3(0.1, 3.35, 0.95), new Vector3(0.85, 3.15, 1.0), new Vector3(1.45, 2.42, 0.75), coil), still, still),
      new Curve(sped(thrown), rows(...thrown), still, into.toArray()),
      new Curve([CUT.from, CUT.to], rows(a0, a1), into.toArray(), leaves.toArray()),
      new Curve([CUT.to, mix(CUT.to, BACK.from, 0.5), BACK.from], rows(a1, over(...shape.turn), b0), leaves.toArray(), comes.toArray()),
      new Curve([BACK.from, BACK.to], rows(b0, b1), comes.toArray(), goes.toArray()),
      even(BACK.to, CAUGHT, [b1, ...side, caught], goes.toArray(), lands.toArray()),
      new Curve([CAUGHT, CAUGHT + 0.05, mix(CAUGHT, WORN, 0.5), mix(CAUGHT, WORN, 0.72), WORN], rows(caught, gives, new Vector3(below ? -1.6 : -2.0, 3.3, below ? 1.75 : 1.4), new Vector3(below ? -0.8 : -1.0, 3.95, below ? 1.2 : 1.0), new Vector3(0, 3.4, 0.5)), lands.toArray(), still),
    ];
    const lies = (x: number, z: number) => new Vector3(x, 1, z).normalize();
    // Banked into the far turn, like anything that has to get round a bend.
    const bank = a.up.clone().add(b.up).normalize().addScaledVector(b0.clone().add(a1).multiplyScalar(0.5).sub(over(...shape.turn)).normalize(), 0.45).normalize();
    this.ups = [
      // It opens like a lid, away from the ears.
      { at: LIFT, up: lies(0, 0.1) },
      { at: mix(LIFT, COIL, 0.28), up: lies(0.5, 0.2) },
      { at: mix(LIFT, COIL, 0.52), up: lies(1.2, 0.4) },
      { at: mix(LIFT, COIL, 0.77), up: lies(0.7, 0.5) },
      { at: COIL, up: lies(0, 0.55) },
      { at: mix(COIL, THROW, 0.7), up: lies(0, 0.85) },
      { at: THROW, up: lies(-0.15, 0.7) },
      { at: CUT.from, up: a.up },
      { at: CUT.to, up: a.up },
      { at: mix(CUT.to, BACK.from, 0.5), up: bank },
      { at: BACK.from, up: b.up },
      { at: BACK.to, up: b.up },
      { at: CAUGHT, up: lies(-0.22, 0.35) },
      { at: mix(CAUGHT, WORN, 0.6), up: lies(0.12, 0.35) },
      { at: WORN, up: lies(0, 0.1) },
    ];

    // Where the blade is on the line of a cut, at its foremost.
    const c = new Vector3(), q = new Quaternion();
    this.pose(THROW - 1e-4, c, q);
    this.freed = this.loose;
    [a, b].forEach((sheet, k) => {
      const trace = this.traces[k], way = k ? 1 : -1, length = sheet.along.length(), when = k ? BACK : CUT;
      trace.length = 0;
      for (let t = this.when(when.from - 0.03), end = this.when(when.to + 0.06); t <= end; t += 1 / 960) {
        this.pose(t, c, q);
        c.sub(sheet.start);
        const s = c.dot(sheet.along) / length, off = Math.sqrt(Math.max(0, c.lengthSq() - s * s));
        const R = RADIUS * this.size(t);
        if (off >= R) continue;
        const u = (s + way * Math.sqrt(R * R - off * off)) / length;
        p.copy(sheet.start).addScaledVector(sheet.along, u).project(camera);
        const x = ((p.x + 1) / 2) * width, last = trace.at(-1);
        if (last && (x - last.x) * way <= 0) continue;
        trace.push({ x, y: ((1 - p.y) / 2) * height, at: t });
      }
    });
    this.hit = this.traces[0].find((q) => q.x <= target.right)?.at ?? 0;
  }

  /** How late it is by now, at a moment of its curve. */
  private late(own: number) {
    let sum = 0;
    for (const { from, to, by } of this.slows) sum += by * gathering(from, to, own);
    return sum;
  }
  /** When it gets to a moment of its curve. */
  private when = (own: number) => own + this.late(own);
  /** The moment of its curve it is at. */
  private own(t: number) {
    if (t <= this.cut.from) return t;
    if (t >= CATCH) return t - FLIGHT_EXTRA;
    let a = this.cut.from, b = CAUGHT;
    for (let i = 0; i < 24; i++) {
      const half = (a + b) / 2;
      if (this.when(half) < t) a = half;
      else b = half;
    }
    return (a + b) / 2;
  }
  /** When it was this far back on its way: as far as it flies in `ago` seconds at full pace. */
  before = (t: number, ago: number) => this.when(this.own(t) - ago);

  /** The hat at a moment, in the world. Its middle is where the brim meets the crown. */
  pose(t: number, at: Vector3, turn: Quaternion) {
    const { legs, row, ahead, lean, along, ups } = this;
    if (!legs.length) return;
    const own = this.own(t), leg = legs.find((l) => own < l.at[l.at.length - 1]) ?? legs[legs.length - 1];
    leg.read(own, row);
    leg.read(own + 0.002, ahead);
    along.set(ahead[0] - row[0], ahead[1] - row[1], ahead[2] - row[2]);
    if (along.lengthSq() < 1e-12) along.set(-1, 0, 0);
    along.normalize();
    at.set(row[0], row[1], row[2]);
    let i = 1;
    while (i < ups.length - 1 && own > ups[i].at) i++;
    lean.copy(ups[i - 1].up).lerp(ups[i].up, smooth(ups[i - 1].at, ups[i].at, own)).normalize();
    turn.setFromUnitVectors(UP, lean).multiply(this.spin.setFromAxisAngle(UP, this.round(t, row[0], row[2])));
  }

  /** How far round it is. Held, the same part of the brim stays by the shoulder. In the air it spins steadily; in a paw it stops. */
  private round(t: number, x: number, z: number) {
    const deg = Math.PI / 180, home = -Math.PI * 2 * TURNS + HOME_YAW;
    if (t < THROW) {
      let to = Math.atan2(SHOULDER.x - x, SHOULDER.z - z);
      if (to > 0) to -= Math.PI * 2;
      // First by the side it tips to, then round to the shoulder.
      this.loose = mix(mix(HOME_YAW, 1.15 - this.grips[1], smooth(LIFT, LIFT + 0.06, t)), to - this.grips[1], smooth(mix(LIFT, COIL, 0.45), mix(COIL, THROW, 0.6), t));
      return this.loose;
    }
    if (t < CATCH) return mix(this.freed, home + 163 * deg, (t - THROW) / (CATCH - THROW));
    return mix(home + 163 * deg, home, smooth(CATCH, ON, t));
  }
  private loose = 0;
  private freed = 0;

  /** How large it is. Most of it is distance; this is the rest, too slow to see. */
  size(t: number) {
    const own = this.own(t);
    return mix(1, SMALL, smooth(LIFT, mix(this.cut.from, this.cut.to, 0.6), own) * (1 - smooth(this.back.from, WORN, own)));
  }

  /** How far the hat is out of the head's hands: 0 worn, 1 on its own way. */
  static away = (t: number) => smooth(LIFT, LIFT + 0.08, t) * (1 - smooth(ON - 0.07, ON, t));

  /** Which way it is moving. Only right after `pose`. */
  get heading() {
    return this.along;
  }
}

/** The depth of the headline in the fox's own picture: a flat plane stays flat there, so three numbers say it all. */
export function planeDepth(camera: PerspectiveCamera, out: Vector3) {
  const [a, b, c] = [[0, 0], [4, 0], [0, 4]].map(([x, y]) => new Vector3(x, y, PLANE).project(camera));
  const m = new Matrix4().set(a.x, a.y, 1, 0, b.x, b.y, 1, 0, c.x, c.y, 1, 0, 0, 0, 0, 1).invert();
  return out.set(a.z, b.z, c.z).applyMatrix4(m);
}
