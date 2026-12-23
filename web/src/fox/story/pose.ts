import { Matrix4, Quaternion, Vector2, Vector3 } from "three";
import { REST_YAW } from "../fox";
import type { Rig } from "../rig";
import { HIND, JOINTS, WRIST } from "../shapes";
import { Spring } from "../spring";
import { CLEAR, EMPTY, FIRE, gunOf, RELEASE, ROUNDS, RUPTURE, SHOTS } from "./beats";
import { mix, smooth, track, turning } from "./ease";
import { HELD } from "./handset";
import { Reach } from "./limb";
import type { acting } from "./acting";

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
  coat: [7, 1], aim: [5.2, 0.72], ready: [4, 0.8], tuck: [6, 0.9], far: [5, 0.8],
  kickL: [9, 0.5], kickR: [9, 0.5],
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

/** What the body aims for at a moment of the attack (`t`, seconds) and of the roll (`r`, 0..1). */
function targets(t: number, r: number): Targets {
  const draw = smooth(0.24, 0.5, t), after = smooth(RUPTURE + 0.06, RUPTURE + 0.34, t);
  // It leans into the guns harder and harder until they run dry, and straightens up when they do.
  const fire = smooth(FIRE.from - 0.05, FIRE.from + 0.1, t) * (1 - smooth(FIRE.to + 0.02, EMPTY + 0.05, t));
  const heat = fire * (0.45 + 0.55 * smooth(FIRE.from, FIRE.to, t));
  const away = track([[RUPTURE + 0.12, 0], [RUPTURE + 0.34, 1], [RUPTURE + 0.4, 1], [RELEASE + 0.1, 0]], t);
  // Two rhythms that never quite meet, so the whole of it rocks and never looks like a loop.
  const rock = heat * Math.sin(t * 41), sway = heat * Math.sin(t * 27 + 1);
  const shoot: Targets = {
    yaw: track([[0, -0.62], [0.2, -0.5], [0.5, -0.92], [RUPTURE + 0.1, -0.92], [CLEAR, -0.8]], t) + 0.05 * sway,
    x: track([[0, 0], [0.18, 0.1], [0.46, 0], [CLEAR, 0]], t) + 0.05 * heat,
    z: 0,
    lift: 0,
    // Up off its front paws, sitting back on its haunches, then braced against the recoil.
    bend: track([[0, 0], [0.18, 0.14], [0.48, -0.16], [RUPTURE + 0.1, -0.12], [CLEAR, 0.05]], t) + 0.13 * heat + 0.045 * rock + 0.1 * away,
    twist: 0,
    neck: track([[0, 0], [0.16, 0.14], [0.46, 0.02], [RUPTURE, 0.02], [CLEAR, 0]], t) + 0.1 * heat - 0.06 * smooth(EMPTY - 0.06, EMPTY + 0.04, t) * (1 - after),
    neckTurn: 0,
    tilt: 0.05 * draw * (1 - after) + 0.05 * sway,
    push: -0.16 * draw - 0.05 * heat,
    own: 1,
    ears: (-0.3 * draw - 0.35 * heat) * (1 - after),
    hat: track([[0, 0], [0.18, 0.12], [0.5, 0.03], [CLEAR, 0]], t) - 0.07 * heat,
    hatUp: 0.02 * heat,
    collar: 0.35 * heat,
    flare: 0.03 * draw + 0.05 * heat,
    sway: track([[0, 0], [0.24, 0.3], [0.55, -0.3], [CLEAR, 0]], t) + 0.22 * sway,
    raise: 0.1 * draw - 0.18 * fire,
    curl: -0.2 * draw,
    fan: 0.1 * draw + 0.4 * heat,
    wrap: 0,
    lidL: mix(1, 0.6, draw * (1 - after)),
    lidR: mix(1, 0.6, draw * (1 - after)),
    jaw: 0,
    coat: track([[0.03, 0], [0.2, 1], [0.27, 1], [0.44, 0]], t) + away,
    aim: track([[0.26, 0], [0.48, 1], [RUPTURE + 0.1, 1], [RUPTURE + 0.32, 0]], t),
    ready: 0,
    tuck: 0,
    far: 0,
    kickL: 0,
    kickR: 0,
    pitch: 0,
    plant: 0,
    hand: 0,
    ...NOTHING,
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
    coat: 0,
    aim: 0,
    ready: 0,
    tuck: track([[0.08, 0], [0.27, 1], [0.7, 1], [0.88, 0]], r),
    far: track([[0.7, 0], [0.88, 1]], r),
    kickL: 0,
    kickR: 0,
    pitch: track([[0.66, 0], [0.97, UPRIGHT.pitch]], r),
    plant: track([[0.7, 0], [0.86, 1]], r),
    hand: track([[0.78, 0], [0.98, 1]], r),
    ...NOTHING,
  };
  const on = smooth(0, 0.1, r);
  for (const key in roll) roll[key as Channel] = mix(shoot[key as Channel], roll[key as Channel], on);
  return roll;
}

type Act = ReturnType<typeof acting>;
/** The same, and on top of it what the film asks for. */
function aims(t: number, r: number, act: Act | null) {
  const to = targets(t, r);
  for (const key in act) to[key as keyof Act] += act[key as keyof Act];
  return to;
}

/** It gathers speed as it goes over, and comes out of the last turn onto its feet. */
const spinAt = (r: number) => TURN * TURNS * turning(0.1, 0.32, 0.6, 0.92, r);

/** Where the front paws go, in the space of the chest. Mirrored for the other side. */
const COAT = new Vector3(0.1, 1.3, 0.72), TUCK = new Vector3(0.26, 0.98, 0.72);
/** Standing: one paw on the hip, the other hanging ready. */
const ON_HIP = new Vector3(0.7, 0.66, 0.22), AT_SIDE = new Vector3(0.86, 0.5, 0.08);
/** Where the hind feet stand on the floor, facing the text: how far apart, and how far ahead. Folded, they sit by the belly. */
const FEET = { x: 0.36, near: 0.02, far: 0.3 }, FOLDED = new Vector3(0.5, 0.2, 0.02);
const LONGER = 1.32;
/** Where its eyes are when they are on its own phone, and how far they go across it. */
const EYES = { x: -0.19, y: -0.135, wide: 0.035, high: 0.025 };
const ANKLE = 0.255 * HIND.foot;
const POLE_DOWN = new Vector3(0.35, -0.8, -0.5), POLE_BACK = new Vector3(0.25, -0.1, -1), POLE_OUT = new Vector3(1, -0.5, -0.1);
/** Which way a gun points in the coat. */
const IN_COAT = new Vector3(-0.75, -0.6, 0.12).normalize(), POLE_FRONT = new Vector3(0.12, 0.2, 1);

/** How far the barrel is above the middle of the palm. */
const BARREL = 0.27;

/** Puts the fox through the attack, the roll and what it does in front of the big phone. Everything else it does carries on underneath. */
export class Stunt {
  private s = Object.fromEntries((Object.keys(PACE) as Channel[]).map((k) => [k, new Spring(0, PACE[k][0], PACE[k][1])])) as Record<Channel, Spring>;
  private weight = 0;
  private spun = 0;
  private clock = 0;
  private gaze = new Vector2();
  /** Where they are when it looks up at the big phone: beside it, or above it on a narrow screen. */
  readonly across = new Vector2(-0.2, -0.03);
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
  /** What each gun points at, in the world. */
  readonly targets = [new Vector3(), new Vector3()] as const;
  /** It has not let go of the fox yet. */
  get busy() {
    return this.weight > 0;
  }
  /** How far off the floor it is. */
  get lift() {
    return this.s.lift.value;
  }
  constructor(private rig: Rig) {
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

  /** Every shot goes through the whole body: arm first, then shoulders, hat, ears, tail. They come so fast that they add up. */
  recoil(shot: number) {
    const { s } = this, gun = gunOf(shot), side = gun ? 1 : -1, k = 0.8 + 0.7 * (shot / ROUNDS);
    (gun ? s.kickR : s.kickL).kick(16 * k);
    s.bend.kick(-0.85 * k);
    s.x.kick(0.34 * k);
    s.yaw.kick(side * 0.3 * k);
    s.neck.kick(-0.7 * k);
    s.tilt.kick(side * 0.5 * k);
    s.push.kick(-0.4 * k);
    s.hat.kick(-0.9 * k);
    s.hatUp.kick(0.3 * k);
    s.ears.kick(-1.1 * k);
    s.flare.kick(0.35 * k);
    s.collar.kick(0.9 * k);
    s.fan.kick(1.1 * k);
    s.sway.kick(side * 0.9 * k);
  }

  /** Runs after the fox has posed itself. `tail` is how it was holding its tail. */
  apply(dt: number, t: number, r: number, act: Act | null, tail: { sway: number; lift: number; curl: number; fan: number; t: number }) {
    const { s, rig } = this;
    const to = aims(t, r, act);
    for (const key in to) s[key as Channel].target = to[key as Channel];
    const steps = Math.ceil(dt / 0.006);
    for (let i = 0; i < steps; i++) for (const key in s) s[key as Channel].step(dt / steps);
    const resting = t <= 0 && r <= 0;
    this.weight = Math.min(1, Math.max(0, this.weight + (resting ? -dt / 0.35 : dt / 0.16)));
    const w = smooth(0, 1, this.weight);
    if (!w) {
      rig.root.rotation.set(0, REST_YAW, 0);
      rig.root.position.y = rig.root.position.z = 0;
      rig.bend(0);
      rig.flare(0);
      if (this.standing) rig.stand((this.standing = false));
      for (const leg of [rig.legL, rig.legR]) leg.shoulder.scale.setScalar(1);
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
    const bend = v("bend") * w;
    rig.bend(bend);
    rig.flare(Math.max(-0.02, v("flare")) * w);

    // The head: its own looking about, and what the stunt asks of it.
    const own = mix(1, v("own"), w), { neck } = rig;
    this.own.copy(neck.quaternion).slerp(this.hold.identity(), 1 - own);
    // Its own looking is meant for a straight back.
    this.flat.setFromAxisAngle(this.a.set(1, 0, 0), (v("neck") - (bend + pitch) * own) * w);
    this.turn.setFromAxisAngle(this.a.set(0, 0, 1), v("tilt") * w);
    neck.quaternion.copy(this.flat).multiply(this.own).multiply(this.turn);
    neck.quaternion.premultiply(this.turn.setFromAxisAngle(this.a.set(0, 1, 0), v("neckTurn") * w));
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
      this.arm(side);
      if (hand > 0) this.gesture(side, hand);
      // Standing, the front legs are arms: their pistons run out to a longer reach.
      leg.shoulder.scale.setScalar(1 + (LONGER - 1) * Math.min(1, hand) * w);
      reach.solve(leg, this.p, this.pole, this.hold);
      reach.apply(leg, w);
    }
    this.stand(r, Math.min(1, Math.max(0, v("plant"))));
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
      this.p.set(side * FEET.x, ANKLE, side < 0 ? FEET.far : FEET.near).applyQuaternion(this.yaw).applyMatrix4(toTorso);
      this.p.lerpVectors(this.b, this.p, plant);
      // The feet stay flat, turned out a little.
      this.hold.setFromAxisAngle(this.a.set(0, 1, 0), side * 0.2).premultiply(this.yaw).premultiply(this.turn.setFromRotationMatrix(toTorso));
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

  /** Points the paw this way: `forward` along the toes or, for a gun, out of the palm. */
  private face(dir: Vector3, gun: boolean, amount: number) {
    this.a.set(0, 1, 0).addScaledVector(dir, -dir.y);
    if (this.a.lengthSq() < 0.05) this.a.set(0, 0, -1).addScaledVector(dir, dir.z);
    this.a.normalize();
    if (gun) {
      this.a.negate();
      this.b.copy(dir).negate();
      this.c.crossVectors(this.b, this.a);
      this.m.makeBasis(this.c, this.b, this.a);
    } else {
      this.c.crossVectors(this.a, dir);
      this.m.makeBasis(this.c, this.a, dir);
    }
    this.hold.slerp(this.turn.setFromRotationMatrix(this.m), amount);
  }

  /** Standing: the far paw on the hip, the near one hanging. Or both on its phone, and one of them typing. */
  private gesture(side: -1 | 1, hand: number) {
    const { p, pole, dir } = this, on = Math.min(1, hand);
    if (side < 0) {
      p.lerp(this.a.set(-ON_HIP.x, ON_HIP.y, ON_HIP.z), hand);
      pole.lerp(this.a.set(-1, -0.1, -0.5), on);
      this.face(dir.set(0.5, -0.55, -0.2).normalize(), false, on);
    } else {
      p.lerp(AT_SIDE, hand);
      pole.lerp(this.a.set(0.7, -0.3, -0.8), on);
      this.face(dir.set(-0.1, -0.75, 0.6).normalize(), false, on);
    }
    const grip = this.s.grip.value * on, tap = (side < 0 ? this.s.tapL : this.s.tapR).value;
    if (Math.abs(grip) < 0.001) return;
    // Under its lower corners, toes round the edge. A thumb comes in over the glass and down.
    this.b.set(side * (0.35 - 0.15 * tap), -0.2 + 0.14 * tap - (side > 0 ? 0.24 * this.s.pull.value : 0), -0.05 - 0.09 * tap);
    p.lerp(this.b.applyQuaternion(this.turn.setFromAxisAngle(this.a.set(1, 0, 0), HELD.lean)).add(HELD.at), grip);
    pole.lerp(this.a.set(side * 0.8, -0.9, -0.3), Math.min(1, grip));
    this.face(dir.set(-side * 0.5, 0.62, 0.6).normalize(), false, Math.min(1, grip));
  }

  /** A gun arm: into the coat and out to the target. Changes the paw's goal in place. */
  private arm(side: -1 | 1) {
    const { s, p, pole, dir } = this;
    const coat = Math.min(1, Math.max(0, s.coat.value)), aim = Math.max(0, s.aim.value);
    if (coat + aim < 0.001) return;
    const kick = (side < 0 ? s.kickL : s.kickR).value, target = this.targets[side < 0 ? 0 : 1];
    // From the shoulder to the target, seen from the chest.
    const [sx, sy, sz] = JOINTS.shoulder;
    this.b.copy(target).applyMatrix4(this.seen);
    dir.copy(this.b).sub(this.a.set(side * sx, sy, sz)).normalize();
    // Held low, so the barrels clear the snout, the far one a little higher and wider; thrown back by every shot.
    this.c.copy(dir).setY(dir.y * 0.4 + (side < 0 ? 0.0 : -0.3)).normalize().multiplyScalar(0.98 - 0.2 * kick).add(this.a);
    this.c.x += side * 0.1;
    this.a.copy(this.c);
    // It is the barrel that has to line up, not the paw under it.
    this.a.y += BARREL;
    dir.copy(this.b).sub(this.a).normalize();
    dir.y += 0.05 * kick;
    dir.normalize();
    p.lerp(this.c, Math.min(1.06, aim));
    pole.lerp(this.a.set(side * 0.5, -0.8, -0.4), Math.min(1, aim));
    p.lerp(this.a.set(side * COAT.x, COAT.y, COAT.z), coat);
    pole.lerp(this.a.set(side * POLE_OUT.x, POLE_OUT.y, POLE_OUT.z), coat);
    dir.lerp(this.a.set(side * IN_COAT.x, IN_COAT.y, IN_COAT.z), coat).normalize();
    // The barrel leaves the palm straight ahead, toes under it.
    this.face(dir, true, Math.min(1, Math.max(coat, aim)));
  }

  /** The guns are out of the coat. */
  static armed(t: number, r: number) {
    return t > 0.19 && t < RUPTURE + 0.4 && r <= 0;
  }
  /** How much of them: they slide out from under the coat, and back. */
  static drawn(t: number) {
    return smooth(0.18, 0.3, t) * (1 - smooth(RUPTURE + 0.28, RUPTURE + 0.4, t));
  }
  /** Every shot between two moments. However long the frame took, none is left out. */
  static fires(from: number, to: number, each: (shot: number) => void) {
    for (let i = 0; i < ROUNDS; i++) if (from < SHOTS[i] && to >= SHOTS[i]) each(i);
  }
}
