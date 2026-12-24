import { Euler, Group, Matrix4, Mesh, MeshBasicMaterial, PerspectiveCamera, Quaternion, Shape, ShapeGeometry, Vector3 } from "three";
import type { Leg, Rig } from "../rig";
import { JOINTS, WRIST } from "../shapes";
import { clamp, Spring } from "../spring";
import { aimAt, type Box } from "../stage";
import { mix, smooth, track } from "./ease";
import type { Act } from "./pose";
import { Shades } from "./shades";

// "What we check": the fox leans on the offer as if it owned the place, and puts its sunglasses on. One clock runs it,
// in seconds from the landing. On a wide screen the paper's right edge is a wall it leans on; on an upright one the two
// papers are a counter, and it stands behind them with its elbow on the offer.

/** When each thing happens. */
export const BEAT = {
  /** The arm goes out, meets the paper, and the body lets itself down onto it. */
  arm: 0, touch: 0.3, rest: 0.62,
  /** The free leg steps over. */
  step: 0.2, stepped: 0.56,
  /** The free paw goes into the coat, comes out with the glasses, flicks them open and puts them on. */
  dips: 0.42, pocket: 0.66, out: 0.88, front: 1.06, on: 1.2, lets: 1.32, hip: 1.78,
  smirk: 1.3, done: 2.3,
} as const;

/** A look over the glasses: how long, and how long it waits for the next. */
const PEEK = { from: 0, down: 0.4, up: 1.9, done: 2.5, waits: 7.5, more: 5 } as const;

type Pose = {
  /** The point that touches the paper, in the fox's own space: the picture is put so that it does. */
  at: Vector3;
  /** How far the body tips over onto it, in radians, and what else it does with itself. */
  roll: number;
  act: Act;
  /** Where the elbow is, below the shoulder, and which way the forearm goes from there. */
  elbow: number;
  fore: Vector3;
  toes: Vector3;
  palm: Vector3;
};
const WALL: Pose = {
  at: new Vector3(-1.62, 2.75, 0.75),
  roll: 0.24,
  act: { x: 0.24, yaw: -0.32, tilt: -0.3, bend: -0.1, neck: 0.1, neckTurn: 0.74, own: -0.9, sway: 0.2, raise: 0.05, fan: 0.1 },
  elbow: 0.12,
  fore: new Vector3(0.16, 0.95, 0.2),
  toes: new Vector3(-0.45, 0.85, 0.1),
  palm: new Vector3(0.2, 0.2, 1),
};
const LEDGE: Pose = {
  at: new Vector3(-1.3, 2.15, 1.36),
  roll: 0.17,
  act: { x: 0.1, yaw: -0.2, tilt: -0.24, bend: -0.06, neck: 0.1, neckTurn: 0.66, own: -0.9, sway: 0.2, raise: 0.05, fan: 0.1 },
  elbow: 0,
  fore: new Vector3(-0.6, 0.06, 0.8),
  toes: new Vector3(-0.5, -0.3, 0.8),
  palm: new Vector3(-0.1, 0.95, 0.3),
};
/** Behind the papers the free paw comes to lie on the edge of the contract: here, in the world. */
const DRAPED = { x: 1.15, toes: new Vector3(-0.35, -0.2, 0.9).normalize(), back: new Vector3(0, 1, 0.2).normalize() };
/** The papers stand this deep in the scene while the fox is behind them. */
const COUNTER = 1.2;
/** The foot that carries the weight stays where it landed. The other goes over it and stands on its toes. */
const HIP = { at: new Vector3(0.76, 0.7, 0.08), toes: new Vector3(-0.75, -0.35, 0.35).normalize(), back: new Vector3(0.55, 0.3, 0.75), pole: new Vector3(1, 0.3, -0.35) };
const CROSS = { x: 0.95, z: 0.34, lift: 0.3, toe: 0.95 };

const X = new Vector3(1, 0, 0), Z = new Vector3(0, 0, 1);
const UPPER = new Vector3(...JOINTS.elbow).length(), LOWER = new Vector3(...WRIST).length();

export class Lean {
  /** Seconds since it landed; 0 is standing as before. */
  t = 0;
  /** The papers are a counter, and not a wall. */
  ledge = false;
  /** How far the paper gives way under it: 1 when it rests there. */
  readonly give = new Spring(0, 2.6, 0.36);
  readonly shades: Shades;
  private roll = new Spring(0, 2.3, 0.58);
  private dip = new Spring(0, 3.2, 0.7);
  private peeks = -1;
  private wait: number = PEEK.waits;
  /** The edge it leans on, in the world. */
  private a = new Vector3();
  private b = new Vector3();
  private p = new Vector3();
  private q = new Vector3();
  private r = new Vector3();
  private m = new Matrix4();
  private toWorld = new Matrix4();
  private turn = new Quaternion();
  private euler = new Euler();
  private eye = new PerspectiveCamera();
  private skull: Rig["neck"];
  /** What of the scene the papers hide: they are part of the page, so here they are only holes in the picture. */
  readonly counter = new Group();
  private hides = new MeshBasicMaterial({ colorWrite: false });
  /** Level with the upper edge of the contract, as `a` and `b` are with the offer. */
  private c = new Vector3();

  constructor(private rig: Rig) {
    this.skull = rig.hat.parent as Rig["neck"];
    this.shades = new Shades(rig, this.skull);
  }

  private get pose() {
    return this.ledge ? LEDGE : WALL;
  }
  get on() {
    return this.t > 0;
  }
  /** Settled, and not in the middle of a look. */
  get resting() {
    return this.t >= BEAT.done && this.peeks < 0;
  }

  /** Straight to a moment, without the way there. */
  set(t: number) {
    this.t = t;
    this.peeks = -1;
    this.wait = PEEK.waits;
    for (const [spring, to] of [[this.give, t >= BEAT.touch ? 1 : 0], [this.roll, this.tipped], [this.dip, 0]] as const) {
      spring.value = spring.target = to;
      spring.velocity = 0;
    }
  }

  private get tipped() {
    return this.pose.roll * track([[BEAT.arm, 0], [BEAT.arm + 0.14, -0.16], [BEAT.touch + 0.1, 1]], this.t);
  }

  clock(dt: number) {
    const { t, give, roll, dip } = this;
    give.target = t > BEAT.touch ? 1 : 0;
    roll.target = this.tipped;
    if (t < BEAT.done) (this.peeks = -1), (this.wait = PEEK.waits);
    else if (this.peeks >= 0) {
      this.peeks += dt;
      if (this.peeks > PEEK.done) (this.peeks = -1), (this.wait = PEEK.waits + Math.random() * PEEK.more);
    } else if ((this.wait -= dt) < 0) this.peeks = 0;
    dip.target = this.peeks < 0 ? 0 : smooth(PEEK.from, PEEK.down, this.peeks) * (1 - smooth(PEEK.up, PEEK.up + 0.2, this.peeks));
    const steps = Math.ceil(dt / 0.008);
    for (let i = 0; i < steps; i++) for (const spring of [give, roll, dip]) spring.step(dt / steps);
  }

  /** What it does with its body, on top of how it stands. */
  act(): Act {
    const { t, pose } = this, out: Act = {};
    if (!t) return out;
    const k = smooth(0.02, 0.44, t);
    for (const key in pose.act) out[key as keyof Act] = pose.act[key as keyof Act]! * k;
    const add = (more: Act) => {
      for (const key in more) out[key as keyof Act] = (out[key as keyof Act] ?? 0) + (more[key as keyof Act] ?? 0);
    };
    const nod = track([[BEAT.out, 0], [BEAT.on - 0.02, 1], [BEAT.on + 0.2, -0.75], [BEAT.on + 0.62, 0]], t);
    const cool = smooth(BEAT.smirk, BEAT.smirk + 0.35, t), down = this.dip.value;
    add({
      neck: 0.16 * nod + 0.18 * down,
      // Round to the reader, and the brim out of the way of its eyes.
      neckTurn: -0.27 * down,
      tilt: 0.1 * down,
      hat: -0.1 * down,
      hatUp: 0.02 * down,
      ears: 0.3 * track([[BEAT.touch, 0], [BEAT.touch + 0.1, -1], [BEAT.rest, 0]], t) + 0.35 * Math.min(0, nod),
      lids: -0.12 * cool + 0.1 * down,
      smile: 0.55 * cool,
      browL: 0.7 * down,
      browR: 0.9 * down,
      fan: 0.4 * track([[BEAT.on, 0], [BEAT.on + 0.2, 1], [BEAT.on + 0.7, 0]], t),
    });
    return out;
  }

  /** Where the picture has to go so that the elbow meets the edge: moves the box. `x` and `y` are a point on the paper, in window pixels. */
  put(box: Box, x: number, y: number, k: number, width: number, height: number) {
    aimAt(this.eye, box, width, height);
    this.p.copy(this.pose.at).project(this.eye);
    box.left += (x - ((this.p.x + 1) / 2) * width) * k;
    if (this.ledge) box.bottom += (y - ((1 - this.p.y) / 2) * height) * k;
  }

  /** New papers to stand behind: half their width and height, and how much of the upper corners is missing, in window pixels. */
  cut(papers: { half: number; tall: number; round: number; folded: number }[]) {
    this.clear();
    for (const { half, tall, round, folded } of papers) {
      const shape = new Shape();
      shape.moveTo(-half, -tall).lineTo(half, -tall).lineTo(half, tall - Math.max(round, folded));
      if (folded) shape.lineTo(half - folded, tall);
      else shape.quadraticCurveTo(half, tall, half - round, tall);
      shape.lineTo(-half + round, tall).quadraticCurveTo(-half, tall, -half, tall - round).closePath();
      const mesh = new Mesh(new ShapeGeometry(shape, 8), this.hides);
      mesh.matrixAutoUpdate = false;
      mesh.frustumCulled = false;
      // Before everything else, so that nothing is drawn behind it.
      mesh.renderOrder = -1;
      this.counter.add(mesh);
    }
  }
  private clear() {
    for (const mesh of [...this.counter.children] as Mesh[]) (mesh.removeFromParent(), mesh.geometry.dispose());
  }
  /** Puts them where the papers are drawn: the middle of each in window pixels, and its turn. */
  hide(camera: PerspectiveCamera, width: number, height: number, papers: { x: number; y: number; turn: number }[]) {
    const { p, q, r } = this;
    papers.forEach(({ x, y, turn }, i) => {
      const c = Math.cos(turn), d = Math.sin(turn);
      // Its own right and up, one pixel each. Three points are enough: the papers face the reader.
      this.onto(camera, width, height, x, y, COUNTER, p);
      this.onto(camera, width, height, x + 100 * c, y + 100 * d, COUNTER, q).sub(p).divideScalar(100);
      this.onto(camera, width, height, x + 100 * d, y - 100 * c, COUNTER, r).sub(p).divideScalar(100);
      this.counter.children[i].matrix.makeBasis(q, r, Z).setPosition(p);
    });
  }
  /** The point at the depth `z` that is drawn at this window pixel. */
  private onto(camera: PerspectiveCamera, width: number, height: number, x: number, y: number, z: number, out: Vector3) {
    out.set((x / width) * 2 - 1, 1 - (y / height) * 2, 0.5).unproject(camera).sub(camera.position);
    return out.multiplyScalar((z - camera.position.z) / out.z).add(camera.position);
  }

  /** The edge as it is drawn now: two of its points in window pixels, the upper or left one last. */
  touch(camera: PerspectiveCamera, width: number, height: number, edge: { ax: number; ay: number; bx: number; by: number; cx: number; cy: number }) {
    const { z } = this.pose.at;
    this.onto(camera, width, height, edge.ax, edge.ay, z, this.a);
    this.onto(camera, width, height, edge.bx, edge.by, z, this.b);
    this.onto(camera, width, height, edge.cx, edge.cy, z, this.c);
  }

  /** Tips the whole body over the foot that carries it. */
  tip(root: Rig["root"]) {
    const { value } = this.roll;
    if (!value) return;
    this.turn.setFromAxisAngle(Z, value);
    root.quaternion.premultiply(this.turn);
    root.position.x -= 0.36;
    root.position.applyQuaternion(this.turn);
    root.position.x += 0.36;
  }

  /** The free leg goes over the other. `at` is on the floor, `turned` how the foot stands there. */
  foot(side: -1 | 1, at: Vector3, turned: Quaternion, ankle: number) {
    if (side > 0 || !this.t) return;
    const k = smooth(BEAT.step, BEAT.stepped, this.t), up = Math.sin(Math.PI * k), toe = CROSS.toe * smooth(0.2, 1, k);
    at.x = mix(at.x, CROSS.x, k);
    at.z = mix(at.z, CROSS.z, k) + 0.3 * up;
    at.y = ankle * Math.cos(toe) + ankle * 1.02 * Math.sin(toe) + CROSS.lift * up;
    turned.multiply(this.turn.setFromAxisAngle(X, toe));
  }

  /** Toes this way, the back of the paw that way. */
  private facing(toes: Vector3, back: Vector3, out: Quaternion) {
    this.q.copy(back).addScaledVector(toes, -toes.dot(back)).normalize();
    this.r.crossVectors(this.q, toes);
    return out.setFromRotationMatrix(this.m.makeBasis(this.r, this.q, toes));
  }

  /** Both arms, in the space of the chest: `seen` leads there from the world. */
  arm(side: -1 | 1, leg: Leg, at: Vector3, pole: Vector3, paw: Quaternion, seen: Matrix4) {
    // As thick as it was, once it no longer leans.
    if (side < 0) leg.shoulder.children[0].scale.set(1, 1, 1);
    if (!this.t) return;
    if (side < 0) this.prop(leg, at, pole, paw, seen);
    else this.carry(leg, at, pole, paw, seen);
  }

  /** The arm that leans: its elbow on the edge, wherever that is. */
  private prop(leg: Leg, at: Vector3, pole: Vector3, paw: Quaternion, seen: Matrix4) {
    const { t, a, b, p, pose } = this, k = smooth(BEAT.arm, BEAT.touch, t);
    if (!k) return;
    const world = this.toWorld.copy(seen).invert(), shoulder = p.copy(leg.shoulder.position).applyMatrix4(world);
    const elbow = new Vector3(), y = shoulder.y - pose.elbow, { ledge } = this;
    /** The edge at this height, or along it. */
    const upright = (y: number) => mix(a.x, b.x, (y - a.y) / (b.y - a.y)), level = (x: number) => mix(a.y, b.y, (x - a.x) / (b.x - a.x));
    if (ledge) elbow.set(pose.at.x, level(pose.at.x) + 0.12, pose.at.z);
    else elbow.set(upright(y) + 0.13, y, pose.at.z);
    // The pistons let the arm run out as far as it has to.
    const long = clamp(elbow.distanceTo(shoulder) / UPPER, 1, 1.9);
    const wrist = pose.fore.clone().normalize().multiplyScalar(LOWER * long).add(elbow);
    if (ledge) wrist.y = Math.max(wrist.y, level(wrist.x) + 0.12);
    else wrist.x = Math.max(wrist.x, upright(wrist.y) + 0.1);
    leg.shoulder.scale.setScalar(mix(leg.shoulder.scale.x, long, k));
    // Longer, but not thicker.
    const slim = mix(1, 1.2 / Math.max(1.2, long), k);
    leg.shoulder.children[0].scale.set(slim, 1, slim);
    const way = elbow.clone().sub(shoulder).transformDirection(seen);
    at.lerp(wrist.applyMatrix4(seen), k);
    pole.lerp(way, k);
    const toes = pose.toes.clone().normalize().transformDirection(seen), back = pose.palm.clone().normalize().transformDirection(seen);
    paw.slerp(this.facing(toes, back, this.turn), k);
  }

  /** The free paw: into the coat, out with the glasses, up to the face, and back to the hip. */
  private carry(leg: Leg, at: Vector3, pole: Vector3, paw: Quaternion, seen: Matrix4) {
    const { t, shades } = this;
    const hip = smooth(0.1, 0.45, t), out = 1.75;
    at.lerp(HIP.at, hip);
    pole.lerp(HIP.pole, hip);
    paw.slerp(this.facing(HIP.toes, HIP.back, this.turn), hip);
    if (this.ledge && hip > 0) {
      const { toes, back, x } = DRAPED, own = this.toWorld.copy(seen);
      at.lerp(this.p.set(x, this.c.y + 0.16, LEDGE.at.z + 0.02).applyMatrix4(own), hip);
      pole.lerp(this.p.set(1, -0.3, -0.2), hip);
      paw.slerp(this.facing(toes.clone().transformDirection(own), back.clone().transformDirection(own), this.turn), hip);
    }
    const k = smooth(BEAT.dips, BEAT.pocket, t) * (1 - smooth(BEAT.lets, BEAT.hip, t));
    if (k <= 0) return;
    // It has them by the hinge, all the way.
    this.place(seen);
    const hinge = new Vector3().copy(shades.hinge).applyMatrix4(shades.group.matrix).applyMatrix4(this.skull.matrixWorld).applyMatrix4(seen);
    const up = smooth(BEAT.pocket, BEAT.front, t);
    const toes = new Vector3(mix(-0.8, -0.35, up), mix(0.1, 0.85, up), mix(-0.4, -0.25, up)).normalize();
    hinge.addScaledVector(toes, -0.36).add(this.p.set(0.05, -0.04, 0.08));
    const reach = clamp(hinge.distanceTo(leg.shoulder.position) / 1.06, 1, out);
    leg.shoulder.scale.setScalar(mix(leg.shoulder.scale.x, reach, k));
    at.lerp(hinge, k);
    at.z += 0.35 * Math.sin(Math.PI * k) * (1 - k);
    pole.lerp(this.p.set(1, -0.8, 0.1), k);
    paw.slerp(this.facing(toes, new Vector3(0.6, 0, 0.8), this.turn), k);
  }

  /** Where the glasses are, in the space of the skull. */
  private place(seen: Matrix4) {
    const { t, shades, dip, skull } = this, { group, worn } = shades;
    skull.updateWorldMatrix(true, false);
    const { pocket, out, front, on } = BEAT;
    // Out of the coat, wherever the head is.
    const from = this.p.set(0.02, 1.3, 0.72).applyMatrix4(this.toWorld.copy(seen).invert()).applyMatrix4(this.m.copy(skull.matrixWorld).invert());
    const path = (a: number, b: number, c: number, d: number) => track([[pocket, a], [out, b], [front, c], [on, d]], t);
    const slid = dip.value;
    group.position.set(path(from.x, 0.62, 0.1, 0), path(from.y, -0.72, worn.y - 0.1, worn.y) - 0.36 * slid, path(from.z, 1.5, worn.z + 0.55, worn.z) + 0.34 * slid);
    this.euler.set(path(0.3, 0.5, 0.3, 0) + 0.2 * slid, path(-0.5, -0.4, -0.12, 0), path(1.3, 0.6, 0.12, 0));
    group.quaternion.setFromEuler(this.euler);
    group.scale.setScalar(track([[pocket, 0.75], [out, 1]], t));
    group.updateMatrix();
  }

  /** The glasses, the lens they take the place of, and the mouth. */
  dress(seen: Matrix4) {
    const { t, rig, shades } = this;
    const has = t > BEAT.pocket - 0.04;
    shades.group.visible = has;
    const stays = 1 - smooth(BEAT.pocket, BEAT.out, t);
    // Otherwise it is for others to say: it is put away in the search too (detective.ts).
    if (stays <= 0.02) rig.eyepiece.visible = false;
    rig.eyepiece.scale.setScalar(Math.max(0.02, stays));
    if (has) {
      this.place(seen);
      shades.open(track([[BEAT.out - 0.08, 0], [BEAT.out + 0.08, 1.12], [BEAT.front + 0.02, 1]], t), track([[BEAT.out - 0.02, 0], [BEAT.front - 0.04, 1.1], [BEAT.on - 0.02, 1]], t));
      shades.glint(this.peeks > PEEK.up ? smooth(PEEK.up + 0.1, PEEK.done, this.peeks) : smooth(BEAT.on + 0.1, BEAT.on + 0.85, t));
    }
    const grin = smooth(BEAT.smirk, BEAT.smirk + 0.32, t);
    rig.face.uGrin.value = grin;
    rig.fang.visible = grin > 0.3;
    rig.jaw.rotation.z = -0.05 * grin;
    rig.jaw.rotation.x += 0.03 * grin;
  }

  dispose() {
    this.shades.dispose();
    this.clear();
    this.hides.dispose();
  }
}
