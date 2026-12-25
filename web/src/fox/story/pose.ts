import { Matrix4, Quaternion, Vector2, Vector3 } from "three";
import { REST_YAW } from "../fox";
import type { Leg, Rig } from "../rig";
import { HEAD_SCALE, HIND, WRIST } from "../shapes";
import { Spring } from "../spring";
import { CATCH, CLEAR, COIL, GRAB, LIFT, ON, RELEASE, SLIDE, THROW, WIND } from "./beats";
import { mix, smooth, track, turning } from "./ease";
import { Flight, RADIUS } from "./flight";
import { HELD } from "./handset";
import type { Lean } from "./lean";
import { Reach } from "./limb";

const TURN = Math.PI * 2;
/** Whole turns in the roll. */
const TURNS = 2;
/** What it turns about when it is a ball, in the fox's own space, and how it moves over the floor. */
const BALL = { y: 1.08, z: 1 };

/** Each part follows the clock at its own pace, which is where the weight comes from: how fast, and how damped. */
const PACE = {
  yaw: [3.4, 0.9], x: [4, 1], z: [4, 1], lift: [9, 1], bend: [4.6, 0.62], twist: [4, 0.8],
  neck: [4.4, 0.7], neckTurn: [4, 0.8], tilt: [3.2, 0.7], push: [4.5, 0.8], own: [5, 1],
  ears: [3.2, 0.5], hat: [3, 0.45], hatUp: [3.4, 0.5], collar: [3.2, 0.45], flare: [2.2, 0.38],
  sway: [1.7, 0.5], raise: [1.8, 0.5], curl: [1.8, 0.55], fan: [2.6, 0.45], wrap: [3.6, 0.8],
  lidL: [6, 1], lidR: [6, 1], jaw: [6, 0.8],
  throws: [8, 1], catches: [8, 1], tuft: [4.2, 0.42], tuck: [6, 0.9], far: [5, 0.8],
  pitch: [6, 0.85], plant: [7, 1], hand: [3.4, 0.75],
  // In front of the big phone.
  grip: [4.4, 0.72], tapL: [11, 0.7], tapR: [9, 0.6], pull: [8, 0.9], browL: [3.6, 0.6], browR: [3.6, 0.6], smile: [2.6, 0.8], lids: [6, 0.9],
  eyes: [5, 1], reads: [5, 1], eyeX: [9, 1], eyeY: [9, 1],
} as const;
type Channel = keyof typeof PACE;
type Targets = Record<Channel, number>;
/** What only the film asks for. */
const NOTHING = { grip: 0, tapL: 0, tapR: 0, pull: 0, browL: 0, browR: 0, smile: 0, lids: 0, eyes: 0, reads: 0, eyeX: 0, eyeY: 0 };

/** Standing, the hips swing in under the chest: this far, in radians, and this high off the floor. */
const UPRIGHT = { pitch: -0.62, bend: 0.46, lift: 1.66 };

/** What the body aims for at a moment of the throw (`t`, seconds) and of the roll (`r`, 0..1). */
function targets(t: number, r: number): Targets {
  const sly = smooth(0, 0.1, t) * (1 - smooth(COIL, THROW, t)), off = smooth(LIFT, LIFT + 0.06, t) * (1 - smooth(ON - 0.08, ON, t));
  const follows = smooth(THROW, THROW + 0.1, t) * (1 - smooth(CATCH - 0.05, ON, t));
  // Stillness: nothing moves until the blocks do. Then the smile.
  const pleased = smooth(ON + 0.06, SLIDE + 0.05, t) * (1 - smooth(CLEAR - 0.5, CLEAR, t));
  const shoot: Targets = {
    // Coiled away from the headline over its back paw. Then the weight goes forward and the whole body after it.
    yaw: track([[0, -0.62], [GRAB, -0.6], [LIFT, -0.46], [WIND, -0.16], [COIL, -0.14], [THROW - 0.02, -1.12], [THROW + 0.2, -1.04], [CATCH - 0.25, -0.86], [CATCH - 0.04, -0.92], [CATCH + 0.08, -0.66], [ON, -0.72], [CLEAR, -0.8]], t),
    x: track([[0, 0], [LIFT, 0.05], [WIND, 0.22], [COIL, 0.23], [THROW, -0.4], [THROW + 0.3, -0.24], [CATCH - 0.06, -0.38], [CATCH + 0.07, 0.12], [ON + 0.02, 0]], t),
    z: 0,
    lift: 0,
    bend: track([[0, 0], [GRAB - 0.02, 0.12], [LIFT, 0.04], [WIND, -0.2], [COIL, -0.21], [THROW + 0.01, 0.36], [THROW + 0.3, 0.12], [CATCH - 0.06, 0.24], [CATCH + 0.08, -0.14], [ON - 0.01, 0.12], [ON + 0.12, 0]], t),
    twist: 0,
    neck: track([[0, 0], [GRAB - 0.02, 0.22], [LIFT, 0.1], [WIND, -0.08], [COIL, -0.08], [THROW, -0.16], [CATCH - 0.2, -0.08], [ON - 0.06, 0], [ON + 0.01, 0.2], [ON + 0.16, 0.02]], t),
    // Its eyes never leave the headline while the body turns away.
    neckTurn: track([[0, 0], [LIFT, 0], [WIND, -0.5], [COIL, -0.52], [THROW, 0], [CLEAR, 0]], t),
    // Its head leans into the paw that takes the hat.
    tilt: track([[0, 0], [GRAB - 0.01, -0.26], [LIFT, -0.1], [WIND, 0.08], [THROW, 0], [ON - 0.06, 0.1], [ON + 0.1, 0]], t),
    push: track([[0, 0], [WIND, -0.1], [COIL, -0.1], [THROW + 0.01, 0.2], [THROW + 0.3, 0.06], [CATCH, 0.04], [ON, 0]], t),
    own: 1,
    // Flat while the hat goes off and on, blown back in the throw, free in between.
    ears: track([[GRAB, 0], [LIFT, -1.0], [LIFT + 0.07, -1.1], [WIND, -0.2], [THROW, -0.5], [THROW + 0.16, 0.1], [CATCH - 0.02, 0.05], [CATCH + 0.09, -1.0], [ON - 0.02, -0.6], [ON + 0.14, 0]], t),
    hat: track([[0, 0], [GRAB - 0.02, 0.14], [LIFT, 0], [ON - 0.02, 0], [ON + 0.03, 0.14], [ON + 0.16, 0]], t),
    hatUp: 0,
    collar: track([[COIL, 0], [THROW + 0.02, 0.8], [THROW + 0.3, 0]], t),
    flare: track([[LIFT, 0], [WIND, 0.03], [THROW + 0.03, 0.18], [THROW + 0.3, 0.01], [CLEAR, 0]], t),
    // The tail swings against the throw, and again against the catch.
    sway: track([[0, 0], [GRAB, 0.1], [WIND, -0.7], [COIL, -0.72], [THROW + 0.03, 0.95], [THROW + 0.35, 0.2], [CATCH - 0.05, 0.4], [CATCH + 0.1, -0.35], [ON + 0.1, 0]], t),
    raise: track([[0, 0], [WIND, 0.25], [THROW + 0.03, -0.25], [CATCH - 0.05, 0.1], [CATCH + 0.09, 0.2], [ON + 0.1, 0]], t),
    curl: track([[0, 0], [WIND, -0.25], [THROW + 0.02, 0.15], [THROW + 0.3, 0]], t),
    fan: 0.12 * sly + track([[COIL, 0], [THROW + 0.02, 0.7], [THROW + 0.35, 0.08], [CATCH, 0.1], [CATCH + 0.07, 0.4], [ON + 0.12, 0]], t),
    wrap: 0,
    lidL: 1 - 0.45 * sly - 0.25 * pleased + 0.05 * follows,
    lidR: 1 - 0.34 * sly - 0.2 * pleased + 0.05 * follows,
    jaw: 0,
    throws: smooth(0.03, GRAB - 0.03, t) * (1 - smooth(THROW + 0.09, THROW + 0.26, t)),
    catches: smooth(CATCH - 0.3, CATCH - 0.1, t) * (1 - smooth(ON + 0.02, ON + 0.16, t)),
    tuft: off,
    tuck: 0,
    far: 0,
    pitch: 0,
    plant: 0,
    hand: 0,
    ...NOTHING,
    browR: 0.6 * sly,
    smile: 0.8 * sly + 0.7 * follows + 1.2 * pleased,
  };
  if (r <= 0) return shoot;
  const roll: Targets = {
    yaw: track([[0, -0.8], [0.2, -1.12], [0.66, -1.18], [0.96, -0.74]], r),
    x: track([[0, 0], [0.13, 0.3], [0.36, 0.7], [0.66, 0.7], [0.96, 0.1]], r),
    z: track([[0.1, 0], [0.45, 0.5], [0.9, 0]], r),
    // One leap, down onto its back, over, and up onto its hind legs. The legs give a little before they push.
    lift: track([[0.12, 0], [0.34, 0.86], [0.64, 0.82], [0.8, 1.3], [0.87, 1.42], [1, UPRIGHT.lift]], r),
    bend: track([[0, 0.05], [0.12, 0.55], [0.34, 1.3], [0.68, 1.3], [0.86, 0.92], [1, UPRIGHT.bend]], r),
    twist: 0,
    neck: track([[0, 0], [0.1, -0.12], [0.36, 1.1], [0.66, 1.1], [0.88, -0.2], [1, -0.1]], r),
    neckTurn: 0,
    tilt: 0,
    push: track([[0.14, 0], [0.34, -0.1], [0.7, -0.1], [0.92, 0.04]], r),
    own: track([[0.04, 1], [0.24, 0], [0.76, 0], [0.96, 1]], r),
    ears: track([[0.04, 0], [0.34, -1.3], [0.72, -1.25], [0.94, 0.05]], r),
    hat: track([[0.05, 0], [0.24, 0.12], [0.76, 0.12], [0.96, 0]], r),
    hatUp: track([[0.12, 0], [0.22, 0.12], [0.36, 0], [0.8, 0], [0.89, 0.12], [1, 0]], r),
    collar: track([[0.1, 0], [0.26, 0.9], [0.76, 0.6], [0.95, 0]], r),
    flare: track([[0.08, 0.02], [0.24, 0.16], [0.42, 0.05], [0.74, 0.06], [0.88, 0.2], [1, 0.03]], r),
    sway: track([[0, 0], [0.14, 0.4], [0.32, 0], [0.76, 0], [0.9, -0.5], [1, -0.15]], r),
    // Upright, the tail starts lower down: it has to climb more to balance the body.
    raise: track([[0, 0], [0.12, -0.2], [0.3, 0], [0.62, 0], [0.8, 1.25], [1, 0.62]], r),
    curl: track([[0.76, 0], [1, 0.1]], r),
    fan: track([[0.1, 0], [0.22, 0.5], [0.36, 0], [0.74, 0], [0.87, 0.75], [1, 0.12]], r),
    wrap: track([[0.1, 0], [0.3, 1], [0.6, 1], [0.78, 0]], r),
    lidL: track([[0.14, 1], [0.3, 0.5], [0.72, 0.5], [0.9, 1]], r),
    lidR: track([[0.14, 1], [0.3, 0.5], [0.72, 0.5], [0.9, 1]], r),
    jaw: 0,
    throws: 0,
    catches: 0,
    tuft: 0,
    tuck: track([[0.08, 0], [0.27, 1], [0.7, 1], [0.88, 0]], r),
    far: track([[0.7, 0], [0.88, 1]], r),
    pitch: track([[0.66, 0], [0.97, UPRIGHT.pitch]], r),
    plant: track([[0.7, 0], [0.86, 1]], r),
    hand: track([[0.78, 0], [0.98, 1]], r),
    ...NOTHING,
  };
  const on = smooth(0, 0.1, r);
  for (const key in roll) roll[key as Channel] = mix(shoot[key as Channel], roll[key as Channel], on);
  return roll;
}

/** What a scene adds to how the fox stands. */
export type Act = Partial<Record<Channel, number>>;
/** A scene that puts the paws where it wants them itself. All in the world, but for `at`, `pole` and `turn` of an arm: those are in the chest's space. */
export interface Guide {
  foot(side: -1 | 1, at: Vector3, turn: Quaternion): void;
  /** Returns how far the arm runs out, or 0 to leave it as it is. */
  arm(side: -1 | 1, leg: Leg, at: Vector3, pole: Vector3, turn: Quaternion, toChest: Matrix4): number;
}
/** The same, and on top of it what the scene asks for. */
function aims(t: number, r: number, act: Act | null) {
  const to = targets(t, r);
  for (const key in act) to[key as Channel] += act[key as Channel] ?? 0;
  return to;
}

/** It gathers speed as it goes over, and comes out of the last turn onto its feet. */
const spinAt = (r: number) => TURN * TURNS * turning(0.1, 0.32, 0.6, 0.92, r);

/** Where the front paws go, in the space of the chest. Mirrored for the other side. */
const TUCK = new Vector3(0.26, 0.98, 0.72);
/** Standing: one paw on the hip, the other hanging ready. */
const ON_HIP = new Vector3(0.7, 0.66, 0.22), AT_SIDE = new Vector3(0.86, 0.5, 0.08);
/** Where the hind feet stand on the floor, facing the text: how far apart, and how far ahead. Folded, they sit by the belly. */
const FEET = { x: 0.36, near: 0.02, far: 0.3 }, FOLDED = new Vector3(0.5, 0.2, 0.02);
const LONGER = 1.32;
/** Where its eyes are when they are on its own phone, and how far they go across it. */
const EYES = { x: -0.19, y: -0.135, wide: 0.035, high: 0.025 };
const ANKLE = 0.255 * HIND.foot;
const POLE_DOWN = new Vector3(0.35, -0.8, -0.5), POLE_BACK = new Vector3(0.25, -0.1, -1);
const POLE_FRONT = new Vector3(0.12, 0.2, 1);

/** An arm runs out this much further to reach the hat, as its pistons let it, and the paw closes this far inside the brim. */
const REACH = 1.75, FOLLOWS = 1.65, GRIP = 0.17, CLEAR_OF_HEAD = 1.3;

/** Puts the fox through the hat throw, the roll and what it does in front of the big phone. Everything else it does carries on underneath. */
export class Stunt {
  private s = Object.fromEntries((Object.keys(PACE) as Channel[]).map((k) => [k, new Spring(0, PACE[k][0], PACE[k][1])])) as Record<Channel, Spring>;
  private weight = 0;
  private spun = 0;
  private clock = 0;
  guide: Guide | null = null;
  private gaze = new Vector2();
  /** Where they are when it looks up at the big phone: beside it, or above it on a narrow screen. */
  readonly across = new Vector2(-0.2, -0.03);
  /** Has a say in where body, arms and feet go while the fox leans on something. */
  lean: Lean | null = null;
  private near = new Reach();
  private far = new Reach();
  private yaw = new Quaternion();
  private turn = new Quaternion();
  private flat = new Quaternion();
  private hold = new Quaternion();
  private own = new Quaternion();
  private p = new Vector3();
  private at = new Vector3();
  private pole = new Vector3();
  private dir = new Vector3();
  private a = new Vector3();
  private b = new Vector3();
  private c = new Vector3();
  private m = new Matrix4();
  private toChest = new Matrix4();
  private hind = new Reach(new Vector3(...HIND.knee), new Vector3(...WRIST).multiplyScalar(HIND.shin));
  private toTorso = new Matrix4();
  private seen = new Matrix4();
  private standing = false;
  /** The hat in the world, on its own way or on the head. */
  readonly hat = new Vector3();
  private hatTurn = new Quaternion();
  private head = new Vector3();
  private headTurn = new Quaternion();
  private unit = new Vector3(1, 1, 1);
  /** How far its head has turned after the hat, sideways and down. */
  private look = new Vector2();
  /** The hat as it sits on the head. */
  private worn = new Matrix4();
  /** It has not let go of the fox yet. */
  get busy() {
    return this.weight > 0;
  }
  /** How far off the floor it is. */
  get lift() {
    return this.s.lift.value;
  }
  constructor(private rig: Rig, private flight: Flight) {
    this.snap(0, 0, null);
  }

  /** Straight to the pose of this moment, without the way there. */
  snap(t: number, r: number, act: Act | null) {
    const to = aims(t, r, act);
    for (const key in to) {
      const spring = this.s[key as Channel];
      spring.value = spring.target = to[key as Channel];
      spring.velocity = 0;
    }
    // Back to rest it keeps a trace, so that the next frame still puts everything away.
    this.weight = t > 0 || r > 0 ? 1 : Math.min(this.weight, 1e-3);
  }

  /** What the hat does to the body when it leaves the paw, comes back to it, and lands on the head. */
  feel(moment: "throw" | "catch" | "on") {
    const { s } = this;
    if (moment === "throw") (s.flare.kick(0.5), s.ears.kick(-1.6), s.fan.kick(2));
    else if (moment === "catch") (s.x.kick(0.5), s.bend.kick(-0.7), s.yaw.kick(0.5), s.ears.kick(-1.4), s.fan.kick(2.4), s.neck.kick(-0.6));
    else (s.bend.kick(0.6), s.neck.kick(0.9), s.flare.kick(0.3), s.ears.kick(-1.2));
  }

  /** Runs after the fox has posed itself. `tail` is how it was holding its tail. */
  apply(dt: number, t: number, r: number, act: Act | null, tail: { sway: number; lift: number; curl: number; fan: number; t: number }) {
    const { s, rig } = this;
    const to = aims(t, r, act);
    for (const key in to) s[key as Channel].target = to[key as Channel];
    // The throw is over in no time, so its body is quicker than the one that waits and points.
    const quick = r > 0 || act ? 1 : mix(2, 1, smooth(SLIDE, RELEASE, t));
    const steps = Math.ceil((dt * quick) / 0.006);
    for (let i = 0; i < steps; i++) for (const key in s) s[key as Channel].step((dt * quick) / steps);
    const resting = t <= 0 && r <= 0;
    this.weight = Math.min(1, Math.max(0, this.weight + (resting ? -dt / 0.35 : dt / 0.16)));
    const w = smooth(0, 1, this.weight);
    if (!w) {
      this.lean?.dress(this.seen);
      rig.root.rotation.set(0, REST_YAW, 0);
      rig.root.position.y = rig.root.position.z = 0;
      rig.bend(0);
      rig.chest.rotation.y = 0;
      rig.flare(0);
      if (this.standing) rig.stand((this.standing = false));
      for (const leg of [rig.legL, rig.legR]) leg.shoulder.scale.setScalar(1);
      // The lean makes the upper arm slimmer.
      rig.legL.shoulder.children[0].scale.setScalar(1);
      this.wear(0);
      this.look.set(0, 0);
      return;
    }
    const v = (key: Channel) => s[key].value;

    // The whole body, turning about the middle of the ball.
    this.spun = spinAt(r);
    this.yaw.setFromAxisAngle(this.a.set(0, 1, 0), mix(rig.root.rotation.y, v("yaw"), w));
    const pitch = v("pitch") * w;
    this.turn.setFromAxisAngle(this.a.set(1, 0, 0), this.spun + pitch);
    const sway = rig.root.position.x;
    rig.root.quaternion.copy(this.yaw).multiply(this.turn);
    this.p.set(0, BALL.y, BALL.z).applyQuaternion(rig.root.quaternion);
    this.at.set(0, 0, BALL.z).applyQuaternion(this.yaw);
    rig.root.position.set(sway + this.at.x - this.p.x + v("x") * w, BALL.y - this.p.y + Math.max(0, v("lift")) * w, this.at.z - this.p.z + v("z") * w);
    this.lean?.tip(rig.root);
    const bend = v("bend") * w;
    rig.bend(bend);
    // The shoulders against the hips.
    rig.chest.rotation.y = v("twist") * w;
    rig.flare(Math.max(-0.02, v("flare")) * w);

    // The head: its own looking about, and what the stunt asks of it.
    const own = mix(1, v("own"), w), { neck } = rig;
    this.own.copy(neck.quaternion).slerp(this.hold.identity(), 1 - own);
    // Its own looking is meant for a straight back.
    this.flat.setFromAxisAngle(this.a.set(1, 0, 0), (v("neck") - (bend + pitch) * own) * w);
    this.turn.setFromAxisAngle(this.a.set(0, 0, 1), v("tilt") * w);
    neck.quaternion.copy(this.flat).multiply(this.own).multiply(this.turn);
    // While the hat is away its head goes after it. Where the hat was a moment ago: a head is slower than a hat.
    const after = r > 0 ? 0 : smooth(THROW, THROW + 0.08, t) * (1 - smooth(CATCH, CATCH + 0.1, t));
    if (after > 0) {
      this.a.copy(this.hat).sub(this.head);
      const ahead = Math.max(this.a.z, 2.6), turned = Math.atan2(this.a.x, ahead) - mix(REST_YAW, v("yaw"), w);
      const down = -Math.atan2(this.a.y - 0.3, Math.hypot(this.a.x, ahead)), soon = 1 - Math.exp(-dt * 24);
      this.look.x += (Math.min(0, Math.max(-0.5, turned * 0.75)) - this.look.x) * soon;
      this.look.y += (Math.min(0.3, Math.max(-0.3, down * 0.7)) - this.look.y) * soon;
    } else this.look.multiplyScalar(Math.exp(-dt * 24));
    neck.quaternion.premultiply(this.turn.setFromAxisAngle(this.a.set(1, 0, 0), this.look.y * after * w));
    neck.quaternion.premultiply(this.turn.setFromAxisAngle(this.a.set(0, 1, 0), (v("neckTurn") - v("twist") + this.look.x * after) * w));
    // Turned away from what it looks at, its eyes stay on it.
    rig.face.uGaze.value.x -= v("neckTurn") * 0.3 * w;
    // On the little screen, and never quite still; or over at the big one. From the side, eyes held straight ahead would
    // seem to be on the reader.
    this.clock += dt;
    const beat = this.clock / 0.9, dart = (n: number) => Math.sin(Math.floor(beat) * n) * 0.35;
    this.gaze.set(EYES.x + EYES.wide * (v("eyeX") + dart(12.9)), EYES.y + EYES.high * (v("eyeY") + dart(78.2)));
    this.gaze.lerp(this.across, 1 - Math.min(1, Math.max(0, v("reads"))));
    rig.face.uGaze.value.lerp(this.gaze, Math.min(1, Math.max(0, v("eyes"))) * w);
    neck.position.z += v("push") * w;
    rig.hat.rotation.x += v("hat") * w;
    rig.hat.position.y += Math.max(0, v("hatUp")) * w;
    rig.earL.rotation.x += v("ears") * w;
    rig.earR.rotation.x += v("ears") * 0.92 * w;
    rig.collar.rotation.x -= v("collar") * 0.4 * w;
    const lids = rig.face.uLids.value;
    lids.set(lids.x * mix(1, v("lidL") + v("lids"), w), lids.y * mix(1, v("lidR") + v("lids"), w));
    const brows = rig.face.uBrows.value;
    brows.set(brows.x + v("browL") * w, brows.y + v("browR") * w);
    rig.face.uSmirk.value = Math.min(1.75, Math.max(-0.35, rig.face.uSmirk.value + v("smile") * w));
    rig.poseTail({
      sway: tail.sway + v("sway") * w,
      lift: tail.lift + v("raise") * w,
      curl: tail.curl + v("curl") * w,
      fan: Math.max(0, tail.fan + v("fan") * w),
      wrap: Math.min(1, Math.max(0, v("wrap"))) * w,
      ripple: 2,
      rippling: 0,
      t: tail.t,
    });

    this.wear(r > 0 ? 0 : t);

    // Front legs, in the space of the chest.
    rig.root.updateMatrix();
    rig.torso.updateMatrix();
    rig.chest.updateMatrix();
    this.m.multiplyMatrices(rig.torso.matrix, rig.chest.matrix);
    this.toChest.copy(this.m).invert();
    // The same from the world, for whatever it aims at.
    this.seen.multiplyMatrices(rig.root.matrix, this.m).invert();
    const tuck = Math.min(1, Math.max(0, v("tuck"))), free = Math.min(1, Math.max(0, v("far"))), hand = Math.max(0, v("hand"));
    this.flat.setFromRotationMatrix(this.toChest);
    // Tucked paws fold over the chest.
    this.hold.setFromAxisAngle(this.a.set(1, 0, 0), 0.5);
    this.flat.slerp(this.hold, Math.max(tuck, free));
    for (const side of [-1, 1] as const) {
      const leg = side < 0 ? rig.legL : rig.legR, reach = side < 0 ? this.far : this.near;
      // On the floor, a wrist's height up.
      this.p.set(side * 0.33, 0.255, side < 0 ? 0.4 : 0.31).applyMatrix4(this.toChest);
      this.p.lerp(this.a.set(side * TUCK.x, TUCK.y, TUCK.z), Math.max(tuck, free));
      this.pole.copy(POLE_BACK).lerp(POLE_DOWN, tuck);
      this.pole.x *= side;
      this.hold.copy(this.flat);
      if (hand > 0) this.gesture(side, hand);
      // Standing, the front legs are arms: their pistons run out to a longer reach.
      leg.shoulder.scale.setScalar(1 + (LONGER - 1) * Math.min(1, hand) * w);
      this.hatArm(side, leg, t);
      this.lean?.arm(side, leg, this.p, this.pole, this.hold, this.seen);
      const run = this.guide?.arm(side, leg, this.p, this.pole, this.hold, this.seen);
      if (run) leg.shoulder.scale.setScalar(run);
      reach.solve(leg, this.p, this.pole, this.hold);
      reach.apply(leg, w);
    }
    this.stand(r, Math.min(1, Math.max(0, v("plant"))));
    this.lean?.dress(this.seen);
    // The ornament was put on the hat before the hat moved.
    rig.drone(0, this.a.set(0, 0, 0), 0, 0);
  }

  /** The hind legs: folded in the roll, then down on the floor to push the body up. */
  private stand(r: number, plant: number) {
    const { rig, toTorso, hind } = this, on = r > 0.42;
    if (on !== this.standing) rig.stand((this.standing = on));
    if (!on) return;
    toTorso.multiplyMatrices(rig.root.matrix, rig.torso.matrix).invert();
    for (const side of [-1, 1] as const) {
      this.b.set(side * FOLDED.x, FOLDED.y, FOLDED.z);
      // The feet stay flat, turned out a little.
      this.p.set(side * FEET.x, ANKLE, side < 0 ? FEET.far : FEET.near);
      this.hold.setFromAxisAngle(this.a.set(0, 1, 0), side * 0.2);
      this.lean?.foot(side, this.p, this.hold, ANKLE);
      this.p.applyQuaternion(this.yaw);
      this.hold.premultiply(this.yaw);
      this.guide?.foot(side, this.p, this.hold);
      this.p.applyMatrix4(toTorso);
      this.p.lerpVectors(this.b, this.p, plant);
      this.hold.premultiply(this.turn.setFromRotationMatrix(toTorso));
      this.hold.slerp(this.turn.identity(), 1 - plant);
      this.pole.copy(POLE_FRONT);
      this.pole.x *= side;
      this.turn.setFromAxisAngle(this.a.set(1, 0, 0), 0.9 * plant);
      this.pole.applyQuaternion(this.turn);
      const leg = side < 0 ? rig.hindL : rig.hindR;
      hind.solve(leg, this.p, this.pole, this.hold);
      hind.apply(leg, 1);
    }
  }

  /** Points the toes this way. */
  private face(dir: Vector3, amount: number) {
    this.a.set(0, 1, 0).addScaledVector(dir, -dir.y);
    if (this.a.lengthSq() < 0.05) this.a.set(0, 0, -1).addScaledVector(dir, dir.z);
    this.a.normalize();
    this.c.crossVectors(this.a, dir);
    this.m.makeBasis(this.c, this.a, dir);
    this.hold.slerp(this.turn.setFromRotationMatrix(this.m), amount);
  }

  /** Standing: the far paw on the hip, the near one hanging. Or both on its phone, and one of them typing. */
  private gesture(side: -1 | 1, hand: number) {
    const { p, pole, dir } = this, on = Math.min(1, hand);
    if (side < 0) {
      p.lerp(this.a.set(-ON_HIP.x, ON_HIP.y, ON_HIP.z), hand);
      pole.lerp(this.a.set(-1, -0.1, -0.5), on);
      this.face(dir.set(0.5, -0.55, -0.2).normalize(), on);
    } else {
      p.lerp(AT_SIDE, hand);
      pole.lerp(this.a.set(0.7, -0.3, -0.8), on);
      this.face(dir.set(-0.1, -0.75, 0.6).normalize(), on);
    }
    const grip = this.s.grip.value * on, tap = (side < 0 ? this.s.tapL : this.s.tapR).value;
    if (Math.abs(grip) < 0.001) return;
    // Under its lower corners, toes round the edge. A thumb comes in over the glass and down.
    this.b.set(side * (0.35 - 0.15 * tap), -0.2 + 0.14 * tap - (side > 0 ? 0.24 * this.s.pull.value : 0), -0.05 - 0.09 * tap);
    p.lerp(this.b.applyQuaternion(this.turn.setFromAxisAngle(this.a.set(1, 0, 0), HELD.lean)).add(HELD.at), grip);
    pole.lerp(this.a.set(side * 0.8, -0.9, -0.3), Math.min(1, grip));
    this.face(dir.set(-side * 0.5, 0.62, 0.6).normalize(), Math.min(1, grip));
  }

  /** Puts the hat where the throw has it, and knows where it is. */
  private wear(t: number) {
    const { rig, flight, hat, hatTurn, head, headTurn } = this, up = Math.min(1.2, Math.max(0, this.s.tuft.value));
    // The fox itself only turns and nods it.
    rig.hat.position.x = rig.hat.position.z = 0;
    rig.hat.scale.setScalar(1);
    rig.hat.updateWorldMatrix(true, false);
    this.worn.copy(rig.hat.matrixWorld).decompose(head, headTurn, this.a);
    const away = t > 0 && flight.ready ? Flight.away(t) : 0;
    hat.copy(head);
    rig.tuft(away > 0 ? up : 0);
    rig.face.uBare.value = away;
    if (!away) return;
    flight.pose(t, hat, hatTurn);
    // Halfway off, both have a say.
    hat.lerpVectors(head, hat, away);
    hatTurn.copy(headTurn.slerp(hatTurn, away));
    this.m.copy(rig.hat.parent!.matrixWorld).invert().multiply(this.toChest.compose(hat, hatTurn, this.unit.setScalar(HEAD_SCALE)));
    this.m.decompose(rig.hat.position, rig.hat.quaternion, this.a);
    rig.hat.scale.setScalar(flight.size(t));
    rig.hat.updateMatrixWorld();
  }

  /** A paw on the brim. Changes the paw's goal in place, and runs the arm out as far as it has to. */
  private hatArm(side: -1 | 1, leg: Rig["legL"], t: number) {
    const { s, p, pole, dir, rig } = this, hold = Math.min(1, Math.max(0, (side > 0 ? s.throws : s.catches).value));
    if (hold < 0.001) return;
    const at = this.flight.grips[side > 0 ? 1 : 0], far = RADIUS / HEAD_SCALE - GRIP;
    const rim = (out: Vector3) => out.set(Math.sin(at) * far, 0, Math.cos(at) * far);
    if (side > 0) rim(this.b).applyMatrix4(rig.hat.matrixWorld);
    else {
      // It comes into the open paw with whichever edge is nearest. A flick, and the paw is back on the brim as it lands.
      const worn = smooth(CATCH + 0.04, ON - 0.04, t);
      this.a.set(0, 1, 0).applyQuaternion(this.hatTurn);
      this.c.copy(leg.shoulder.position).applyMatrix4(this.m.copy(this.seen).invert()).sub(this.hat);
      this.c.addScaledVector(this.a, -this.c.dot(this.a)).normalize().multiplyScalar(far * HEAD_SCALE * this.flight.size(t)).add(this.hat);
      this.b.lerpVectors(this.c, rim(this.b).applyMatrix4(this.worn), worn);
    }
    this.c.copy(this.hat).applyMatrix4(this.seen);
    this.b.applyMatrix4(this.seen);
    dir.copy(this.c).sub(this.b).normalize();
    // The wrist is behind the toes, under the brim, and never inside the head.
    this.b.addScaledVector(dir, -0.2).y -= 0.1;
    this.c.setFromMatrixPosition(rig.hat.parent!.matrixWorld).applyMatrix4(this.seen);
    const clear = this.b.distanceTo(this.c);
    if (clear < CLEAR_OF_HEAD) this.b.sub(this.c).multiplyScalar(CLEAR_OF_HEAD / Math.max(clear, 0.01)).add(this.c);
    // Once it has let go, the arm goes on pointing after the hat.
    if (side > 0 && t > THROW) this.b.sub(leg.shoulder.position).clampLength(0, mix(REACH * 1.1, FOLLOWS, smooth(THROW, THROW + 0.06, t))).add(leg.shoulder.position);
    const reach = Math.hypot(this.b.x - leg.shoulder.position.x, this.b.y - leg.shoulder.position.y, this.b.z - leg.shoulder.position.z);
    const long = Math.min(REACH, Math.max(1, reach / 1.1));
    p.lerp(this.b, hold);
    pole.lerp(this.a.set(side * 0.9, -0.7, -0.3), hold);
    this.face(dir, hold);
    leg.shoulder.scale.setScalar(mix(leg.shoulder.scale.x, long, hold));
  }
}
