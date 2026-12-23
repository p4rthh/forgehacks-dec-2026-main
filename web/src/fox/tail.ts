import { BufferAttribute, BufferGeometry, Color, InstancedBufferAttribute, InstancedMesh, type Material, Matrix4, Quaternion, SphereGeometry, Vector3, type Object3D } from "three";
import type { FoxLook } from "./look";
import { smoothstep } from "./sdf";
import { hump } from "./spring";

const RINGS = 11;
const PLATES = 6;
const STEP = 0.335;
/** Each plate runs over this many rings. */
const REACH = 3;
/** The last rings are pale. */
const PALE_FROM = 7;
/** The plate of a ring that faces the reader. */
const LIT_PLATE = 0;
const UP = new Vector3(0, 1, 0);

export type TailPose = {
  /** Side to side, up and down, and how tightly the end curls, in radians. */
  sway: number;
  lift: number;
  curl: number;
  /** 0 the plates lie flat, 1 they stand open. */
  fan: number;
  /** 0 its own shape, 1 wrapped down and forward under the body, as in a roll. */
  wrap?: number;
  /** A wave of open plates: how far it has run from the root to the tip, and how strong it is. */
  ripple: number;
  rippling: number;
  /** Carries the slow wave along the tail. */
  t: number;
};

/** Thin where it leaves the coat, full in the middle, drawn to a point. */
const radius = (k: number) => (0.27 + 0.29 * smoothstep(0.0, 0.42, k)) * (1 - 0.95 * smoothstep(0.52, 1.2, k));

/** A brush made of long overlapping plates on a flexible core. One draw call for the plates, one for the core. */
export class Tail {
  private plates: InstancedMesh;
  private core: InstancedMesh;
  private at = Array.from({ length: RINGS + REACH + 1 }, () => new Vector3());
  private frame = Array.from({ length: RINGS + REACH + 1 }, () => new Quaternion());
  private along = new Vector3();
  private p = new Vector3();
  private q = new Quaternion();
  private spin = new Quaternion();
  private open = new Quaternion();
  private size = new Vector3();
  private up = new Vector3();
  private out = new Vector3();
  private side = new Vector3();
  private matrix = new Matrix4();
  private right = new Vector3(1, 0, 0);

  constructor(parent: Object3D, plate: Material, core: Material) {
    this.plates = new InstancedMesh(plateGeometry(), plate, RINGS * PLATES);
    this.core = new InstancedMesh(new SphereGeometry(1, 16, 10), core, RINGS);
    const info = new Float32Array(RINGS * PLATES * 3);
    for (let i = 0; i < RINGS; i++)
      for (let j = 0; j < PLATES; j++) {
        const n = i * PLATES + j;
        // The light starts at the tip and runs down one side, a dash on every other ring. The rest stays calm.
        info.set([0.34 * (1 - i / (RINGS - 1)), i % 2 === 1 && j === LIT_PLATE ? 1 : 0, 0.94 + 0.1 * (((n * 37) % 11) / 10)], n * 3);
      }
    this.plates.geometry.setAttribute("plate", new InstancedBufferAttribute(info, 3));
    for (const m of [this.plates, this.core]) {
      m.frustumCulled = false;
      m.castShadow = m.receiveShadow = true;
      parent.add(m);
    }
  }

  paint(look: FoxLook) {
    const color = new Color();
    for (let n = 0; n < RINGS * PLATES; n++) this.plates.setColorAt(n, color.set(n >= PALE_FROM * PLATES ? look.pale : look.shell));
    this.plates.instanceColor!.needsUpdate = true;
  }

  pose({ sway, lift, curl, fan, wrap = 0, ripple, rippling, t }: TailPose) {
    const { at, frame, along } = this;
    at[0].set(0, 0, 0);
    for (let i = 0; i < at.length; i++) {
      const k = i / (RINGS - 1);
      // Out from under the coat, up in one long sweep, and over at the end.
      const free = 0.62 + 1.14 * smoothstep(0.0, 0.58, k) + lift * k - (0.85 + curl) * smoothstep(0.55, 1.15, k) + 0.09 * k * Math.sin(t * 0.8 - k * 2.2);
      const rise = free + (-1.7 - 2.2 * k - free) * wrap;
      const heading = (0.95 + sway * k * k + 0.16 * k * Math.sin(t - k * 2.6)) * (1 - wrap) + 0.12 * wrap;
      along.set(Math.cos(rise) * Math.sin(heading), Math.sin(rise), -Math.cos(rise) * Math.cos(heading));
      frame[i].setFromUnitVectors(UP, along);
      if (i + 1 < at.length) at[i + 1].copy(at[i]).addScaledVector(along, STEP);
    }
    for (let i = 0; i < RINGS; i++) {
      const k = i / (RINGS - 1);
      const r = radius(k), tipR = radius(k + REACH / (RINGS - 1));
      const wave = rippling * hump((ripple * 1.5 - k) / 0.5 + 0.5, 0.5);
      const lean = 0.03 + (0.5 * fan + 0.42 * wave) * (0.4 + 0.6 * smoothstep(0, 0.3, k)) * (1 - 0.6 * smoothstep(0.6, 1, k));
      for (let j = 0; j < PLATES; j++) {
        this.spin.setFromAxisAngle(UP, ((j + (i % 2) * 0.5) / PLATES) * Math.PI * 2);
        this.p.set(0, 0, r * 0.72).applyQuaternion(this.q.copy(frame[i]).multiply(this.spin)).add(at[i]);
        // Each plate points at the surface of the tail further on, so it lies along the curve instead of standing off it.
        this.out.set(0, 0, 1).applyQuaternion(this.q.copy(frame[i + REACH]).multiply(this.spin));
        // On the outside of a bend the rows spread apart, so the ends tuck in there.
        const outer = Math.max(0, this.out.dot(along.set(0, 1, 0).applyQuaternion(frame[i])));
        this.up.copy(at[i + REACH]).addScaledVector(this.out, tipR * (1 - 0.12 * outer)).sub(this.p);
        const length = this.up.length() * 1.04;
        this.up.normalize();
        this.side.crossVectors(this.up, this.out).normalize();
        this.out.crossVectors(this.side, this.up);
        this.q.setFromRotationMatrix(this.matrix.makeBasis(this.side, this.up, this.out));
        this.q.multiply(this.open.setFromAxisAngle(this.right, lean));
        this.matrix.compose(this.p, this.q, this.size.set(r * 1.12, length, r));
        this.plates.setMatrixAt(i * PLATES + j, this.matrix);
      }
      this.core.setMatrixAt(i, this.matrix.compose(at[i], frame[i], this.size.set(r * 0.62, STEP * 0.62, r * 0.62)));
    }
    this.plates.instanceMatrix.needsUpdate = this.core.instanceMatrix.needsUpdate = true;
  }

  /** The end of the tail in world space. */
  tip(out: Vector3) {
    return this.plates.localToWorld(out.copy(this.at[RINGS + REACH - 1]));
  }

  dispose() {
    for (const m of [this.plates, this.core]) {
      m.geometry.dispose();
      m.dispose();
    }
  }
}

/** One plate: a long leaf, folded slightly along its middle and curved round the tail. Root at y 0, tip at y 1. */
function plateGeometry() {
  const across = 8, along = 12;
  const width = (v: number) => 0.80 * Math.pow(Math.sin(Math.PI * Math.min(1, 0.16 + v * 0.84)), 0.7) * (1 - 0.35 * v) + 0.004;
  const point = (u: number, v: number, side: number): [number, number, number] => {
    const a = u * width(v);
    const thick = 0.075 * Math.sqrt(Math.max(0, 1 - u * u)) * Math.sqrt(Math.max(0, Math.sin(Math.PI * Math.min(1, 0.04 + v * 0.96))));
    const out = 0.08 * (1 - Math.abs(u)) * Math.sin(Math.PI * Math.min(1, v)) + side * thick - 0.2 * v * v * v;
    return [Math.sin(a) * (1 + out), v, Math.cos(a) * (1 + out) - 1];
  };
  const position: number[] = [], normal: number[] = [], ao: number[] = [], index: number[] = [];
  const a = new Vector3(), b = new Vector3(), n = new Vector3();
  for (const side of [1, -1])
    for (let j = 0; j <= along; j++)
      for (let i = 0; i <= across; i++) {
        // Points gather toward the edges, where it curves most.
        const u = Math.sin(((i / across) * 2 - 1) * Math.PI * 0.5), v = j / along;
        const e = 0.01;
        const q = Math.max(-0.97, Math.min(0.97, u)), w = Math.max(0.02, Math.min(0.97, v));
        const [x0, y0, z0] = point(q - e, w, side), [x1, y1, z1] = point(q + e, w, side);
        const [x2, y2, z2] = point(q, w - e, side), [x3, y3, z3] = point(q, w + e, side);
        n.crossVectors(a.set(x1 - x0, y1 - y0, z1 - z0), b.set(x3 - x2, y3 - y2, z3 - z2)).multiplyScalar(side).normalize();
        position.push(...point(u, v, side));
        normal.push(n.x, n.y, n.z);
        // The plates above shade its root; its underside only sees the core.
        ao.push(side > 0 ? 0.25 + 0.75 * smoothstep(0.2, 0.75, v) : 0.12);
        if (i === across || j === along) continue;
        const base = (side > 0 ? 0 : (along + 1) * (across + 1)) + j * (across + 1) + i, up = base + across + 1;
        if (side > 0) index.push(base, base + 1, up, up, base + 1, up + 1);
        else index.push(base, up, base + 1, up, up + 1, base + 1);
      }
  const g = new BufferGeometry();
  g.setAttribute("position", new BufferAttribute(new Float32Array(position), 3));
  g.setAttribute("normal", new BufferAttribute(new Float32Array(normal), 3));
  g.setAttribute("ao", new BufferAttribute(new Float32Array(ao), 1));
  g.setIndex(index);
  return g;
}
