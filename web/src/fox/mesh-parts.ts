import { meshField, meshSurface, type Field, type MeshData } from "./sdf";
import { body, brimPoint, coat, collar, crown, ear, everything, facedJaw, fox, hattedHead, head, hips, jaw, JOINTS, lowerLeg, nose, paw, thigh, upperLeg } from "./shapes";

export type PartName = "head" | "jaw" | "crown" | "brim" | "body" | "hips" | "thigh" | "coat" | "collar" | "ear" | "upperLeg" | "lowerLeg" | "paw" | "nose";
export type Parts = Record<PartName, MeshData>;

/** Turns every modelled part into triangles. A second or two of work, so it normally runs in a worker. */
export function meshParts(detail: number): Parts {
  const cell = 0.036 / detail;
  const shadedFrom =
    (ox: number, oy: number, oz: number, by = everything): Field =>
    (x, y, z) =>
      by(x + ox, y + oy, z + oz);
  const [sx, sy, sz] = JOINTS.shoulder;
  const [ex, ey, ez] = JOINTS.elbow;

  return {
    head: meshField(head, { min: [-1.4, -0.85, -1.05], max: [1.4, 0.95, 1.85], cell: cell * 0.95, occluder: hattedHead }),
    jaw: meshField(jaw, { min: [-0.35, -0.7, 0.35], max: [0.35, -0.2, 1.6], cell: cell * 0.6, occluder: facedJaw }),
    crown: meshField(crown, { min: [-0.9, 0.25, -1], max: [0.9, 1.5, 1], cell: cell * 0.6, occluder: hattedHead }),
    brim: meshSurface(brimPoint, 112, 28, hattedHead),
    body: meshField(body, { min: [-1, -0.08, -1.5], max: [1, 2.3, 0.8], cell, occluder: everything }),
    hips: meshField(hips, { min: [-0.9, -0.08, -1.5], max: [0.9, 2.3, 0.8], cell, occluder: (x, y, z) => Math.min(hips(x, y, z), coat(x, y, z), collar(x, y, z)) }),
    thigh: meshField(thigh, { min: [-0.4, -0.7, -0.4], max: [0.4, 0.4, 0.45], cell: cell * 0.8, occluder: (x, y, z) => Math.min(thigh(x, y, z), hips(x + 0.33, y + 0.58, z - 0.7)) }),
    coat: meshField(coat, { min: [-0.85, 0.4, -1.4], max: [0.85, 2.1, 0.85], cell: cell * 0.68, occluder: everything }),
    collar: meshField(collar, { min: [-1, 1.5, -0.8], max: [1, 2.6, 1.1], cell: cell * 0.7, occluder: everything }),
    ear: meshField(ear, {
      min: [-0.6, -0.2, -0.45],
      max: [0.6, 2.05, 0.45],
      cell: cell * 0.62,
      occluder: (x, y, z) => Math.min(ear(x, y, z), (y - 0.3 + Math.abs(x) * 0.2) * 0.9),
    }),
    upperLeg: meshField(upperLeg, {
      min: [-0.34, -0.7, -0.34],
      max: [0.34, 0.32, 0.3],
      cell: cell * 0.6,
      occluder: shadedFrom(sx, sy, sz),
    }),
    lowerLeg: meshField(lowerLeg, {
      min: [-0.24, -0.6, -0.2],
      max: [0.24, 0.06, 0.26],
      cell: cell * 0.5,
      occluder: shadedFrom(sx + ex, sy + ey, sz + ez, fox),
    }),
    paw: meshField(paw, {
      min: [-0.26, -0.9, -0.2],
      max: [0.26, -0.5, 0.46],
      cell: cell * 0.42,
      // The paw leaves the floor, so it must not carry the floor's shading with it.
      occluder: shadedFrom(sx + ex, sy + ey, sz + ez, fox),
    }),
    nose: meshField(nose, { min: [-0.18, -0.16, -0.13], max: [0.18, 0.14, 0.13], cell: 0.016 }),
  };
}
