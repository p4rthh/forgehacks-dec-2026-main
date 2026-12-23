import { Quaternion, Vector3 } from "three";
import type { Rig } from "./rig";
import { BRIM, JOINTS, NOSE } from "./shapes";
import { clamp, easeInOut, hump, random, Spring } from "./spring";

export type Act = "glance" | "tip" | "dish" | "fan" | "collar" | "focus" | "dossier" | "sniff" | "scout" | "chuckle" | "curl";
/** What the fox is up to. Moods only change what the springs aim for, so they can switch at any time. */
export type Mood = "asleep" | "calm" | "notice" | "scan" | "solved" | "petted";

const ACTS: Record<Act, { seconds: number; often: number }> = {
  /** Eyes slide to the reader first, then the smirk. */
  glance: { seconds: 3.2, often: 1.2 },
  /** A slow dip of the hat, one ear folding with it. */
  tip: { seconds: 2.4, often: 1 },
  /** One ear turns like a dish, stops on something, and the eyes check it. */
  dish: { seconds: 3.4, often: 1 },
  /** The tail sweeps across and opens its plates in a wave. */
  fan: { seconds: 3.6, often: 1.2 },
  /** Shrugs, and the collar snaps up. */
  collar: { seconds: 1.9, often: 0.8 },
  /** The lens slides out and hunts for focus. */
  focus: { seconds: 2.6, often: 0.9 },
  /** The star: lifts a paw and reads two small pages of light. */
  dossier: { seconds: 6.2, often: 1.3 },
  /** Crouches and sniffs toward the words. */
  sniff: { seconds: 3.4, often: 0.9 },
  /** The ornament on the hat flies out, looks round, and comes home. */
  scout: { seconds: 6.4, often: 1.1 },
  /** Amused by something it will not tell you. */
  chuckle: { seconds: 2, often: 0.6 },
  /** Curls the end of the tail in and lets it out. */
  curl: { seconds: 3.2, often: 0.8 },
};
/** The body points at the text; the reader is off to its left. */
export const REST_YAW = -0.62;
/** Straight at the reader, seen from the body. */
const TO_READER = 0.56;
/** Where the hologram and the drone go, in the fox's own space turned back to face the page: x right, z to the reader. */
const PAGE_AT = { x: -1.5, y: 1.02, z: 1.3 };
const HOVER = { x: 1.3, y: 3.62, z: 1.1 };
/** Seconds the light takes from the tip of the tail to the ears. */
const CHARGE_UP = 0.85;

const ramp = (t: number, a: number, b: number) => easeInOut(clamp((t - a) / (b - a), 0, 1));

/** Moves the rig: breathing, blinking, looking, small acts. Knows nothing about the page. */
export class Fox {
  mood: Mood = "asleep";
  /** Lets an outside owner (a scan) hold back spontaneous behaviour. */
  busy = false;
  /** No small moves of its own at all, not even an ear. */
  quiet = false;
  /** Has the last word on the pose, after everything here has been written to the rig. */
  after: ((dt: number) => void) | null = null;
  /** While set, the only acts it does by itself. */
  only: Act[] | null = null;
  /** How it is holding its tail. */
  readonly tail = { sway: 0, lift: 0, curl: 0, fan: 0, t: 0 };

  private time = 0;
  private lookPoint: Vector3 | null = null;
  private glance = { yaw: 0, pitch: 0, until: 0 };
  private act: { name: Act; t: number; side: -1 | 1; hits: number } | null = null;
  /** The last few acts, so none comes back too soon. */
  private recent: Act[] = [];
  private nextAct = random(2.6, 4.2);
  private nextShift = 2;
  private nextFlick = random(1.5, 4);
  private blink = { t: 1, next: random(1.6, 3.5), again: false };
  private breath = 0;
  /** Time since the reading ended. It turns to the reader first and winks once it is there. */
  private solvedFor = 0;
  private charge = 0;
  private wary = 0;
  private dial = 0;
  private ripple = 2;
  private tailPhase = random(0, 6);

  private s = {
    gazeX: new Spring(0, 4.2, 1),
    gazeY: new Spring(0, 4.2, 1),
    yaw: new Spring(0.1, 0.8, 0.92),
    pitch: new Spring(-0.4, 0.85, 0.92),
    roll: new Spring(0.02, 0.75, 0.85),
    push: new Spring(0, 0.8, 0.95),
    low: new Spring(0, 0.8, 0.95),
    turn: new Spring(0, 0.45, 0.95),
    lean: new Spring(0, 0.4, 0.95),
    shrug: new Spring(0, 2.1, 0.45),
    hatDip: new Spring(0.16, 1.6, 0.65),
    hatHop: new Spring(0, 2.4, 0.45),
    earL: new Spring(-0.2, 2.8, 0.6),
    earR: new Spring(-0.2, 2.8, 0.6),
    earTurnL: new Spring(0, 1.8, 0.8),
    earTurnR: new Spring(0, 1.8, 0.8),
    lidL: new Spring(0, 2.6, 0.95),
    lidR: new Spring(0, 2.6, 0.95),
    browL: new Spring(0.3, 2.6, 0.8),
    browR: new Spring(0, 2.6, 0.8),
    smirk: new Spring(0.55, 1.8, 0.9),
    jaw: new Spring(0, 3, 0.7),
    nose: new Spring(0, 5, 0.5),
    pupil: new Spring(0.04, 2.4, 0.9),
    scan: new Spring(0, 2.6, 1),
    collar: new Spring(0, 2.6, 0.42),
    lensTurn: new Spring(0, 2.6, 0.7),
    lensOut: new Spring(0, 2.6, 0.7),
    display: new Spring(0, 1.8, 1),
    paw: new Spring(0, 1.15, 0.85),
    cover: new Spring(0, 2.2, 0.7),
    page: new Spring(0, 1.5, 1),
    tailSway: new Spring(0, 0.6, 0.7),
    tailLift: new Spring(-0.1, 0.7, 0.8),
    tailCurl: new Spring(0, 0.8, 0.75),
    tailFan: new Spring(0, 1.3, 0.62),
    awake: new Spring(0, 0.6, 1),
  };

  private scratch = new Vector3();
  private headAt = new Vector3();
  private source = new Vector3();
  private inverse = new Quaternion();

  constructor(readonly rig: Rig) {
    rig.root.rotation.y = REST_YAW;
  }

  /** Look at a point in the world, or at nothing in particular. */
  lookAt(point: Vector3 | null) {
    this.lookPoint = point;
  }

  /** In the middle of something, which should be allowed to finish. */
  get acting() {
    return this.act !== null;
  }

  play(name: Act) {
    this.stopAct();
    this.act = { name, t: 0, side: Math.random() < 0.5 ? -1 : 1, hits: 0 };
    this.recent = [name, ...this.recent].slice(0, 5);
    if (name === "fan") this.startRipple();
  }

  stopAct() {
    this.act = null;
    this.s.shrug.target = 0;
  }

  /** Caught being touched: the hat jumps, the plates bristle, and it gives you a look. */
  pet() {
    this.s.hatHop.kick(1.5);
    this.s.shrug.kick(-0.8);
    this.s.earL.kick(-2.4);
    this.s.earR.kick(-2.8);
    this.s.tailFan.kick(2.6);
  }

  /** Case closed: a slow dip of the hat, and the tail settles with a flick. */
  nod() {
    this.s.pitch.kick(-0.9);
    this.s.hatDip.kick(1.0);
    this.startRipple();
  }

  private startRipple() {
    this.ripple = 0;
  }

  private flickEar(side: -1 | 1) {
    (side < 0 ? this.s.earL : this.s.earR).kick(random(-6, -3.5));
    (side < 0 ? this.s.earTurnL : this.s.earTurnR).kick(random(3, 5));
  }

  private directionTo(point: Vector3) {
    this.rig.neck.getWorldPosition(this.headAt);
    this.headAt.y += 0.75;
    this.scratch.copy(point).sub(this.headAt).applyQuaternion(this.rig.root.getWorldQuaternion(this.inverse).invert());
    const { x, y, z } = this.scratch;
    return { yaw: Math.atan2(x, Math.max(z, 0.2)), pitch: Math.atan2(y, Math.hypot(x, z)) };
  }

  /** A point given as the reader sees it (right, up, toward them), in the root's space. */
  private facing({ x, y, z }: { x: number; y: number; z: number }) {
    const c = Math.cos(REST_YAW), s = Math.sin(REST_YAW);
    return this.scratch.set(x * c - z * s, y, x * s + z * c);
  }

  private nextOf() {
    // A pointer that is being watched rules out acts that look away from it.
    const may = (Object.keys(ACTS) as Act[]).filter((a) => (!this.only || this.only.includes(a)) && !(this.lookPoint && (a === "glance" || a === "dossier" || a === "sniff")));
    const fresh = may.filter((a) => !this.recent.includes(a));
    // With only a few to choose from, not the same one twice in a row is enough.
    const open = fresh.length ? fresh : may.filter((a) => a !== this.recent[0]);
    let at = Math.random() * open.reduce((sum, a) => sum + ACTS[a].often, 0);
    return open.find((a) => (at -= ACTS[a].often) <= 0) ?? open[0];
  }

  update(dt: number) {
    this.time += dt;
    const { s, rig, time } = this;
    const { mood } = this;
    const awake = mood !== "asleep";
    const free = awake && !this.busy;

    // Where to look
    let aim: { yaw: number; pitch: number };
    this.solvedFor = mood === "solved" ? this.solvedFor + dt : 0;
    if (mood === "solved") aim = { yaw: TO_READER - 0.04, pitch: 0.24 };
    else if (this.lookPoint) {
      aim = this.directionTo(this.lookPoint);
      this.glance.until = 0;
    } else {
      if (time > this.glance.until) this.pickGlance();
      aim = this.glance;
    }

    // Spontaneous life
    if (free && time > this.nextAct && !this.act) {
      const next = this.nextOf();
      this.play(next);
      this.nextAct = time + ACTS[next].seconds + random(1.8, 4.6);
    }
    if (this.quiet) {
      this.nextShift = Math.max(this.nextShift, time + 1.2);
      this.nextFlick = Math.max(this.nextFlick, time + 2.4);
    }
    if (time > this.nextShift) {
      s.lean.target = random(-1, 1) * 0.022;
      s.tailSway.target = random(-0.45, 0.35);
      s.tailLift.target = random(-0.12, 0.12);
      s.tailCurl.target = random(-0.3, 0.1);
      this.nextShift = time + random(2.5, 6);
    }
    if (awake && time > this.nextFlick) {
      this.flickEar(Math.random() < 0.5 ? -1 : 1);
      this.nextFlick = time + random(2.5, 7.5);
    }

    // How interesting the pointer is: it narrows its eyes at something close or quick.
    this.wary += (clamp((this.lookPoint ? 0.35 : 0) + Math.hypot(s.gazeX.velocity, s.gazeY.velocity) * 0.5, 0, 1) - this.wary) * (1 - Math.exp(-dt * 4));

    // The current act adds to whatever else is going on.
    const a = { yaw: 0, pitch: 0, roll: 0, gazeX: 0, gazeY: 0, dip: 0, lids: 0, earL: 0, earR: 0, earTurnL: 0, earTurnR: 0 };
    const b = { smirk: 0, brow: 0, dial: 0, lens: 0, push: 0, low: 0, jaw: 0, nose: 0, paw: 0, cover: 0, page: 0, read: 0, away: 0, fan: 0, sway: 0, curl: 0, lift: 0 };
    /** Keeps the head turned to `rest` whatever there is to look at. */
    let hold = 0, rest = 0.02;
    const act = this.act;
    if (act) {
      const { name, side } = act;
      act.t += dt;
      const t = act.t / ACTS[name].seconds;
      const h = hump(t, 0.24);
      /** Runs once, when the act passes this moment. */
      const at = (moment: number, index: number) => t >= moment && act.hits === index && (act.hits++, true);
      if (name === "glance") {
        // The head stays on the words. Only the eyes come round, and then the corner of the mouth.
        hold = hump(t, 0.12);
        rest = 0.12;
        a.gazeX = -0.07 * hump(t / 0.3, 0.4) + 0.24 * hump((t - 0.2) / 0.76, 0.12);
        a.lids = -0.16 * h;
        a.pitch = -0.05 * h;
        b.smirk = 0.6 * hump((t - 0.34) / 0.66, 0.22);
        b.brow = 0.5 * hump((t - 0.3) / 0.6, 0.3);
      } else if (name === "tip") {
        a.dip = 0.16 * h;
        a.pitch = -0.13 * h;
        a.roll = -0.05 * h;
        a.earR = -0.35 * h;
        a.lids = -0.12 * h;
        b.smirk = 0.4 * h;
      } else if (name === "dish") {
        // Turns past it, comes back, stops.
        const sweep = 1.25 * ramp(t, 0.06, 0.26) - 0.75 * ramp(t, 0.32, 0.44) + 0.28 * ramp(t, 0.5, 0.57) - 0.78 * ramp(t, 0.82, 0.98);
        if (side < 0) a.earTurnL = -sweep;
        else a.earTurnR = sweep;
        const checked = hump((t - 0.46) / 0.5, 0.2);
        a.gazeX = side * 0.09 * checked;
        a.yaw = side * 0.12 * checked;
        a.roll = side * -0.05 * h;
        a.lids = -0.1 * checked;
      } else if (name === "fan") {
        b.sway = -0.8 * ramp(t, 0, 0.3) + 1.25 * ramp(t, 0.3, 0.62) - 0.45 * ramp(t, 0.7, 1);
        b.fan = 0.55 * hump((t - 0.16) / 0.7, 0.3);
        a.yaw = 0.1 * h;
        b.smirk = 0.3 * h;
      } else if (name === "collar") {
        if (at(0.12, 0)) s.shrug.kick(-0.9);
        if (at(0.3, 1)) {
          s.collar.kick(13);
          s.shrug.kick(1.3);
        }
        // Chin up and back, so the collar shows.
        b.low = -1.1 * h;
        a.pitch = 0.17 * h;
        a.lids = -0.1 * h;
        a.roll = 0.05 * h;
      } else if (name === "focus") {
        // The rings go one way, past it, and come part of the way back.
        b.dial = 0.9 * ramp(t, 0.15, 0.42) - 0.45 * ramp(t, 0.5, 0.64);
        b.lens = h;
        a.lids = -0.12 * h;
        b.push = 0.06 * h;
        a.roll = 0.05 * h;
      } else if (name === "dossier") {
        // Paw up, cover open, page out; it reads down the page, stops at the row that differs, puts it away.
        b.paw = hump(t, 0.13);
        b.cover = hump((t - 0.09) / 0.86, 0.08);
        b.page = hump((t - 0.15) / 0.72, 0.12);
        b.read = ramp(t, 0.3, 0.5) * 0.7 + ramp(t, 0.64, 0.76) * 0.3;
        hold = hump(t, 0.12) * (1 - ramp(t, 0.66, 0.78));
        a.yaw = -0.16 * hold;
        a.pitch = -0.17 * hold;
        a.gazeY = -0.03 * hold + (0.03 - 0.05 * b.read) * hold;
        a.gazeX = -0.03 * hold;
        a.lids = 0.05 * hold;
        b.lens = 0.6 * b.page;
        b.brow = 0.8 * hump((t - 0.5) / 0.4, 0.2);
        b.smirk = 0.55 * hump((t - 0.6) / 0.4, 0.3);
      } else if (name === "sniff") {
        hold = hump(t, 0.16);
        b.low = 2.7 * hump(t, 0.26);
        b.push = 0.3 * hump(t, 0.26);
        a.yaw = -0.1 * h;
        a.pitch = 0.1 * h;
        const busy = hump((t - 0.24) / 0.5, 0.2);
        b.nose = busy * Math.sin(act.t * 21);
        b.jaw = 0.12 * busy * (0.5 + 0.5 * Math.sin(act.t * 10.5));
        a.lids = -0.14 * h;
        a.earL = a.earR = -0.16 * h;
        b.fan = 0.12 * h;
      } else if (name === "scout") {
        b.away = hump((t - 0.05) / 0.92, 0.2);
        // The tail leans out of its way.
        b.lift = -0.12 * b.away;
        // It watches it go, loses interest, and looks up again when it is back.
        const watch = hump((t - 0.1) / 0.3, 0.3) + 0.7 * hump((t - 0.78) / 0.22, 0.4);
        a.yaw = 0.32 * watch;
        a.pitch = 0.1 * watch;
        a.gazeX = 0.09 * watch;
        a.gazeY = 0.05 * watch;
        a.earR = 0.12 * watch;
        if (at(0.95, 0)) s.hatDip.kick(0.9);
      } else if (name === "chuckle") {
        const shake = hump((t - 0.1) / 0.6, 0.3) * Math.sin(act.t * 19);
        b.jaw = 0.16 * hump((t - 0.05) / 0.75, 0.2) + 0.035 * shake;
        a.pitch = 0.05 * h + 0.012 * shake;
        s.shrug.target = 0.1 * shake;
        b.smirk = 0.6 * h;
        a.lids = -0.24 * h;
      } else {
        b.curl = -0.8 * hump(t, 0.32);
        b.fan = 0.2 * hump((t - 0.4) / 0.5, 0.3);
        a.yaw = 0.08 * h;
      }
      if (t >= 1) {
        this.dial += b.dial;
        this.act = null;
        b.dial = 0;
        s.shrug.target = 0;
      }
    }

    // Eyes lead, the head follows only part of the way, the body comes last. It would rather look sideways than turn.
    const scanning = mood === "scan", notice = mood === "notice", solved = mood === "solved", petted = mood === "petted";
    const yaw = aim.yaw * (1 - hold) + rest * hold, pitch = aim.pitch * (1 - hold);
    const follow = this.lookPoint ? 0.74 : solved ? 0.86 : 0.62;
    s.yaw.target = clamp(yaw * follow + 0.13 + a.yaw, -0.42, 0.95) - s.turn.value;
    s.pitch.target = clamp(pitch * 0.7 - 0.10 + a.pitch, -0.32, 0.2);
    s.turn.target = clamp((yaw - 0.3) * 0.2, -0.16, 0.12);
    s.gazeX.target = clamp((yaw - s.yaw.value - s.turn.value) * 0.34 + a.gazeX, -0.13, 0.145);
    s.gazeY.target = clamp((pitch - s.pitch.value - 0.08) * 0.22 + a.gazeY, -0.05, 0.045);
    // It carries its head a little to one side.
    s.roll.target = 0.05 + a.roll - s.yaw.value * 0.07 + (solved ? 0.06 : 0);
    s.push.target = scanning ? 0.1 : notice ? 0.06 : solved ? -0.03 : b.push;
    s.low.target = scanning ? 0.8 : notice ? 0.45 : solved ? -0.2 : b.low;

    // Expression. One brow is always a little higher than the other.
    const locked = scanning || notice;
    const perk = notice ? 0.14 : scanning ? 0.1 : awake ? 0 : -0.3;
    s.earL.target = perk + a.earL;
    s.earR.target = perk + a.earR;
    // For a scan both ears swing round to the words and stay there.
    s.earTurnL.target = locked ? 0.1 : a.earTurnL;
    s.earTurnR.target = locked ? 0.22 : solved ? 0.2 : a.earTurnR;
    const wink = this.solvedFor > 0.6 && this.solvedFor < 1.25;
    const level = mood === "asleep" ? 0 : notice ? 0.98 : scanning ? 0.86 : petted ? 1 : solved ? 0.92 : 0.75 - this.wary * 0.12 + a.lids;
    // The wink at the end is the bare eye's; the lens keeps watching.
    s.lidL.target = wink ? 0 : level + 0.04;
    s.lidR.target = level;
    s.browL.target = scanning ? 0.1 : wink ? 0 : solved ? 0.9 : notice ? 0.8 : petted ? 1 : 0.5 + b.brow;
    s.browR.target = solved ? 0.6 : notice ? 0.4 : b.brow * 0.35;
    s.smirk.target = clamp(solved ? 1.15 : notice ? 0.3 : scanning ? 0.4 : petted ? 0.9 : 0.62 + b.smirk, 0, 1.2);
    s.jaw.target = b.jaw + (solved ? 0.07 * hump((this.solvedFor - 0.5) / 1.1, 0.3) : 0);
    s.nose.target = b.nose;
    s.pupil.target = notice ? 0.075 : scanning ? 0.0 : petted ? 0.08 : this.lookPoint ? 0.03 : 0.04;
    s.scan.target = scanning && this.charge > 0.9 ? 1 : 0;
    // Looking down it pushes the brim back, so its eyes stay in sight.
    s.hatDip.target = (awake ? Math.min(0, s.pitch.value + 0.08) * 0.6 : 0.16) + a.dip + (scanning ? 0.02 : solved ? 0.05 : 0);
    s.lensTurn.target = this.dial + b.dial;
    s.lensOut.target = scanning ? 1 : notice ? 0.5 : b.lens;
    s.display.target = scanning ? 1 : notice ? 0.7 : awake ? 0.35 + 0.65 * b.lens : 0;
    s.paw.target = b.paw;
    s.cover.target = b.cover;
    s.page.target = b.page;
    s.tailFan.target = scanning ? 0.16 : b.fan;
    s.awake.target = awake ? 1 : 0;

    // Small steps keep the stiff springs stable on slow frames.
    const steps = Math.ceil(dt / 0.008);
    for (let i = 0; i < steps; i++) for (const key in s) s[key as keyof typeof s].step(dt / steps);

    // Light climbs from the tip of the tail to the ears, and only then do the eyes turn.
    if (locked) this.charge = Math.min(1.12, this.charge + dt / CHARGE_UP);
    else if (this.charge > 0) this.charge = Math.max(0, this.charge - dt / 0.9);
    if (this.ripple < 2) this.ripple += dt / 1.15;

    // Blinking: seldom and slow. It does not miss much.
    const blink = this.blink;
    blink.t += dt;
    if (awake && !this.busy && time > blink.next) {
      blink.t = 0;
      blink.again = !blink.again && Math.random() < 0.18;
      blink.next = time + (blink.again ? 0.26 : random(2.6, 7));
    }
    const shut = blink.t < 0.07 ? blink.t / 0.07 : blink.t < 0.1 ? 1 : Math.max(0, 1 - (blink.t - 0.1) / 0.13);

    // Breath: a quicker in, a slower out, never quite the same depth
    this.breath += dt * (scanning ? 1.2 : 1.75) * (1 + 0.12 * Math.sin(time * 0.37));
    const air = Math.sin(this.breath + 0.4 * Math.sin(this.breath)) * (0.009 + 0.003 * Math.sin(time * 0.23));

    // Write everything to the rig
    const tall = air + s.shrug.value * 0.06;
    rig.torso.scale.set(1 - tall * 0.45 + air * 0.8, 1 + tall, 1 - tall * 0.45 + air * 0.8);
    // It folds at the hips: the chest goes down and forward, and the front legs bend to let it.
    rig.torso.rotation.set(s.low.value * 0.085, s.turn.value * 0.5, s.lean.value);
    rig.torso.position.set(0, -s.low.value * 0.012, 0);
    rig.root.position.x = -s.lean.value * 0.5;
    rig.neck.rotation.set(-s.pitch.value - air * 0.9 - s.low.value * 0.085, s.yaw.value + s.turn.value * 0.5, s.roll.value - s.lean.value, "YXZ");
    rig.neck.position.set(0, JOINTS.neck[1] - s.low.value * 0.055, JOINTS.neck[2] + s.push.value);
    // The head keeps its shape while the body breathes.
    rig.neck.scale.set(1 / rig.torso.scale.x, (1 + s.shrug.value * 0.03) / rig.torso.scale.y, 1 / rig.torso.scale.z);

    // Worn at an angle, lower over the far eye.
    rig.hat.rotation.set(s.hatDip.value + s.pitch.velocity * 0.012, 0, 0.05 - s.roll.velocity * 0.015);
    rig.hat.position.y = BRIM + Math.max(0, s.hatHop.value) * 0.9 - s.hatDip.value * 0.05;
    rig.earL.rotation.set(s.earL.value * 0.9, s.earTurnL.value, s.earL.value * 0.3);
    rig.earR.rotation.set(s.earR.value * 0.9, s.earTurnR.value, s.earR.value * -0.3);
    rig.jaw.rotation.x = Math.max(0, s.jaw.value);
    rig.nose.position.z = NOSE[2] + s.nose.value * 0.012;
    rig.nose.rotation.set(s.nose.value * 0.14, 0, 0);
    rig.collar.rotation.x = -s.collar.value * 0.4;
    rig.collar.scale.setScalar(1 + Math.max(0, s.collar.value) * 0.16);
    rig.lens.position.z = s.lensOut.value * 0.085;
    rig.legL.pose(0);
    rig.legR.pose(clamp(s.paw.value, 0, 1.05));
    rig.bracer(s.cover.value);

    this.tailPhase += dt * (scanning ? 0.7 : solved ? 2.4 : 1.1 + 0.35 * Math.sin(time * 0.31));
    this.tail.sway = s.tailSway.value * 0.8 + b.sway;
    this.tail.lift = s.tailLift.value + b.lift;
    this.tail.curl = s.tailCurl.value + b.curl;
    this.tail.fan = Math.max(0, s.tailFan.value) + air * 1.5;
    this.tail.t = this.tailPhase;
    rig.poseTail({
      ...this.tail,
      ripple: this.ripple,
      rippling: this.ripple < 1.4 ? 1 : 0,
    });

    // The scout drifts on its own slow curve while it is out.
    const out = this.facing({
      x: HOVER.x + 0.16 * Math.sin(time * 1.3) + 0.1 * Math.sin(time * 0.7),
      y: HOVER.y + 0.09 * Math.sin(time * 2.1),
      z: HOVER.z,
    });
    rig.drone(clamp(b.away, 0, 1), out, -REST_YAW - 0.5 + 0.9 * Math.sin(time * 0.9), 0.18 * Math.cos(time * 1.3));

    const { face } = rig;
    const lid = (value: number) => clamp(value * (1 - shut), 0, 1.05);
    face.uLids.value.set(lid(s.lidL.value), lid(s.lidR.value));
    face.uBrows.value.set(s.browL.value, s.browR.value);
    face.uGaze.value.set(s.gazeX.value, s.gazeY.value);
    face.uPupil.value = Math.max(0, s.pupil.value + 0.003 * Math.sin(time * 2.1));
    face.uSmirk.value = s.smirk.value;
    face.uScan.value = clamp(s.scan.value, 0, 1);
    face.uTime.value = time % 1300;
    face.uCharge.value = this.charge;
    face.uGlowing.value = clamp(s.awake.value, 0, 1);
    face.uDisplay.value = clamp(s.display.value, 0, 1);
    face.uDial.value = s.lensTurn.value;
    const lit = clamp((this.charge - 0.5) / 0.1, 0, 1);
    rig.lamps((0.62 + 0.14 * Math.sin(time * 1.15)) * face.uGlowing.value * (1 - lit) + 1.15 * lit, lit);
    this.read = b.read;
    this.after?.(dt);
  }

  private read = 0;

  /** Everything that hangs between moving parts. Call once world matrices are up to date. */
  settle() {
    const { rig, s } = this;
    rig.settle();
    rig.hologram.set(clamp(s.page.value, 0, 1), this.read, this.time, rig.projector(this.source), this.facing(PAGE_AT), -REST_YAW + 0.16);
  }

  /** Turns the lens to a new setting. */
  wind(by: number) {
    this.dial += by;
  }

  private pickGlance() {
    const roll = Math.random();
    // At the reader, along the text, or off to one side.
    if (roll < 0.55) this.glance = { yaw: TO_READER + random(-0.08, 0.1), pitch: random(0.0, 0.08), until: 0 };
    else if (roll < 0.82) this.glance = { yaw: random(-0.35, -0.05), pitch: random(-0.05, 0.16), until: 0 };
    else this.glance = { yaw: random(-0.1, 1), pitch: random(-0.12, 0.16), until: 0 };
    this.glance.until = this.time + random(1.8, 5);
  }
}

