import { ellipsoid, smax, smin, smoothstep, squircle, taper, type Field } from "./sdf";

// The fox's body and clothes, as formulas. It sits on y = 0 facing +z, chest up, front paws together, with its
// tail behind it.

/** Joints, in the space of their parent. The rig and the baked shading both read these. */
export const JOINTS = {
  neck: [0, 1.96, 0.26],
  /** Head centre, from the neck. */
  head: [0, 0.68, 0.3],
  /** From the head centre. Mirrored for the other ear. */
  ear: [0.59, 0.1, -0.14],
  shoulder: [0.33, 1.38, 0.3],
  /** From the shoulder. */
  elbow: [0, -0.56, -0.05],
  /** From the head centre: what the lower jaw turns about. */
  jaw: [0, -0.24, 0.42],
  tail: [0.1, 0.46, -1.16],
} as const;
export const HEAD_SCALE = 1.1;
/** Where the back curls, as (y, z): what it turns about, and the line along which it goes from still to fully turned. */
export const BEND = { pivot: [0.8, -0.35], from: [0.75, -0.5], along: [0.83, 0.56], start: 0.1, end: 0.75 } as const;

/** Eye centres on the face, seen straight on. The shader draws the eyes here and the beam starts here. */
export const EYE = { x: 0.43, y: 0.07 };
/** The brim's height where it meets the crown, from the head centre. */
export const BRIM = 0.5;
/** Where the nose sits, from the head centre. */
export const NOSE = [0, -0.215, 1.655] as const;

/** Height of the line between the lips, along the muzzle. */
export const lipLine = (z: number) => -0.315 - 0.05 * (z - 0.5);
/** The muzzle is only cut into two lips in front of this. */
const LIP_START = 0.74;

const muzzle: Field = (x, y, z) => taper(x * 0.94, y * 1.04, z, [0, -0.17, 0.42], [0, -0.32, 1.52], 0.36, 0.135);

export const head: Field = (x, y, z) => {
  // Mirrored, but rounded where the halves meet so there is no crease down the middle.
  const ax = Math.sqrt(x * x + 0.006);
  let d = squircle(ax, y - 0.1, z + 0.1, [0.84, 0.64, 0.8], 2.2) * 0.85;
  // Wide cheeks that sweep out and back to a point, in two tiers.
  d = smin(d, taper(ax, y, z, [0.5, -0.12, 0.16], [1.2, -0.3, -0.24], 0.33, 0.03), 0.16);
  d = smin(d, taper(ax, y, z, [0.42, -0.34, 0.14], [0.88, -0.62, -0.12], 0.23, 0.025), 0.07);
  // A long narrow muzzle, its bridge running straight up between the eyes.
  d = smin(d, muzzle(x, y, z), 0.17);
  d = smin(d, taper(x, y, z, [0, 0.16, 0.5], [0, -0.13, 1.1], 0.15, 0.13), 0.14);
  // Brows: a hard ridge that comes down toward the nose.
  d = smin(d, taper(ax, y, z, [0.2, 0.13, 0.6], [0.72, 0.33, 0.36], 0.06, 0.06), 0.1);
  // Room for the lower jaw.
  return smax(d, -smax(y - lipLine(z), LIP_START - z, 0.05), 0.025);
};

/** The lower jaw, in the head's space. */
export const jaw: Field = (x, y, z) => {
  let d = taper(x, y, z, [0, -0.31, 0.6], [0, -0.365, 1.36], 0.185, 0.095);
  d = smax(d, y - lipLine(z) + 0.014, 0.03);
  return smax(d, 0.5 - z, 0.05);
};

/** Where a part's front surface is at (x, y), found by walking in from the front. */
export function frontOf(part: Field, x: number, y: number) {
  let z = 2.1;
  for (let i = 0; i < 48; i++) z -= part(x, y, z) * 0.8;
  return z;
}

export const EAR_TOP = 1.86;
/** The ear is widest here and narrows again below, where it goes through the brim into the skull. */
export const EAR_WIDEST = 0.72;
export const ear: Field = (x, y, z) => {
  const lens = (cx: number, r: number, flat: number, oz: number) =>
    (Math.hypot(Math.sqrt(x * x + 0.0005) + cx, y - EAR_WIDEST, Math.sqrt((z - oz) ** 2 + 0.0005) * flat + 0.9) - r) / Math.sqrt(flat);
  const shell = lens(1.49, 2.08, 1.8, 0) - 0.02;
  const hollow = lens(1.49, 1.985, 1.8, 0.24);
  return smax(smax(shell, -hollow, 0.05), 0.1 - y, 0.03);
};

/** Chest, back and hips: what the coat hangs on. */
const trunk: Field = (x, y, z) => {
  const ax = Math.abs(x);
  let d = ellipsoid(x, y, z, [0, 1.4, 0.1], [0.46, 0.56, 0.45]);
  d = smin(d, taper(x, y, z, [0, 1.3, -0.04], [0, 0.72, -0.62], 0.4, 0.5), 0.3);
  d = smin(d, taper(x, y, z, [0, 1.55, 0.14], [0, 1.88, 0.2], 0.3, 0.27), 0.2);
  return smin(d, taper(ax, y, z, [0.2, 1.52, 0.16], [0.36, 1.36, 0.27], 0.24, 0.23), 0.18);
};

export const body: Field = (x, y, z) => {
  const ax = Math.abs(x);
  let d = trunk(x, y, z);
  d = smin(d, ellipsoid(x, y, z, [0, 0.52, -0.78], [0.52, 0.52, 0.52]), 0.25);
  // Haunches, folded, and long feet beside the front paws.
  d = smin(d, ellipsoid(ax, y, z, [0.5, 0.56, -0.5], [0.29, 0.5, 0.58]), 0.09);
  d = smin(d, taper(ax, y, z, [0.58, 0.13, -0.3], [0.64, 0.115, 0.26], 0.13, 0.12), 0.08);
  d = smin(d, ellipsoid(ax, y, z, [0.65, 0.12, 0.33], [0.162, 0.122, 0.22]), 0.07);
  d = smin(d, toes(ax - 0.65, y - 0.084, z - 0.41, 0.106, 0.079), 0.036);
  return smax(smax(d, 0.012 - y, 0.06), y - 1.84, 0.04);
};

/** Chest and hips without the folded hind legs: what is left of the body when it stands on them. */
export const hips: Field = (x, y, z) => {
  let d = trunk(x, y, z);
  d = smin(d, ellipsoid(x, y, z, [0, 0.6, -0.72], [0.46, 0.44, 0.44]), 0.22);
  return smax(d, y - 1.84, 0.04);
};

/** The hind leg it stands on, from the hip: a full thigh, narrow at the knee. */
export const HIND = { hip: [0.33, 0.58, -0.7], knee: [0, -0.62, 0.05], shin: 1.16, foot: 1.32 } as const;
export const thigh: Field = (x, y, z) => {
  let d = taper(x * 1.12, y, z, [0, 0.0, 0.0], [0, -0.5, 0.03], 0.285, 0.155);
  d = smin(d, ellipsoid(x, y, z, [0, -0.16, 0.07], [0.225, 0.3, 0.27]), 0.08);
  return smax(d, -0.56 - y, 0.03);
};

/** A cropped trench coat: sharp lapels, a hem cut away over the hip, split behind. The collar is its own part. */
export const coat: Field = (x, y, z) => {
  const ax = Math.abs(x);
  const under = trunk(x, y, z);
  const hem = 0.56 + 0.34 * smoothstep(-0.75, 0.1, z) - 0.06 * smoothstep(0.1, 0.5, z);
  // The two halves meet low on the chest and open upward in a long narrow V.
  const opening = ax - 0.03 - 0.3 * smoothstep(0.92, 1.72, y);
  const front = smoothstep(0.0, 0.25, z);
  let d = smax(under - 0.075, (hem - y) * 0.8, 0.035);
  if (front > 0) d = smax(d, -(opening * 0.88) - (1 - front) * 2, 0.03);
  d = smax(d, y - 1.93, 0.04);
  // Lapels: a second layer, notched, with a straight outer edge.
  let lapel = smax(under - 0.135, -opening * 0.88, 0.03);
  lapel = smax(lapel, (opening - 0.03 - 0.3 * smoothstep(0.9, 1.56, y)) * 0.8, 0.02);
  lapel = smax(lapel, Math.max(0.96 - y, y - 1.62 + opening * 0.5, 0.15 - z) * 0.8, 0.02);
  return smin(d, lapel, 0.015);
};

/** The collar turns about a line behind the neck. In the body's space. */
export const COLLAR = { y: 1.7, z: 0.16, radius: 0.44, lean: 0.62 };
export const collar: Field = (x, y, z) => {
  const ax = Math.abs(x), pz = z - COLLAR.z;
  const around = Math.atan2(ax, pz); // 0 in front, π behind
  const r = Math.hypot(ax, pz);
  let d = (Math.abs(r - COLLAR.radius - COLLAR.lean * (y - COLLAR.y)) - 0.036) * 0.82;
  // Tallest at two sharp points beside the jaw, lower behind.
  const top = 2.26 + 0.26 * smoothstep(1.8, 0.8, around);
  d = smax(d, (y - top) * 0.72, 0.03);
  d = smax(d, (COLLAR.y - 0.06 - y) * 0.8, 0.03);
  return smax(d, (0.62 + (y - 1.7) * 0.28 - around) * 0.7 * Math.max(r, 0.2), 0.02);
};

export const BRIM_HALF = 0.032;
const BRIM_X = 1.18, BRIM_Z = 1.17;
/** A narrow brim, turned up at the back and snapped down hard in front. */
export const brimHeight = (x: number, z: number) =>
  BRIM + 0.07 * (x / BRIM_X) ** 2 + 0.16 * smoothstep(-0.1, -1.2, z) - 0.17 * smoothstep(0.1, 1.2, z);

/** The brim as a surface: `u` runs once round it, `v` from the crown over the lip and back underneath. */
export function brimPoint(u: number, v: number): [number, number, number] {
  const lip = clamp01((v - 0.35) / 0.3) * Math.PI;
  const out = v < 0.35 ? 0.4 + 0.6 * (v / 0.35) : v > 0.65 ? 1 - 0.6 * ((v - 0.65) / 0.35) : 1;
  const a = u * Math.PI * 2;
  // Slightly pointed in front, so it cuts forward.
  const point = 1 + 0.07 * Math.max(0, Math.cos(a)) ** 6;
  const x = Math.sin(a) * (BRIM_X * out + Math.sin(lip) * BRIM_HALF);
  const z = 0.02 + Math.cos(a) * (BRIM_Z * out * point + Math.sin(lip) * BRIM_HALF);
  return [x, brimHeight(x, z) + Math.cos(lip) * BRIM_HALF, z];
}
const clamp01 = (t: number) => Math.min(1, Math.max(0, t));

/** The hat's crown, in the head's space: folded from flat panels, higher in front, with one clean valley along the top. */
export const crown: Field = (x, y, z) => {
  const ax = Math.sqrt(x * x + 0.0004), rise = Math.max(0, y - BRIM), pz = z + 0.01;
  // Sides that lean in, corners cut off flat.
  let d = Math.max(ax - 0.57 + rise * 0.27, Math.abs(pz) - 0.7 + rise * 0.28) * 0.97;
  d = smax(d, (ax * 0.62 + Math.abs(pz) * 0.785 - 0.735 + rise * 0.27) * 0.97, 0.1);
  d = smax(d, (ax * 0.88 + Math.abs(pz) * 0.475 - 0.685 + rise * 0.27) * 0.97, 0.1);
  // Two panels fold down to the middle, and the front pinches to an edge.
  d = smax(d, (y - 0.93 - 0.32 * ax - 0.2 * z) * 0.92, 0.07);
  d = smax(d, (ax * 0.6 + z * 0.62 + (y - BRIM) * 0.5 - 0.80) * 1.0, 0.07);
  return smax(d, brimHeight(x, z) - 0.03 - y, 0.015);
};

/** The whole hat, for shading what is near it. */
export const hat: Field = (x, y, z) => {
  const edge = (Math.hypot(x / BRIM_X, (z - 0.02) / BRIM_Z) - 1) * 1.15;
  return Math.min(crown(x, y, z), smax((Math.abs(y - brimHeight(x, z)) - BRIM_HALF) * 0.85, edge, 0.04));
};

/** From the shoulder to just above the elbow: the coat's sleeve, with a cuff. */
export const upperLeg: Field = (x, y, z) => {
  let d = taper(x, y, z, [0, 0.02, -0.03], [0, -0.52, -0.045], 0.215, 0.165);
  const cuff = smax(taper(x, y, z, [0, -0.3, -0.04], [0, -0.52, -0.045], 0.196, 0.2), -0.33 - y, 0.012);
  d = Math.min(d, smax(cuff, y + 0.33, 0.012), smax(d - 0.02, y + 0.33, 0.012));
  return smax(d, -0.49 - y, 0.03);
};

/** Three toes side by side, the middle one ahead. `reach` is how far they run from their root, in front of z = 0. */
const toes = (x: number, y: number, z: number, reach: number, size: number) => {
  const ax = Math.abs(x);
  const middle = taper(x, y, z, [0, 0.035, 0], [0, 0.006, reach + 0.03], size * 1.1, size);
  const outer = taper(ax, y, z, [0.07, 0.025, -0.01], [0.088, 0, reach - 0.01], size * 1.05, size * 0.96);
  return smin(middle, outer, 0.01);
};

/** The forearm: full under the elbow, flat in front and at the sides, narrow at the wrist. The elbow is the origin. */
export const lowerLeg: Field = (x, y, z) => {
  const down = smoothstep(-0.05, -0.5, y);
  let d = taper(x, y, z, [0, -0.02, 0.028], [0, -0.52, 0.05], 0.146, 0.1);
  d = smax(d, Math.abs(x) - 0.113 + 0.026 * down, 0.035);
  d = smax(d, z - 0.142 + 0.018 * down, 0.03);
  d = smax(d, y + 0.045, 0.04);
  return smax(d, -0.498 - y, 0.028);
};

/** Where the paw hinges, from the elbow. */
export const WRIST = [0, -0.555, 0.05] as const;
/** The paw below the wrist, in the elbow's space. */
export const paw: Field = (x, y, z) => {
  let d = ellipsoid(x, y, z, [0, -0.705, 0.095], [0.158, 0.122, 0.19]);
  d = smin(d, taper(x, y, z, [0, -0.6, 0.05], [0, -0.67, 0.06], 0.083, 0.098), 0.06);
  d = smin(d, toes(x, y + 0.728, z - 0.15, 0.112, 0.077), 0.036);
  d = smax(d, y + 0.602, 0.02);
  return smax(d, -0.81 - y, 0.03);
};

export const nose: Field = (x, y, z) => {
  const ax = Math.abs(x);
  return smin(taper(x, y, z, [-0.055, 0.02, 0], [0.055, 0.02, 0], 0.062, 0.062), ellipsoid(ax, y, z, [0, -0.04, -0.01], [0.05, 0.055, 0.06]), 0.05);
};

/** Head and hat together, in the head's space. */
export const hattedHead: Field = (x, y, z) => Math.min(head(x, y, z), hat(x, y, z));
export const facedJaw: Field = (x, y, z) => Math.min(head(x, y, z), jaw(x, y, z));

/** Everything but the floor, for baking soft shading where parts come close to each other. */
export const fox: Field = (x, y, z) => {
  const [, ny, nz] = JOINTS.neck;
  const [, hy, hz] = JOINTS.head;
  const [sx, sy, sz] = JOINTS.shoulder;
  const [, ey, ez] = JOINTS.elbow;
  const lx = Math.abs(x) - sx;
  const k = HEAD_SCALE;
  const by = (y - ny - hy) / k, bz = (z - nz - hz) / k;
  return Math.min(
    body(x, y, z),
    coat(x, y, z),
    collar(x, y, z),
    squircle(x / k, by - 0.08, bz + 0.1, [0.95, 0.66, 0.8], 2.2) * k,
    taper(lx, y, z, [0, sy, sz], [0, sy + ey, sz + ez], 0.21, 0.17),
    lowerLeg(lx, y - sy - ey, z - sz - ez),
    paw(lx, y - sy - ey, z - sz - ez),
  );
};

/** The fox and the floor it sits on. */
export const everything: Field = (x, y, z) => Math.min(y, fox(x, y, z));
