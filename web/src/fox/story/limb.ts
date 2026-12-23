import { Matrix4, Quaternion, Vector3 } from "three";
import type { Hind, Leg } from "../rig";
import { JOINTS, WRIST } from "../shapes";

const X = new Vector3(1, 0, 0);

type Limb = Pick<Leg, "shoulder" | "elbow" | "wrist"> | Hind;

/** What each joint of a leg should do to put the wrist somewhere. `upper` and `lower` are its two bones; a front leg's if left out. */
export class Reach {
  readonly shoulder = new Quaternion();
  readonly elbow = new Quaternion();
  readonly wrist = new Quaternion();
  private to = new Vector3();
  private side = new Vector3();
  private u = new Vector3();
  private v = new Vector3();
  private hinge = new Vector3();
  private rest = new Matrix4();
  private want = new Matrix4();
  private q = new Quaternion();
  private a: number;
  private b: number;

  constructor(private upper = new Vector3(...JOINTS.elbow), private lower = new Vector3(...WRIST)) {
    this.a = upper.length();
    this.b = lower.length();
  }

  /**
   * `target` and `pole` (the way the elbow points) are in the space the shoulder hangs in; `paw` is the paw's
   * turn in that same space.
   */
  solve(leg: Limb, target: Vector3, pole: Vector3, paw: Quaternion) {
    const { to, side, u, v, hinge, a: A, b: B, upper: UPPER, lower: LOWER } = this;
    to.copy(target).sub(leg.shoulder.position).divideScalar(leg.shoulder.scale.x);
    const d = Math.min(Math.max(to.length(), 0.2), A + B - 0.004);
    to.normalize();
    side.copy(pole).addScaledVector(to, -pole.dot(to)).normalize();
    const cos = (A * A + d * d - B * B) / (2 * A * d), sin = Math.sqrt(Math.max(0, 1 - cos * cos));
    u.copy(to).multiplyScalar(cos).addScaledVector(side, sin);
    v.copy(to).multiplyScalar(d).addScaledVector(u, -A).normalize();
    hinge.crossVectors(u, v);
    let bend = Math.acos(Math.min(1, Math.max(-1, u.dot(v))));
    if (hinge.lengthSq() < 1e-8) hinge.copy(X);
    hinge.normalize();
    // The knee has one front: keep the hinge pointing to the fox's left whichever way it folds.
    if (hinge.x < 0) {
      hinge.negate();
      bend = -bend;
    }
    this.want.makeBasis(hinge, u, side.crossVectors(hinge, u));
    u.copy(UPPER).normalize();
    this.rest.makeBasis(X, u, side.crossVectors(X, u));
    this.shoulder.setFromRotationMatrix(this.want.multiply(this.rest.transpose()));
    const rest = Math.atan2(UPPER.y * LOWER.z - UPPER.z * LOWER.y, UPPER.y * LOWER.y + UPPER.z * LOWER.z);
    this.elbow.setFromAxisAngle(X, bend - rest);
    this.wrist.copy(this.q.copy(this.shoulder).multiply(this.elbow).invert()).multiply(paw);
  }

  /** Moves the leg from however it stands toward the solution. */
  apply(leg: Limb, weight: number) {
    leg.shoulder.quaternion.slerp(this.shoulder, weight);
    leg.elbow.quaternion.slerp(this.elbow, weight);
    leg.wrist.quaternion.slerp(this.wrist, weight);
  }
}
