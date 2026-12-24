import {
  BufferAttribute,
  BufferGeometry,
  CatmullRomCurve3,
  ConeGeometry,
  CylinderGeometry,
  Group,
  type Material,
  Mesh,
  Shape,
  SphereGeometry,
  TorusGeometry,
  TubeGeometry,
  Vector2,
  Vector3,
  type Object3D,
} from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { bevelBox, Hologram, Pistons } from "./gadgets";
import type { FoxLook } from "./look";
import { bentDepth, foxMaterials, faceUniforms, EYE_DEPTH, LENS } from "./materials";
import { buildParts } from "./parts";
import { BEND, body, BRIM, BRIM_HALF, brimHeight, COLLAR, ear, EAR_TOP, EYE, frontOf, HEAD_SCALE, head, HIND, JOINTS, NOSE, WRIST } from "./shapes";
import { Tail, type TailPose } from "./tail";

/** Sole of the paw, from the elbow. */
const SOLE = { y: -0.81, z: 0.05 };
/** Where each front paw stands, from the middle. The far one is a little ahead. */
const STANCE = { x: 0.33, z: 0.34, ahead: 0.09 };

export type Leg = {
  shoulder: Group;
  elbow: Group;
  wrist: Group;
  /** Keeps the paw on the floor whatever the body does, then lifts it into its working pose by `raise` 0..1. */
  pose(raise: number): void;
};

/** A hind leg to stand on. It hangs in the space of the torso. */
export type Hind = { shoulder: Group; elbow: Group; wrist: Group };

/** Every moving part of the fox, with nothing decided about how it moves. */
export type Rig = {
  root: Group;
  torso: Group;
  /** Everything above the hips. Turns with `bend`. */
  chest: Group;
  /** Curls the back forward over the hips, in radians. The hind feet stay where they are. */
  bend(angle: number): void;
  /** Throws the hem of the coat outward. */
  flare(amount: number): void;
  neck: Group;
  hat: Group;
  /** A tuft on top of the head: 0 folded flat under the hat, 1 up. */
  tuft(up: number): void;
  jaw: Group;
  nose: Group;
  collar: Group;
  /** The smart lens slides out along `z`. */
  lens: Group;
  /** The lens with its arm and the unit at the temple. Shrinks into the temple. */
  eyepiece: Group;
  /** The sharp tooth that a grin shows. */
  fang: Object3D;
  earL: Group;
  earR: Group;
  legL: Leg;
  legR: Leg;
  hindL: Hind;
  hindR: Hind;
  /** Trades the folded haunches for hind legs that can stand. Only to be done while it is curled up. */
  stand(on: boolean): void;
  materials: ReturnType<typeof foxMaterials>["materials"];
  /** The cover of the projector on the near forearm: 0 shut, 1 open. */
  bracer(open: number): void;
  hologram: Hologram;
  /** Where the hologram's light comes from, in the root's space. */
  projector(out: Vector3): Vector3;
  /** `away` 0 sits in the hat, 1 flies at `at` (in the root's space), facing `yaw` and banked by `roll`. */
  drone(away: number, at: Vector3, yaw: number, roll: number): void;
  droneAt(out: Vector3): Vector3;
  face: ReturnType<typeof faceUniforms>;
  /** The colour of every small lamp. */
  lamps(power: number, scan: number): void;
  /** Recolours the whole fox. */
  paint(look: FoxLook): void;
  poseTail(pose: TailPose): void;
  tailTip(out: Vector3): Vector3;
  /** Re-pins the pistons. Call once world matrices are up to date. */
  settle(): void;
  /** Where an eye is right now, in world space. -1 is the eye on the left of the screen. */
  eyePosition(side: -1 | 1, out: Vector3): Vector3;
  /** The tip of an ear, the highest thing on it, in world space. */
  earTip(side: -1 | 1, out: Vector3): Vector3;
  dispose(): void;
};

/** Builds the fox. `detail` 1 is full quality. */
export async function buildRig(detail: number): Promise<Rig> {
  const face = faceUniforms();
  const { materials, paint } = foxMaterials(face);

  const parts = await buildParts(detail);
  const geometryOf = (name: keyof typeof parts) => {
    const { position, normal, ao, index } = parts[name];
    const geometry = new BufferGeometry();
    geometry.setAttribute("position", new BufferAttribute(position, 3));
    geometry.setAttribute("normal", new BufferAttribute(normal, 3));
    geometry.setAttribute("ao", new BufferAttribute(ao, 1));
    geometry.setIndex(new BufferAttribute(index, 1));
    return geometry;
  };

  const geometries: BufferGeometry[] = [];
  const mesh = (geometry: BufferGeometry, material: Material, parent: Object3D, shadow = true) => {
    geometries.push(geometry);
    const m = new Mesh(geometry, material);
    m.castShadow = m.receiveShadow = shadow;
    parent.add(m);
    return m;
  };
  /** Several plain shapes in one draw call. */
  const merged = (shapes: BufferGeometry[], material: Material, parent: Object3D, shadow = true) => {
    const one = mergeGeometries(shapes.map((s) => (s.index ? s.toNonIndexed() : s)));
    shapes.forEach((s) => s.dispose());
    return mesh(one, material, parent, shadow);
  };
  const group = (parent: Object3D, x = 0, y = 0, z = 0) => {
    const g = new Group();
    g.position.set(x, y, z);
    parent.add(g);
    return g;
  };

  const root = new Group();
  const torso = group(root);
  const chest = group(torso);
  // The two parts that span the hips bend in their shaders, so their shadows have to as well.
  const bent = [mesh(geometryOf("body"), materials.body, torso), mesh(geometryOf("coat"), materials.coat, torso)];
  const upright = [mesh(geometryOf("hips"), materials.hips, torso)];
  bent.push(...upright);
  const depth = bentDepth(face);
  bent.forEach((m) => (m.customDepthMaterial = depth));
  // The neck: a flexible core with four stiff rings.
  const neckRings = [0, 1, 2, 3].map((i) => new TorusGeometry(0.235 - i * 0.006, 0.034, 10, 40).rotateX(Math.PI / 2 - 0.1).translate(0, 1.83 + i * 0.085, 0.24 + i * 0.014));
  merged([new CylinderGeometry(0.2, 0.24, 0.62, 32).translate(0, 2.0, 0.26), ...neckRings], materials.joint, chest);
  // Two bars of light at the throat: the equals sign of the name.
  const clasp = group(chest, 0, 1.5, frontOf(body, 0, 1.5) + 0.012);
  clasp.rotation.x = -0.12;
  mesh(bevelBox(0.23, 0.17, 0.045, 0.022), materials.module, clasp);
  merged([0.032, -0.032].map((y) => bevelBox(0.13, 0.022, 0.012, 0.005).translate(0, y, 0.024)), materials.light, clasp, false);

  // The collar turns about a line behind the neck.
  const collar = group(chest, 0, COLLAR.y, COLLAR.z - 0.4);
  mesh(geometryOf("collar"), materials.collar, collar).position.set(0, -COLLAR.y, 0.4 - COLLAR.z);

  // Head
  const neck = group(chest, ...JOINTS.neck);
  const skull = group(neck, ...JOINTS.head);
  skull.scale.setScalar(HEAD_SCALE);
  const headMesh = mesh(geometryOf("head"), materials.head, skull);
  const jaw = group(skull, ...JOINTS.jaw);
  mesh(geometryOf("jaw"), materials.jaw, jaw).position.set(-JOINTS.jaw[0], -JOINTS.jaw[1], -JOINTS.jaw[2]);
  const nose = group(skull, ...NOSE);
  mesh(geometryOf("nose"), materials.nose, nose);

  const hat = group(skull, 0, BRIM, 0);
  mesh(geometryOf("crown"), materials.hat, hat).position.y = -BRIM;
  mesh(geometryOf("brim"), materials.hat, hat).position.y = -BRIM;

  const [jx, jy, jz] = JOINTS.ear;
  const earGeometry = geometryOf("ear");
  const makeEar = (side: -1 | 1) => {
    const socket = group(skull, side * jx, jy, jz);
    socket.rotation.set(-0.1, side * 0.12, side * -0.32);
    const pivot = group(socket);
    mesh(earGeometry, materials.ear, pivot);
    return pivot;
  };
  const earL = makeEar(-1), earR = makeEar(1);
  // A metal rim round each opening in the brim, cut to the shape of the ear that comes through it.
  const ports = [earL, earR].map((pivot) => {
    const socket = pivot.parent!;
    socket.updateMatrix();
    const inverse = socket.matrix.clone().invert(), p = new Vector3();
    const center = new Vector3(0, 0.45, 0).applyMatrix4(socket.matrix);
    const rim = Array.from({ length: 40 }, (_, i) => {
      const a = (i / 40) * Math.PI * 2;
      const at = (r: number) => {
        const x = center.x + Math.cos(a) * r, z = center.z + Math.sin(a) * r;
        return p.set(x, brimHeight(x, z) + BRIM_HALF, z);
      };
      // From outside, so the hollow of the ear does not count.
      let r = 0.8;
      for (let n = 0; n < 40; n++) r -= (ear(...at(r).applyMatrix4(inverse).toArray()) - 0.03) * 0.7;
      return at(r).clone().setY(p.y - BRIM);
    });
    return { tube: new TubeGeometry(new CatmullRomCurve3(rim, true), 80, 0.02, 8, true), rim };
  });
  merged(ports.map((p) => p.tube), materials.metal, hat);
  // A flap closes an opening while no ear is in it: above the brim, and under it.
  merged(ports.flatMap(({ rim }) => [0.006, -BRIM_HALF * 2 - 0.006].map((y) => lidOf(rim, y))), materials.flap, hat, false);

  // A tuft of the tail's own plates, folded under the hat and up without it.
  const tufts = [[0, 0.3, 0.42, 0.0], [-0.13, 0.12, 0.36, 0.34], [0.13, 0.12, 0.36, -0.34], [0, -0.05, 0.5, 0.0], [-0.12, -0.24, 0.34, 0.3], [0.12, -0.24, 0.34, -0.3]].map(([x, z, tall, roll]) => {
    const pivot = group(skull, x, 0.7 - 0.16 * z * z - 0.4 * x * x, z);
    mesh(new SphereGeometry(1, 14, 10).scale(0.1, tall / 2, 0.035).translate(0, tall / 2 - 0.03, 0), materials.tuft, pivot);
    return { pivot, roll };
  });
  const tuft = (up: number) =>
    tufts.forEach(({ pivot, roll }, i) => {
      pivot.visible = up > 0.01;
      // Swept back; the ones behind lie lower.
      pivot.rotation.set(-1.5 + (1.05 - 0.1 * i) * up, 0, roll * up);
      pivot.scale.setScalar(0.45 + 0.55 * Math.min(1, up));
    });
  tuft(0);

  // The smart lens: a slim dark-edged glass over the near eye, on an arm from a small unit at the temple.
  const makeLens = () => {
    const mount = group(skull, EYE.x + 0.035, EYE.y + 0.005, 0.7);
    mount.rotation.set(-0.02, 0.36, 0.2, "YXZ");
    // A cut shard, swept the same way as the eye, with its corners just taken off.
    const corners = [[-1, -0.3], [-0.6, 0.72], [0.72, 1], [1, 0.6], [0.86, -0.62], [-0.42, -1]].map(([x, y]) => new Vector2(x * LENS.a, y * LENS.b));
    const shard = new Shape();
    corners.forEach((c, i) => {
      const before = corners.at(i - 1)!, after = corners[(i + 1) % corners.length];
      const near = (o: Vector2) => c.clone().lerp(o, Math.min(0.4, 0.07 / c.distanceTo(o)));
      const from = near(before), to = near(after);
      if (i === 0) shard.moveTo(from.x, from.y);
      else shard.lineTo(from.x, from.y);
      shard.quadraticCurveTo(c.x, c.y, to.x, to.y);
    });
    shard.closePath();
    const outline = shard.getSpacedPoints(96).slice(0, 96);
    // Move it out along its own axis until its whole edge clears the face.
    const out = new Vector3(0, 0, 1).applyQuaternion(mount.quaternion), p = new Vector3();
    const clearance = () => {
      mount.updateMatrix();
      return Math.min(...outline.map((o) => head(...p.set(o.x, o.y, -0.03).applyMatrix4(mount.matrix).toArray())));
    };
    for (let i = 0; i < 40 && clearance() < 0.022; i++) mount.position.addScaledVector(out, 0.01);
    const slide = group(mount);
    const glass = mesh(shardGeometry(outline), materials.lens, slide, false);
    glass.renderOrder = 2;
    // It has no frame, only the clamp on its outer edge.
    const clamp = mesh(bevelBox(0.05, 0.2, 0.075, 0.02), materials.module, slide);
    clamp.position.set(LENS.a * 0.95, 0.0, -0.005);
    clamp.rotation.z = -0.12;
    // Arm and unit
    const pod = new Vector3(0.84, 0.13, -0.06);
    const reach = new Vector3(LENS.a * 0.98, 0.02, -0.03).applyMatrix4(mount.matrix);
    const arm = new CatmullRomCurve3([pod.clone().add(new Vector3(0.04, 0, 0.1)), new Vector3((pod.x + reach.x) / 2 + 0.07, (pod.y + reach.y) / 2 + 0.01, (pod.z + reach.z) / 2 + 0.03), reach]);
    const tube = mesh(new TubeGeometry(arm, 20, 0.026, 10), materials.metal, skull);
    const unit = group(skull, pod.x, pod.y, pod.z);
    unit.rotation.set(0, -0.12, 0.08);
    mesh(bevelBox(0.11, 0.15, 0.34, 0.045), materials.module, unit);
    mesh(bevelBox(0.012, 0.02, 0.16, 0.005), materials.light, unit, false).position.set(0.056, 0.0, 0.0);
    const eyepiece = group(skull, pod.x, pod.y, pod.z);
    for (const part of skull.children.filter((c) => c === mount || c === unit || c === tube)) {
      part.position.sub(pod);
      eyepiece.add(part);
    }
    return { slide, eyepiece };
  };
  const { slide: lens, eyepiece } = makeLens();
  const fang = mesh(new ConeGeometry(0.036, 0.13, 12).rotateX(Math.PI), materials.tuft, skull, false);
  fang.position.set(-0.2, -0.33, 1.12);
  fang.visible = false;

  // Front legs
  const [sx, sy, sz] = JOINTS.shoulder;
  const [ex, ey, ez] = JOINTS.elbow;
  const upperGeometry = geometryOf("upperLeg"), lowerGeometry = geometryOf("lowerLeg"), pawGeometry = geometryOf("paw");
  const upper = Math.hypot(ey, ez), lower = Math.hypot(SOLE.y, SOLE.z);
  const angle = (y: number, z: number) => Math.atan2(-z, -y);
  const sole = new Vector3();
  const makeLeg = (side: -1 | 1) => {
    const shoulder = group(chest, side * sx, sy, sz);
    mesh(upperGeometry, materials.sleeve, shoulder);
    const elbow = group(shoulder, ex, ey, ez);
    // The hinges of the elbow and the wrist turn about the same line, so both can belong to the forearm.
    const [wx, wy, wz] = WRIST;
    merged(
      [
        new CylinderGeometry(0.105, 0.105, 0.25, 28).rotateZ(Math.PI / 2),
        new CylinderGeometry(0.066, 0.066, 0.19, 28).rotateZ(Math.PI / 2).translate(wx, wy, wz),
        new CylinderGeometry(0.052, 0.06, 0.2, 24).translate(wx, wy, wz),
      ],
      materials.joint,
      elbow,
    );
    const cap = (r: number, s: number) => new CylinderGeometry(r, r, 0.016, 28).rotateZ(Math.PI / 2).translate(s, 0, 0);
    merged([-1, 1].flatMap((s) => [cap(0.066, s * 0.128), cap(0.04, s * 0.099).translate(wx, wy, wz)]), materials.metal, elbow);
    mesh(lowerGeometry, materials.shin, elbow);
    const wrist = group(elbow, wx, wy, wz);
    mesh(pawGeometry, materials.paw, wrist).position.set(-wx, -wy, -wz);
    const pose = (raise: number) => {
      // Two bones to a point on the floor, the elbow bending backward.
      torso.updateMatrix();
      sole.set(side * STANCE.x, 0, STANCE.z + (side < 0 ? STANCE.ahead : 0)).applyMatrix4(torso.matrix.clone().invert()).sub(shoulder.position);
      const d = Math.min(Math.max(Math.hypot(sole.y, sole.z), Math.abs(upper - lower) + 0.002), upper + lower - 0.002);
      const toward = angle(sole.y, sole.z);
      const a = Math.acos(Math.min(1, (upper * upper + d * d - lower * lower) / (2 * upper * d)));
      const b = Math.acos(Math.min(1, (lower * lower + d * d - upper * upper) / (2 * lower * d)));
      const s = toward + a - angle(ey, ez), e = toward - b - angle(SOLE.y, SOLE.z) - s;
      shoulder.rotation.set(s + (-0.62 - s) * raise, 0, Math.atan2(sole.x, -sole.y) * (1 - raise) - side * 0.1 * raise);
      elbow.rotation.x = e + (-1.02 - e) * raise;
      // A lifted paw hangs a little from the wrist.
      wrist.rotation.x = 1.15 * raise;
    };
    return { shoulder, elbow, wrist, pose };
  };
  const left = makeLeg(-1), right = makeLeg(1);

  // Hind legs, made of the same parts as the front ones. Hidden while it sits.
  const thighGeometry = geometryOf("thigh");
  const makeHind = (side: -1 | 1): Hind => {
    const [x, y, z] = HIND.hip, [wx, wy, wz] = WRIST, k = HIND.shin;
    const shoulder = group(torso, side * x, y, z);
    upright.push(mesh(thighGeometry, materials.thigh, shoulder));
    const elbow = group(shoulder, ...HIND.knee);
    upright.push(
      merged(
        [
          new CylinderGeometry(0.125, 0.125, 0.27, 28).rotateZ(Math.PI / 2),
          new CylinderGeometry(0.085, 0.085, 0.23, 28).rotateZ(Math.PI / 2).translate(wx, wy * k, wz * k),
          new CylinderGeometry(0.062, 0.072, 0.22, 24).translate(wx, wy * k, wz * k),
        ],
        materials.joint,
        elbow,
      ),
    );
    const shin = mesh(lowerGeometry, materials.shin, elbow), wrist = group(elbow, wx, wy * k, wz * k), foot = mesh(pawGeometry, materials.paw, wrist);
    shin.scale.setScalar(k);
    foot.scale.setScalar(HIND.foot);
    foot.position.set(-wx, -wy, -wz).multiplyScalar(HIND.foot);
    upright.push(shin, foot);
    return { shoulder, elbow, wrist };
  };
  const hindL = makeHind(-1), hindR = makeHind(1);
  const stand = (on: boolean) => {
    bent[0].visible = !on;
    upright.forEach((m) => (m.visible = on));
  };
  stand(false);

  // The star gadget: a slim projector on the near forearm, under a cover that swings up.
  const cuff = group(right.elbow, 0, -0.31, 0.03);
  mesh(cuffShell(), materials.module, cuff);
  const eyeOfIt = mesh(new CylinderGeometry(0.036, 0.042, 0.03, 24).rotateX(Math.PI / 2), materials.light, cuff, false);
  eyeOfIt.position.set(0, -0.02, 0.145);
  const cover = group(cuff, 0, 0.105, 0.137);
  mesh(bevelBox(0.15, 0.21, 0.03, 0.013).translate(0, -0.115, 0.018), materials.metal, cover);
  merged([-1, 1].map((s) => bevelBox(0.01, 0.15, 0.01, 0.004).translate(s * 0.05, -0.115, 0.034)), materials.light, cover, false);

  const hologram = new Hologram();
  root.add(hologram.group);

  // The scout: a ring with an eye in it. At rest it is the ornament on the hat's band.
  const dock = group(hat, 0.575, 0.12, 0.3);
  dock.rotation.set(0, 1.12, 0);
  const scout = group(root);
  mesh(new TorusGeometry(0.125, 0.024, 12, 48).scale(1, 1, 1.7), materials.metal, scout);
  merged(
    [
      new SphereGeometry(0.08, 24, 16),
      bevelBox(0.036, 0.09, 0.03, 0.012).translate(0, 0.1, 0),
      bevelBox(0.036, 0.09, 0.03, 0.012).translate(0, -0.1, 0),
    ],
    materials.module,
    scout,
  );
  mesh(new TorusGeometry(0.04, 0.0095, 8, 32).translate(0, 0, 0.071), materials.light, scout, false);
  // The hat is drawn after the rest, so that something can stand between the two.
  for (const part of [hat, scout]) part.traverse((o) => (o.renderOrder = 11));

  // Tail
  const tailRoot = group(torso, ...JOINTS.tail);
  const tail = new Tail(tailRoot, materials.plate, materials.joint);

  // Pistons at the neck and behind the front legs.
  const pin = (parent: Object3D, x: number, y: number, z: number) => group(parent, x, y, z);
  const pistons = new Pistons(
    root,
    [
      { from: pin(chest, -0.2, 1.72, 0.44), to: pin(skull, -0.2, -0.42, 0.3), barrel: 0.17 },
      { from: pin(chest, 0.2, 1.72, 0.44), to: pin(skull, 0.2, -0.42, 0.3), barrel: 0.17 },
      ...[left, right].map(({ shoulder, elbow }) => ({ from: pin(shoulder, 0, -0.34, -0.2), to: pin(elbow, 0, -0.47, -0.05), barrel: 0.4 })),
    ],
    materials.module,
    materials.metal,
  );

  const eyeZ = frontOf(head, EYE.x, EYE.y) - EYE_DEPTH;
  const home = new Vector3(), turned = new Vector3();
  const forward = new Group();
  let look: FoxLook | null = null;

  return {
    root,
    torso,
    chest,
    bend(angle) {
      face.uBend.value = angle;
      chest.rotation.x = angle;
      const [y, z] = BEND.pivot, c = Math.cos(angle), s = Math.sin(angle);
      chest.position.set(0, y - (y * c - z * s), z - (y * s + z * c));
    },
    flare(amount) {
      face.uFlare.value = amount;
    },
    materials,
    neck,
    hat,
    tuft,
    jaw,
    nose,
    collar,
    lens,
    eyepiece,
    fang,
    earL,
    earR,
    legL: left,
    legR: right,
    hindL,
    hindR,
    stand,
    bracer(open) {
      cover.rotation.x = -open * 1.9;
    },
    hologram,
    projector: (out) => root.worldToLocal(eyeOfIt.localToWorld(out.set(0, 0, 0.02))),
    drone(away, at, yaw, roll) {
      dock.updateWorldMatrix(true, false);
      root.worldToLocal(dock.getWorldPosition(home));
      forward.rotation.set(0, yaw, roll);
      dock.getWorldQuaternion(scout.quaternion).premultiply(root.quaternion.clone().invert());
      // It lifts off along the way it was facing before it goes anywhere.
      turned.set(0, 0, 1).applyQuaternion(scout.quaternion).multiplyScalar(0.55 * Math.sin(Math.PI * Math.min(1, away * 1.1)));
      scout.quaternion.slerp(forward.quaternion, Math.min(1, away * 1.6));
      scout.position.copy(home).lerp(at, away).add(turned);
      scout.scale.setScalar(1 + 0.75 * away);
    },
    droneAt: (out) => scout.getWorldPosition(out),
    face,
    lamps(power, scan) {
      if (!look) return;
      materials.light.color.set(look.line);
      const { r, g, b } = materials.light.color, { x, y, z } = face.uScanLine.value;
      materials.light.color.setRGB(r + (x - r) * scan * 0.8, g + (y - g) * scan * 0.8, b + (z - b) * scan * 0.8).multiplyScalar(power);
    },
    paint(next) {
      look = next;
      paint(next);
      tail.paint(next);
      hologram.paint(next.beam);
    },
    poseTail: (pose) => tail.pose(pose),
    tailTip: (out) => tail.tip(out),
    settle: () => pistons.update(),
    eyePosition(side, out) {
      const gaze = face.uGaze.value;
      // On the near side the light leaves through the lens.
      out.set(side * EYE.x + gaze.x * 0.5, EYE.y + gaze.y * 0.5, eyeZ + (side > 0 ? 0.13 : 0.02));
      return headMesh.localToWorld(out);
    },
    earTip: (side, out) => (side < 0 ? earL : earR).localToWorld(out.set(0, EAR_TOP, 0)),
    dispose() {
      geometries.forEach((g) => g.dispose());
      Object.values(materials).forEach((m) => m.dispose());
      depth.dispose();
      tail.dispose();
      pistons.dispose();
      hologram.dispose();
    },
  };
}

/** Flat glass from an outline. `rim` is 1 along the edge and 0 in the middle. */
function shardGeometry(outline: Vector2[]) {
  const g = new BufferGeometry(), n = outline.length;
  const position = [0, 0, 0, ...outline.flatMap((p) => [p.x, p.y, 0])];
  g.setAttribute("position", new BufferAttribute(new Float32Array(position), 3));
  g.setAttribute("rim", new BufferAttribute(new Float32Array([0, ...outline.map(() => 1)]), 1));
  // Both faces, whichever way round the outline runs.
  g.setIndex(outline.flatMap((_, i) => [0, 1 + i, 1 + ((i + 1) % n)]));
  return g;
}

/** A flat lid over an opening, `y` above its rim. */
function lidOf(rim: Vector3[], y: number) {
  const g = new BufferGeometry(), n = rim.length, middle = rim.reduce((a, p) => a.add(p), new Vector3()).divideScalar(n), turn = Math.sign(y) || 1;
  const corners = rim.flatMap((p, i) => (turn > 0 ? [middle, rim[(i + 1) % n], p] : [middle, p, rim[(i + 1) % n]]));
  g.setAttribute("position", new BufferAttribute(new Float32Array(corners.flatMap((p) => [p.x, p.y + y, p.z])), 3));
  g.setAttribute("normal", new BufferAttribute(new Float32Array(corners.flatMap(() => [0, turn, 0])), 3));
  g.setAttribute("uv", new BufferAttribute(new Float32Array(corners.length * 2), 2));
  return g;
}

/** A band round the forearm, thicker in front. */
const cuffShell = () => bevelBox(0.262, 0.25, 0.28, 0.075);
