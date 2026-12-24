import { Matrix4, type PerspectiveCamera, Quaternion, type Scene, Vector3, type WebGLRenderer } from "three";
import type { Leg, Rig } from "../rig";
import { HIND } from "../shapes";
import { clamp, Spring } from "../spring";
import type { Box } from "../stage";
import { mix, smooth } from "./ease";
import { Finger, Glass, HANDLE, Toes } from "./glass";
import type { Act, Guide, Stunt } from "./pose";
import { BEATS, type Foot, type Hold, searching, Walk } from "./search";

/** The button in window pixels. */
export type Goal = { left: number; right: number; top: number; bottom: number };

/** The stage's own measure: how many fox units fit its box, and how it looks at them. */
const FITS = 4.75, HALF_VIEW = Math.tan((14 * Math.PI) / 180);
/** From the ankle to the ball of the foot, and up to the ankle. */
const BALL = 0.21 * HIND.foot, ANKLE = 0.255 * HIND.foot;
/** The handle lies across the sole, here from the wrist. */
const PALM = { y: -0.275, z: 0.17 };
/** A paw with something in it is bent this far from the line of the arm. */
const BENT = 0.7;
/** The arm at its longest when it points, in lengths of the arm at rest. */
const LONG = 1.62, ARM = 1.118;
/** How far in front of its eye it holds the lens: clear of the brim and the muzzle. */
const BEFORE = 0.95;
/** It never points steeper than this, or its arm would go through the brim of its hat. */
const STEEP = 0.85;
/** How far to the left it stands when the button is above it. */
const ASIDE = 0.72;
/** From the middle of the fox to its fingertip at the end of a jab; the pixels between that and the button; and how far aside it goes for them at most. */
const FULL = 3.9, GAP = 14, MOST = 1.25;
const FRONT = new Vector3(0, 0, 1), UP = new Vector3(0, 1, 0);

/** The fox on the last screen. The timetable is in search.ts; this knows the window, the button and the fox's limbs. */
export class Detective implements Guide {
  private t = -1;
  private fresh = false;
  private walk = new Walk(4);
  private unit = 1;
  private centre = 0;
  private aim = 0;
  private now = searching(this.walk, 0, 0);
  /** It has the fox. */
  on = false;
  private glass: Glass;
  private finger: Finger;
  private toes: Toes;
  private hold: Record<keyof Hold, Spring> = { round: new Spring(1.2, 2.5, 0.72), high: new Spring(1.4, 2.7, 0.75), out: new Spring(1.8, 2.7, 0.85), lean: new Spring(0.6, 2.4, 0.7) };
  /** The arm that points: up at the button, and run out. The second swings past a little, which is what makes it a jab. */
  private raise = new Spring(0, 3.6, 0.8);
  private out = new Spring(1, 4.8, 0.52);
  private slides = new Spring(0, 5, 0.6);
  private eyeX = new Spring(0, 7, 0.95);
  private eyeY = new Spring(0, 7, 0.95);
  private springs: Spring[];
  private goal = { x: 0, y: 0 };
  private a = new Vector3();
  private b = new Vector3();
  private c = new Vector3();
  private x = new Vector3();
  private y = new Vector3();
  private z = new Vector3();
  private across = new Vector3();
  private m = new Matrix4();
  private world = new Matrix4();
  private q = new Quaternion();

  constructor(private rig: Rig, private stunt: Stunt, private camera: PerspectiveCamera, scene: Scene) {
    this.glass = new Glass(rig, scene);
    this.finger = new Finger(rig);
    this.toes = new Toes(rig);
    this.toes.group.position.set(0, PALM.y, PALM.z);
    rig.legL.wrist.add(this.glass.group);
    stunt.guide = this;
    this.springs = [...Object.values(this.hold), this.raise, this.out, this.slides, this.eyeX, this.eyeY];
  }

  /** Not begun: it is still outside the window. */
  get waits() {
    return this.t < 0;
  }

  /** Back to the start, for the next visit. Only while nobody sees it. */
  reset() {
    this.t = -1;
    this.pose();
    this.snap();
  }

  /** Sets off. How far it has to go is known once it is placed, which may be for the first time or in a new window. */
  begin() {
    this.fresh = true;
    this.t = 0;
    this.pose();
    this.snap();
  }

  clock(dt: number) {
    this.t += dt;
    this.pose();
    const { glass, gaze, arm } = this.now;
    for (const key in glass) this.hold[key as keyof Hold].target = glass[key as keyof Hold];
    this.raise.target = arm.up;
    this.out.target = arm.out;
    this.slides.target = arm.finger;
    this.eyeX.target = gaze.x;
    this.eyeY.target = gaze.y;
    const steps = Math.ceil(dt / 0.006);
    for (let i = 0; i < steps; i++) for (const spring of this.springs) spring.step(dt / steps);
  }

  private pose() {
    this.now = searching(this.walk, Math.max(0, this.t), this.aim);
  }
  private snap() {
    const { glass, gaze, arm } = this.now;
    for (const key in glass) rest(this.hold[key as keyof Hold], glass[key as keyof Hold]);
    rest(this.raise, arm.up);
    rest(this.out, arm.out);
    rest(this.slides, arm.finger);
    rest(this.eyeX, gaze.x);
    rest(this.eyeY, gaze.y);
  }

  /** Moves the box to where the fox is on its way, and finds the button from there. */
  place(box: Box, button: Goal, height: number) {
    const scale = Math.min(box.height / FITS, box.width / (box.width < 480 ? FITS + 0.25 : FITS)), far = height / scale / (2 * HALF_VIEW);
    this.unit = (scale * far) / (far - 0.2);
    // With the button above it, it stands further to the left, or its arm would be before its face. With the button beside it, as far
    // as it takes for the finger to stop short of it.
    const near = box.left + box.width / 2 + FULL * this.unit + GAP - button.left;
    box.left -= button.bottom < box.bottom - box.height ? ASIDE * this.unit : clamp(near, 0, MOST * this.unit);
    this.centre = box.left + box.width / 2;
    // The shoulder that points, near enough, once it stands where it ends.
    const x = this.centre + 0.25 * scale, y = box.bottom - 2.75 * scale;
    // At the middle of the button; along it to the right if that would be too steep.
    const middle = { x: (button.left + button.right) / 2, y: (button.top + button.bottom) / 2 }, rise = y - middle.y;
    const least = x + rise / Math.tan(STEEP), inset = Math.min(0.14 * (button.right - button.left), 60);
    this.goal.x = rise > 0 ? Math.max(middle.x, Math.min(least, button.right - inset)) : middle.x;
    this.goal.y = middle.y;
    this.aim = clamp(Math.atan2(rise, Math.max(1, this.goal.x - x)), -0.6, Math.PI / 2);
    if (this.fresh) {
      this.fresh = false;
      this.walk = new Walk(this.centre / this.unit);
      this.pose();
      this.snap();
    }
    box.left += this.walk.at(this.waits ? -0.5 : this.t) * this.unit;
  }

  act(): Act {
    this.stunt.across.set(this.eyeX.value, this.eyeY.value);
    return this.now.act;
  }

  /** Off or on: its things come and go with it. */
  show(on: boolean) {
    this.on = on;
    this.glass.group.visible = this.toes.group.visible = on;
    // One glass is enough. From the side its own would hang beside its face.
    this.rig.eyepiece.visible = !on;
    this.finger.set(on ? this.slides.value : 0);
    this.glass.strength = on ? this.now.eye : 0;
  }

  foot(side: -1 | 1, at: Vector3, turn: Quaternion) {
    if (!this.on) return;
    const t = Math.max(0, this.t), { x, y, z, turn: heading, heel }: Foot = this.walk.foot(side, t), c = Math.cos(heel), s = Math.sin(heel);
    // It rolls over the ball of its foot.
    const back = ANKLE * s - BALL * c, up = ANKLE * c + BALL * s;
    at.set(x - this.walk.at(t) + Math.sin(heading) * back, y + up, z + Math.cos(heading) * back);
    turn.setFromAxisAngle(UP, heading).multiply(this.q.setFromAxisAngle(this.a.set(1, 0, 0), heel));
  }

  arm(side: -1 | 1, leg: Leg, at: Vector3, pole: Vector3, turn: Quaternion, toChest: Matrix4) {
    if (!this.on) return 0;
    this.world.copy(toChest).invert();
    return side < 0 ? this.carry(leg, at, pole, turn, toChest) : this.point(leg, at, pole, turn, toChest);
  }

  /** The turn that lays the paw along these three, given in the world. */
  private lay(turn: Quaternion, toChest: Matrix4, amount = 1) {
    this.m.makeBasis(this.x, this.y, this.z);
    this.q.setFromRotationMatrix(this.m);
    turn.slerp(this.q.premultiply(quaternionOf(toChest)), amount);
  }

  private carry(leg: Leg, at: Vector3, pole: Vector3, turn: Quaternion, toChest: Matrix4) {
    const { a, b, c, x, y, z, hold, now, rig, glass } = this, round = hold.round.value, near = now.eye;
    // The middle of the lens, and the way it looks: half to the reader, half where the fox does.
    b.set(Math.sin(round) * hold.out.value, hold.high.value, Math.cos(round) * hold.out.value);
    c.set(Math.sin(round) * 0.55, 0, Math.cos(round) * 0.55 + 0.85).normalize();
    if (near > 0) {
      rig.neck.updateWorldMatrix(true, true);
      rig.eyePosition(-1, a);
      const to = this.x.copy(this.camera.position).sub(a).normalize();
      b.lerp(a.addScaledVector(to, BEFORE), near);
      c.lerp(to, near).normalize();
    }
    const lean = hold.lean.value;
    // Up along the handle, square to the way the lens looks.
    const up = this.y.set(Math.sin(lean), Math.cos(lean), 0.18 * (1 - near)).addScaledVector(c, -c.dot(this.y)).normalize(), across = this.across.crossVectors(up, c);
    a.copy(b).addScaledVector(up, -HANDLE);
    const shoulder = b.copy(leg.shoulder.position).applyMatrix4(this.world);
    // The paw takes the handle from where the arm comes, whichever way that is; the elbow hangs out and down.
    const reach = this.z.copy(a).sub(shoulder), grip = Math.atan2(reach.dot(across) + 0.15, reach.dot(c)) - BENT, s = Math.sin(grip), k = Math.cos(grip);
    x.copy(up);
    z.copy(across).multiplyScalar(s).addScaledVector(c, k);
    y.crossVectors(z, x);
    // The arm runs out as far as it has to, and the paw is as big as the arm: twice round is close enough.
    let run = 1.4;
    for (let i = 0; i < 2; i++) {
      at.copy(a).addScaledVector(y, -PALM.y * run).addScaledVector(z, -PALM.z * run);
      run = clamp(at.distanceTo(shoulder) / (ARM * 0.93), 1.25, 1.85);
    }
    at.applyMatrix4(toChest);
    this.lay(turn, toChest);
    pole.set(-0.9, -0.9, -0.35);
    // In the paw's own space, so that it never slips however short the arm falls.
    glass.group.position.set(HANDLE / run, PALM.y, PALM.z);
    glass.group.quaternion.setFromRotationMatrix(this.m.makeBasis(a.set(0, -k, s), b.set(1, 0, 0), c.set(0, s, k)));
    glass.group.scale.setScalar(1 / run);
    this.toes.group.scale.setScalar(1 / run);
    return run;
  }

  private point(leg: Leg, at: Vector3, pole: Vector3, turn: Quaternion, toChest: Matrix4) {
    const { a, b, c, x, y, z, camera, now, walk } = this, raise = this.raise.value, shoulder = a.copy(leg.shoulder.position).applyMatrix4(this.world);
    // Until then: up before the chest, as one sneaks, against the stride of the legs.
    const t = Math.max(0, this.t), sneaks = 1 - smooth(BEATS.see, BEATS.see + 0.25, t), stride = now.swing * walk.moving(t);
    b.set(0.62 - 0.1 * stride, 1.02 - 0.05 * stride, 0.86 - 0.2 * stride);
    at.lerp(b, sneaks);
    pole.lerp(b.set(0.9, -0.6, -0.8), sneaks);
    if (raise <= 0.001) return 0;
    // The point on the button, a little nearer to the reader than the shoulder: from here exactly on it.
    const w = camera.view!.fullWidth, h = camera.view!.fullHeight, depth = shoulder.z;
    b.set((this.goal.x / w) * 2 - 1, 1 - (this.goal.y / h) * 2, 0.5).unproject(camera).sub(camera.position);
    const deep = (depth - camera.position.z) / b.z, ahead = depth + 0.22 * Math.abs(b.x * deep + camera.position.x - shoulder.x) + 0.3 * Math.max(0, b.y * deep + camera.position.y - shoulder.y);
    b.multiplyScalar((ahead - camera.position.z) / b.z).add(camera.position).sub(shoulder).normalize();
    const run = mix(1.32, LONG, clamp(raise, 0, 1)) * (1 + 0.2 * (this.out.value - 1));
    // Half raised the elbow stays bent.
    const long = ARM * run * 0.97 * clamp(this.out.value, 0.4, 1.03) * mix(0.6, 1, clamp(raise, 0, 1));
    y.copy(FRONT).multiplyScalar(0.35).add(UP).addScaledVector(b, -b.dot(this.y)).normalize();
    x.crossVectors(y, b).normalize();
    // Wrist, toes and finger lie on one line with the arm, and that is not the way the paw stands on the floor.
    z.copy(b).applyAxisAngle(x, -Finger.slope);
    y.crossVectors(z, x);
    c.copy(shoulder).addScaledVector(b, long);
    c.y -= 0.32 * (1 - clamp(raise, 0, 1));
    const k = clamp(raise, 0, 1.04);
    at.lerp(c.applyMatrix4(toChest), smooth(0, 0.8, k));
    this.lay(turn, toChest, smooth(0, 0.75, k));
    pole.lerp(b.set(0.3, -1, 0.1), smooth(0, 0.75, k));
    return run;
  }

  draw(renderer: WebGLRenderer, width: number, height: number) {
    if (this.on) this.glass.refract(renderer, this.camera, width, height);
  }

  dispose() {
    this.glass.dispose();
    this.finger.dispose();
    this.toes.dispose();
  }
}

const rest = (spring: Spring, at: number) => {
  spring.value = spring.target = at;
  spring.velocity = 0;
};
const turnOf = new Quaternion(), away = new Vector3(), unit = new Vector3();
const quaternionOf = (m: Matrix4) => (m.decompose(away, turnOf, unit), turnOf);
