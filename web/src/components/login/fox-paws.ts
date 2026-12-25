import { BufferAttribute, BufferGeometry, Euler, Matrix4, Mesh, MeshPhysicalMaterial, Quaternion, Vector3 } from "three";
import { REST_YAW } from "@/fox/fox";
import { ARCTIC } from "@/fox/look";
import type { Leg, Rig } from "@/fox/rig";
import { HEAD_SCALE, JOINTS, paw, WRIST } from "@/fox/shapes";
import { meshField, smin, smax, taper, type Field } from "@/fox/sdf";
import { clamp, random, Spring } from "@/fox/spring";
import { Reach } from "@/fox/story/limb";

// The fox covers its eyes while the password is written. It runs after the fox has posed itself and moves only
// what it needs: both front paws, and the head and body that meet them. src/fox is used here, never changed.

/** Everything to adjust by hand. Lengths are in the fox's own units (an eye is about 0.6 wide), angles in radians. */
export const COVER = {
  /** How fast each part goes (higher is quicker) and how much it bounces (1 is not at all). The near paw leads. */
  near: [1.75, 0.74],
  far: [1.6, 0.74],
  body: [1.7, 0.66],
  hat: [2.3, 0.42],
  /** Opening one paw to peek is slow and sly. Closing it is a snap. */
  peekOpen: [1.15, 0.95],
  peekShut: [3.4, 0.9],

  /** The body and the head come round to face the visitor, and the head bows to meet the paws. */
  yaw: -0.16,
  headYaw: 0.1,
  bow: 0.27,
  tilt: 0.05,
  back: -0.3,
  lean: -0.106,
  shoulders: { up: 0.15, ahead: 0.24 },
  ears: -0.2,
  /** The toes push the brim up a little. */
  hatTip: -0.09,
  hatUp: 0.035,
  collar: 0.35,

  /** Where the middle of each sole rests, from the head's centre. Mirrored for the other side. */
  at: { x: 0.365, y: 0.083, z: 1.074 },
  /** The near one goes over the eyepiece. */
  overLens: 0.013,
  /** Which way the toes point, and which way the back of the paw faces. */
  toes: { x: -0.57, y: 0.7, z: 0 },
  faces: { x: 0.44, y: -0.19, z: 0.94 },
  elbows: { x: 0.58, y: -0.59, z: 0.14 },
  /** How far the paws swing out on their way up, to go round the snout. */
  /** The toes are up by this part of the way, before they come near the face. */
  toesUpBy: 0.45,
  round: { x: 0.5, z: 0.4 },
  /** The front legs reach further than they stand. */
  longer: 1.38,
  /** A paw this near looks a little bigger, and has a whole eye to cover. */
  paw: 1.34,

  /** Peeking: the paw slides down and out, and its toes turn away from the eye. */
  peekBy: { x: 0.2, y: -0.27, z: 0.04 },
  peekTurn: 0.5,
  /** How wide the eye opens when it peeks by itself, and after Show. */
  slyLid: 0.55,
  openLid: 0.8,
  /** Seconds between two peeks, and how long one lasts. */
  every: [3.2, 6.5],
  lasts: [0.9, 1.5],
};

/** The paw that peeks is the one over the bare eye. */
const PEEKS = -1;
/** The middle of the sole, from the wrist. */
const SOLE = new Vector3(0, -0.255, 0.1);
/**
 * The back of a paw, in the space the paw is modelled in: the same paw with one plain skin from the wrist to the toes,
 * and a ridge for each finger. The plate, the seams and the pin of the wrist look like pads when a paw covers an eye.
 */
export const backOfPaw: Field = (x, y, z) => {
  const ax = Math.abs(x);
  let d = smin(paw(x, y, z) - 0.006, taper(x, y, z, [0, -0.557, 0.05], [0, -0.63, 0.12], 0.088, 0.1), 0.05);
  d = smin(d, taper(x, y, z, [0, -0.6, 0.12], [0, -0.67, 0.25], 0.075, 0.08), 0.022);
  d = smin(d, taper(ax, y, z, [0.05, -0.61, 0.09], [0.082, -0.69, 0.22], 0.07, 0.074), 0.022);
  return smax(d, -0.77 - y, 0.015);
};
const UPPER = new Vector3(...JOINTS.elbow), LOWER = new Vector3(...WRIST);
const spring = ([frequency, damping]: number[]) => new Spring(0, frequency, damping);
const smooth = (t: number) => t * t * (3 - 2 * t);

export class Paws {
  /** Both paws are up, or on their way. */
  covering = false;
  /** One paw is held open, because the password can be read anyway. */
  open = false;

  private s = {
    near: spring(COVER.near),
    far: spring(COVER.far),
    body: spring(COVER.body),
    hat: spring(COVER.hat),
    peek: spring(COVER.peekOpen),
  };
  private time = 0;
  private nextPeek = Infinity;
  private peekUntil = 0;
  private touched = false;
  private posed = false;
  private back = new BufferGeometry();
  private skin = new MeshPhysicalMaterial({ color: ARCTIC.dark, roughness: 0.42, clearcoat: 0.3, clearcoatRoughness: 0.35 });
  private backs: Mesh[] = [];
  private reach = [new Reach(), new Reach()] as const;
  /** The skull, seen from the neck. */
  private skull = new Matrix4().compose(new Vector3(...JOINTS.head), new Quaternion(), new Vector3().setScalar(HEAD_SCALE));
  private head = new Matrix4();
  private headTurn = new Quaternion();
  private m = new Matrix4();
  private q = new Quaternion();
  private hold = new Quaternion();
  private from = new Quaternion();
  private euler = new Euler(0, 0, 0, "YXZ");
  private p = new Vector3();
  private to = new Vector3();
  private a = new Vector3();
  private b = new Vector3();
  private c = new Vector3();
  private pole = new Vector3();

  /** `alive` is false for a picture without motion: it never peeks by itself. */
  constructor(private rig: Rig, private alive: boolean) {
    const { position, normal, index } = meshField(backOfPaw, { min: [-0.24, -0.82, -0.14], max: [0.24, -0.4, 0.42], cell: 0.012 });
    this.back.setAttribute("position", new BufferAttribute(position, 3));
    this.back.setAttribute("normal", new BufferAttribute(normal, 3));
    this.back.setIndex(new BufferAttribute(index, 1));
    this.back.translate(-WRIST[0], -WRIST[1], -WRIST[2]);
    for (const { wrist } of [rig.legL, rig.legR]) {
      const back = new Mesh(this.back, this.skin);
      back.castShadow = back.receiveShadow = true;
      back.visible = false;
      wrist.add(back);
      this.backs.push(back);
    }
  }

  dispose() {
    this.back.dispose();
    this.skin.dispose();
  }

  /** 0 on the floor, 1 over the eyes. */
  get up() {
    return Math.min(this.s.near.value, this.s.far.value);
  }

  /** A key was pressed: a paw that was peeking snaps shut, and stays shut for a while. */
  typed() {
    this.peekUntil = 0;
    this.nextPeek = this.time + random(COVER.every[0], COVER.every[1]);
  }

  /** Runs after the fox has posed itself. */
  apply(dt: number) {
    const { s, rig } = this;
    this.time += dt;
    this.aim();
    const steps = Math.ceil(dt / 0.006);
    for (let i = 0; i < steps; i++) for (const key in s) s[key as keyof typeof s].step(dt / steps);

    const body = s.body.value;
    if (!this.covering && Object.values(s).every((x) => Math.abs(x.value) < 1e-3 && Math.abs(x.velocity) < 1e-2)) {
      if (this.posed) this.rest();
      return;
    }
    this.posed = true;
    const peek = clamp(s.peek.value, 0, 1);

    // The whole of it comes round to the visitor, sits up, and brings its shoulders with it.
    rig.root.rotation.y = REST_YAW + (COVER.yaw - REST_YAW) * body;
    rig.bend(COVER.lean * body);
    const breath = this.alive ? Math.sin(this.time * 1.9) : 0;
    // It looks round the paw it opens.
    this.euler.set(COVER.bow + 0.012 * breath, COVER.headYaw - 0.06 * peek, COVER.tilt - 0.05 * peek);
    rig.neck.quaternion.slerp(this.q.setFromEuler(this.euler), clamp(body, 0, 1.08));
    rig.neck.position.z += COVER.back * body;
    rig.earL.rotation.x += COVER.ears * body * (1 - 0.5 * peek);
    rig.earR.rotation.x += COVER.ears * body;
    rig.hat.rotation.x += COVER.hatTip * s.hat.value;
    rig.hat.position.y += COVER.hatUp * Math.max(0, s.hat.value);
    rig.collar.rotation.x -= COVER.collar * 0.4 * body;

    // Under the paws both eyes are shut.
    const shut = clamp(1 - Math.min(s.near.value, s.far.value) * 1.25, 0, 1), lids = rig.face.uLids.value;
    const lid = this.open ? COVER.openLid : COVER.slyLid;
    lids.set(Math.max(lids.x * shut, lid * smooth(peek) * (1 - shut)), lids.y * shut);

    // The paws are held to the face, so they go wherever the head goes.
    rig.neck.updateMatrix();
    this.head.multiplyMatrices(rig.neck.matrix, this.skull);
    this.headTurn.setFromRotationMatrix(this.m.extractRotation(this.head));
    this.leg(rig.legL, -1, clamp(s.far.value, 0, 1), body, PEEKS === -1 ? peek : 0);
    this.leg(rig.legR, 1, clamp(s.near.value, 0, 1), body, 0);
    // The ornament was put on the hat before the hat moved.
    rig.drone(0, this.a.set(0, 0, 0), 0, 0);
  }

  /** What every spring goes for. They keep their speed when it changes, so any moment can turn into any other. */
  private aim() {
    const { s } = this, to = this.covering ? 1 : 0;
    // While it is held open no peek of its own is due, so Hide shuts it at once.
    if (this.covering && (this.open || !this.touched)) this.typed();
    this.touched = this.covering;
    s.near.target = s.far.target = s.body.target = to;
    // The hat is only pushed once the paws are there.
    s.hat.target = this.covering && this.up > 0.6 ? 1 : 0;
    if (this.covering && this.alive && this.time > this.nextPeek) {
      this.peekUntil = this.time + random(COVER.lasts[0], COVER.lasts[1]);
      this.nextPeek = this.peekUntil + random(COVER.every[0], COVER.every[1]);
    }
    const peek = this.covering && (this.open || this.time < this.peekUntil);
    s.peek.target = peek ? 1 : 0;
    [s.peek.frequency, s.peek.damping] = peek ? COVER.peekOpen : COVER.peekShut;
  }

  /** One front leg, from however it stands to its place on the face. All in the space of the chest. */
  private leg(leg: Leg, side: -1 | 1, k: number, body: number, peek: number) {
    const { p, to, a, b, c, pole, hold, from, q, m } = this, { shoulder, elbow, wrist } = leg, e = smooth(k);
    shoulder.position.set(side * JOINTS.shoulder[0], JOINTS.shoulder[1] + COVER.shoulders.up * body, JOINTS.shoulder[2] + COVER.shoulders.ahead * body);
    // Where the wrist is now, and how the paw is turned.
    p.copy(LOWER).applyQuaternion(elbow.quaternion).add(UPPER).applyQuaternion(shoulder.quaternion).add(shoulder.position);
    from.copy(shoulder.quaternion).multiply(elbow.quaternion).multiply(wrist.quaternion);

    // The back of the paw to the visitor, its toes up and in.
    a.set(side * COVER.faces.x, COVER.faces.y, COVER.faces.z).normalize();
    b.set(side * COVER.toes.x, COVER.toes.y, COVER.toes.z);
    b.applyAxisAngle(a, side * -COVER.peekTurn * peek);
    b.addScaledVector(a, -a.dot(b)).normalize();
    c.crossVectors(a, b);
    hold.setFromRotationMatrix(m.makeBasis(c, a, b)).premultiply(this.headTurn);
    const longer = 1 + (COVER.longer - 1) * e;
    shoulder.scale.setScalar(longer);

    const { at, peekBy, round } = COVER;
    to.set(side * (at.x + peekBy.x * peek), at.y + peekBy.y * peek, at.z + (side > 0 ? COVER.overLens : 0) + peekBy.z * peek).applyMatrix4(this.head);
    const size = 1 + (COVER.paw - 1) * e;
    wrist.scale.setScalar(size);
    // It grows out of the paw on the way up; on the floor the paw is as it always was.
    const back = this.backs[side < 0 ? 0 : 1];
    back.visible = e > 0.02;
    back.scale.setScalar(0.8 + 0.2 * smooth(clamp(e * 2.5, 0, 1)));
    to.addScaledVector(a.copy(SOLE).applyQuaternion(hold), -longer * size);
    const out = Math.sin(Math.PI * e);
    p.lerp(to, e);
    p.x += side * round.x * out;
    p.z += round.z * out;

    pole.set(side * 0.25, -0.1, -1).lerp(a.set(side * COVER.elbows.x, COVER.elbows.y, COVER.elbows.z), Math.min(1, e * 1.6));
    const reach = this.reach[side < 0 ? 0 : 1];
    reach.solve(leg, p, pole, q.copy(from).slerp(hold, smooth(Math.min(1, e / COVER.toesUpBy))));
    reach.apply(leg, clamp(k * 8, 0, 1));
  }

  /** Puts back what the fox does not set by itself. */
  private rest() {
    const { rig } = this;
    this.posed = false;
    rig.root.rotation.y = REST_YAW;
    rig.bend(0);
    for (const [leg, side] of [[rig.legL, -1], [rig.legR, 1]] as const) {
      leg.shoulder.position.set(side * JOINTS.shoulder[0], JOINTS.shoulder[1], JOINTS.shoulder[2]);
      leg.shoulder.scale.setScalar(1);
      leg.wrist.scale.setScalar(1);
      this.backs[side < 0 ? 0 : 1].visible = false;
    }
  }
}
