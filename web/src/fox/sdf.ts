/** Signed distance to a surface: negative inside. Every part of the fox is modelled as one of these. */
export type Field = (x: number, y: number, z: number) => number;
type V3 = readonly [number, number, number];

export const smin = (a: number, b: number, k: number) => {
  const h = Math.max(k - Math.abs(a - b), 0) / k;
  return Math.min(a, b) - h * h * k * 0.25;
};
export const smax = (a: number, b: number, k: number) => -smin(-a, -b, k);
export const smoothstep = (a: number, b: number, x: number) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};

export function ellipsoid(x: number, y: number, z: number, c: V3, r: V3) {
  const px = x - c[0], py = y - c[1], pz = z - c[2];
  const k0 = Math.hypot(px / r[0], py / r[1], pz / r[2]);
  const k1 = Math.hypot(px / (r[0] * r[0]), py / (r[1] * r[1]), pz / (r[2] * r[2]));
  return k1 < 1e-6 ? -Math.min(r[0], r[1], r[2]) : (k0 * (k0 - 1)) / k1;
}

/** A soft box: an ellipsoid with fuller sides as `p` grows past 2. */
export function squircle(x: number, y: number, z: number, r: V3, p: number) {
  const k = (Math.abs(x / r[0]) ** p + Math.abs(y / r[1]) ** p + Math.abs(z / r[2]) ** p) ** (1 / p);
  return (k - 1) * Math.min(r[0], r[1], r[2]);
}

/** A capsule whose radius runs from `ra` at `a` to `rb` at `b`. */
export function taper(x: number, y: number, z: number, a: V3, b: V3, ra: number, rb: number) {
  const bx = b[0] - a[0], by = b[1] - a[1], bz = b[2] - a[2];
  const px = x - a[0], py = y - a[1], pz = z - a[2];
  const h = Math.min(1, Math.max(0, (px * bx + py * by + pz * bz) / (bx * bx + by * by + bz * bz)));
  return Math.hypot(px - bx * h, py - by * h, pz - bz * h) - (ra + (rb - ra) * h);
}

function gradient(f: Field, x: number, y: number, z: number, out: [number, number, number]) {
  const e = 0.004;
  out[0] = (f(x + e, y, z) - f(x - e, y, z)) / (2 * e);
  out[1] = (f(x, y + e, z) - f(x, y - e, z)) / (2 * e);
  out[2] = (f(x, y, z + e) - f(x, y, z - e)) / (2 * e);
}

export type MeshOptions = {
  min: V3;
  max: V3;
  cell: number;
  /** Everything that can shade this part, in the part's own space. Baked into an `ao` attribute. */
  occluder?: Field;
};

export type MeshData = { position: Float32Array; normal: Float32Array; ao: Float32Array; index: Uint32Array };

/**
 * Turns a field into a smooth mesh (naive surface nets). Vertices are pulled exactly onto the surface and
 * normals come from the field itself, so curvature stays continuous even with fairly large cells.
 */
export function meshField(f: Field, { min, max, cell, occluder }: MeshOptions): MeshData {
  const nx = Math.ceil((max[0] - min[0]) / cell) + 1;
  const ny = Math.ceil((max[1] - min[1]) / cell) + 1;
  const nz = Math.ceil((max[2] - min[2]) / cell) + 1;
  const at = (i: number, j: number, k: number) => i + nx * (j + ny * k);
  const values = new Float32Array(nx * ny * nz);

  // Only sample densely in blocks the surface can pass through.
  const B = 6;
  const reach = (B * cell * Math.sqrt(3)) / 2 + cell;
  for (let k0 = 0; k0 < nz; k0 += B)
    for (let j0 = 0; j0 < ny; j0 += B)
      for (let i0 = 0; i0 < nx; i0 += B) {
        const half = (B * cell) / 2;
        const mid = f(min[0] + i0 * cell + half, min[1] + j0 * cell + half, min[2] + k0 * cell + half);
        const skip = Math.abs(mid) > reach * 1.5;
        for (let k = k0; k < Math.min(k0 + B, nz); k++)
          for (let j = j0; j < Math.min(j0 + B, ny); j++)
            for (let i = i0; i < Math.min(i0 + B, nx); i++)
              values[at(i, j, k)] = skip ? mid : f(min[0] + i * cell, min[1] + j * cell, min[2] + k * cell);
      }

  const vertexAt = new Int32Array(nx * ny * nz).fill(-1);
  const position: number[] = [];
  const normal: number[] = [];
  const ao: number[] = [];
  const index: number[] = [];
  const g: [number, number, number] = [0, 0, 0];

  for (let k = 0; k < nz - 1; k++)
    for (let j = 0; j < ny - 1; j++)
      for (let i = 0; i < nx - 1; i++) {
        let inside = 0;
        for (let c = 0; c < 8; c++) if (values[at(i + (c & 1), j + ((c >> 1) & 1), k + (c >> 2))] < 0) inside++;
        if (inside === 0 || inside === 8) continue;
        let sx = 0, sy = 0, sz = 0, n = 0;
        for (let a = 0; a < 8; a++)
          for (let axis = 0; axis < 3; axis++) {
            const b = a | (1 << axis);
            if (b === a) continue;
            const va = values[at(i + (a & 1), j + ((a >> 1) & 1), k + (a >> 2))];
            const vb = values[at(i + (b & 1), j + ((b >> 1) & 1), k + (b >> 2))];
            if (va < 0 === vb < 0) continue;
            const t = va / (va - vb);
            sx += (a & 1) + (axis === 0 ? t : 0);
            sy += ((a >> 1) & 1) + (axis === 1 ? t : 0);
            sz += (a >> 2) + (axis === 2 ? t : 0);
            n++;
          }
        let x = min[0] + (i + sx / n) * cell;
        let y = min[1] + (j + sy / n) * cell;
        let z = min[2] + (k + sz / n) * cell;
        for (let step = 0; step < 2; step++) {
          gradient(f, x, y, z, g);
          const len2 = g[0] * g[0] + g[1] * g[1] + g[2] * g[2] || 1;
          const pull = Math.max(-cell, Math.min(cell, f(x, y, z) / Math.sqrt(len2))) / Math.sqrt(len2);
          x -= g[0] * pull;
          y -= g[1] * pull;
          z -= g[2] * pull;
        }
        gradient(f, x, y, z, g);
        const len = Math.hypot(g[0], g[1], g[2]) || 1;
        const ux = g[0] / len, uy = g[1] / len, uz = g[2] / len;
        vertexAt[at(i, j, k)] = position.length / 3;
        position.push(x, y, z);
        normal.push(ux, uy, uz);

        ao.push(occluder ? openness(occluder, x, y, z, ux, uy, uz) : 1);
      }

  const quad = (a: number, b: number, c: number, d: number, flip: boolean) => {
    if (a < 0 || b < 0 || c < 0 || d < 0) return;
    if (flip) index.push(a, c, b, a, d, c);
    else index.push(a, b, c, a, c, d);
  };
  for (let k = 1; k < nz - 1; k++)
    for (let j = 1; j < ny - 1; j++)
      for (let i = 1; i < nx - 1; i++) {
        const v = values[at(i, j, k)] < 0;
        const vx = vertexAt;
        if (v !== values[at(i + 1, j, k)] < 0)
          quad(vx[at(i, j - 1, k - 1)], vx[at(i, j, k - 1)], vx[at(i, j, k)], vx[at(i, j - 1, k)], !v);
        if (v !== values[at(i, j + 1, k)] < 0)
          quad(vx[at(i - 1, j, k - 1)], vx[at(i - 1, j, k)], vx[at(i, j, k)], vx[at(i, j, k - 1)], !v);
        if (v !== values[at(i, j, k + 1)] < 0)
          quad(vx[at(i - 1, j - 1, k)], vx[at(i, j - 1, k)], vx[at(i, j, k)], vx[at(i - 1, j, k)], !v);
      }

  return {
    position: new Float32Array(position),
    normal: new Float32Array(normal),
    ao: new Float32Array(ao),
    index: new Uint32Array(index),
  };
}

/** Turns a surface given as a formula of (u, v) into a mesh. `u` closes on itself. */
export function meshSurface(
  at: (u: number, v: number) => [number, number, number],
  around: number,
  along: number,
  occluder: Field,
): MeshData {
  const count = (around + 1) * (along + 1);
  const position = new Float32Array(count * 3), normal = new Float32Array(count * 3), ao = new Float32Array(count);
  const index: number[] = [];
  const e = 1e-4;
  for (let j = 0, n = 0; j <= along; j++)
    for (let i = 0; i <= around; i++, n++) {
      const u = i / around, v = j / along;
      const p = at(u, v), a = at(u + e, v), b = at(u - e, v), c = at(u, Math.min(1, v + e)), d = at(u, Math.max(0, v - e));
      const s = [a[0] - b[0], a[1] - b[1], a[2] - b[2]], t = [c[0] - d[0], c[1] - d[1], c[2] - d[2]];
      const nx = t[1] * s[2] - t[2] * s[1], ny = t[2] * s[0] - t[0] * s[2], nz = t[0] * s[1] - t[1] * s[0];
      const len = Math.hypot(nx, ny, nz) || 1;
      position.set(p, n * 3);
      normal.set([nx / len, ny / len, nz / len], n * 3);
      ao[n] = openness(occluder, p[0], p[1], p[2], nx / len, ny / len, nz / len);
      if (i === around || j === along) continue;
      const w = around + 1;
      index.push(n, n + w, n + 1, n + 1, n + w, n + w + 1);
    }
  return { position, normal, ao, index: new Uint32Array(index) };
}

/** How much of the room a point on a surface can see: 1 in the open, less in a corner. */
function openness(occluder: Field, x: number, y: number, z: number, ux: number, uy: number, uz: number) {
  let sum = 0, weight = 0;
  for (const [h, w] of AO_STEPS) {
    sum += w * Math.min(1, Math.max(0, occluder(x + ux * h, y + uy * h, z + uz * h) / h));
    weight += w;
  }
  return sum / weight;
}

const AO_STEPS = [
  [0.05, 0.5],
  [0.14, 1],
  [0.32, 1],
  [0.65, 0.7],
] as const;
