import { BufferAttribute, BufferGeometry, Color, ShapeUtils, Vector2 } from "three";

/** A picture of the headline: how much ink there is at each sample, `cell` pixels apart. */
export type Ink = { data: Uint8Array; /** Which line of text each sample belongs to. */ line: Uint8Array; width: number; height: number; cell: number; /** 0xRRGGBB per line. */ colors: number[] };
export type Point = { x: number; y: number };
/** Where a bullet goes through: how large the hole is, and when. */
export type Hole = Point & { r: number; at: number };

/** The torn edge of a hole, as a distance from it: negative is inside. */
const tear = (hole: Hole, x: number, y: number) => {
  const dx = x - hole.x, dy = y - hole.y, a = Math.atan2(dy, dx), turn = hole.x * 0.7 + hole.y;
  return Math.hypot(dx, dy) - hole.r * (1 + 0.16 * Math.sin(a * 3 + turn) + 0.11 * Math.sin(a * 5 - turn * 2));
};

/** Neighbouring pieces overlap by this many pixels, so the unbroken headline shows no seams. */
const OVERLAP = 0.7;

/** Always the same pieces for the same words. */
function dice(seed: number) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Four pieces meet at every hole, so the cracks run from hole to hole; larger ones fill what is left. */
function seeds(ink: Ink, hits: Hole[], em: number, roll: () => number) {
  const w = ink.width * ink.cell, h = ink.height * ink.cell, points: Point[] = [];
  for (const hit of hits) {
    const turn = roll() * 6.28;
    for (let i = 0; i < 4; i++) {
      const a = turn + ((i + 0.5 * (roll() - 0.5)) / 4) * Math.PI * 2, far = 0.15 * em;
      points.push({ x: hit.x + Math.cos(a) * far, y: hit.y + Math.sin(a) * far });
    }
  }
  const step = 0.36 * em;
  for (let y = step / 2; y < h + step; y += step)
    for (let x = step / 2; x < w + step; x += step) {
      const p = { x: x + (roll() - 0.5) * step * 0.95, y: y + (roll() - 0.5) * step * 0.95 };
      if (hits.every((hit) => Math.hypot(p.x - hit.x, p.y - hit.y) > 0.3 * em)) points.push(p);
    }
  return points;
}

/** Outlines where `field` crosses zero, on a small grid. Positive is inside. */
function trace(field: Float32Array, w: number, h: number): Point[][] {
  const next = new Map<number, { to: number; at: Point }>();
  const value = (x: number, y: number) => field[y * w + x];
  // An edge of the grid is named by its first sample, doubled, plus 1 if it runs down.
  const across = (x: number, y: number) => (y * w + x) * 2, down = (x: number, y: number) => (y * w + x) * 2 + 1;
  const cut = (a: number, b: number) => a / (a - b);
  const pointOn = (edge: number): Point => {
    const i = edge >> 1, x = i % w, y = (i / w) | 0;
    return edge & 1 ? { x, y: y + cut(value(x, y), value(x, y + 1)) } : { x: x + cut(value(x, y), value(x + 1, y)), y };
  };
  const link = (from: number, to: number) => next.set(from, { to, at: pointOn(from) });
  for (let y = 0; y < h - 1; y++)
    for (let x = 0; x < w - 1; x++) {
      const a = value(x, y) > 0, b = value(x + 1, y) > 0, c = value(x + 1, y + 1) > 0, d = value(x, y + 1) > 0;
      const kind = (a ? 1 : 0) | (b ? 2 : 0) | (c ? 4 : 0) | (d ? 8 : 0);
      if (!kind || kind === 15) continue;
      const top = across(x, y), right = down(x + 1, y), bottom = across(x, y + 1), left = down(x, y);
      // The inside is always on the same hand, so outlines and holes run opposite ways.
      if (kind === 1) link(left, top);
      else if (kind === 2) link(top, right);
      else if (kind === 3) link(left, right);
      else if (kind === 4) link(right, bottom);
      else if (kind === 5) (link(left, top), link(right, bottom));
      else if (kind === 6) link(top, bottom);
      else if (kind === 7) link(left, bottom);
      else if (kind === 8) link(bottom, left);
      else if (kind === 9) link(bottom, top);
      else if (kind === 10) (link(top, right), link(bottom, left));
      else if (kind === 11) link(bottom, right);
      else if (kind === 12) link(right, left);
      else if (kind === 13) link(right, top);
      else link(top, left);
    }
  const loops: Point[][] = [];
  while (next.size) {
    const start = next.keys().next().value!;
    const loop: Point[] = [];
    for (let edge = start; next.has(edge); ) {
      const { to, at } = next.get(edge)!;
      next.delete(edge);
      loop.push(at);
      edge = to;
    }
    if (loop.length > 2) loops.push(loop);
  }
  return loops;
}

/** Drops points that lie on a straight line between their neighbours. */
function simplify(loop: Point[], within: number): Point[] {
  const keep = new Uint8Array(loop.length);
  const visit = (a: number, b: number) => {
    const p = loop[a], q = loop[b % loop.length];
    const dx = q.x - p.x, dy = q.y - p.y, length = Math.hypot(dx, dy);
    let far = within, at = -1;
    for (let i = a + 1; i < b; i++) {
      const o = loop[i];
      const d = length > 1e-6 ? Math.abs((o.x - p.x) * dy - (o.y - p.y) * dx) / length : Math.hypot(o.x - p.x, o.y - p.y);
      if (d > far) (far = d), (at = i);
    }
    if (at < 0) return;
    keep[at] = 1;
    visit(a, at);
    visit(at, b);
  };
  const half = loop.length >> 1;
  keep[0] = keep[half] = 1;
  visit(0, half);
  visit(half, loop.length);
  return loop.filter((_, i) => keep[i]);
}

const area = (loop: Point[]) => loop.reduce((sum, p, i) => sum + p.x * loop[(i + 1) % loop.length].y - loop[(i + 1) % loop.length].x * p.y, 0) / 2;
const holds = (loop: Point[], p: Point) => {
  let inside = false;
  for (let i = 0, j = loop.length - 1; i < loop.length; j = i++) {
    const a = loop[i], b = loop[j];
    if (a.y > p.y !== b.y > p.y && p.x < ((b.x - a.x) * (p.y - a.y)) / (b.y - a.y) + a.x) inside = !inside;
  }
  return inside;
};

/**
 * Breaks the picture of the headline into solid pieces of its letters. Coordinates are pixels from the picture's
 * top left corner, y down, except `position`, which is relative to each piece's own middle and has y up.
 */
export function shatter(ink: Ink, hits: Hole[], em: number) {
  const roll = dice(7);
  const points = seeds(ink, hits, em, roll);
  const { data, width, height, cell } = ink;

  // Which piece each sample belongs to, and which pieces touch. Seeds are looked up in a coarse grid.
  const bin = em * 0.4, columns = Math.ceil((width * cell) / bin) + 4;
  const bins = new Map<number, number[]>();
  const binOf = (x: number, y: number) => (Math.floor(y / bin) + 2) * columns + Math.floor(x / bin) + 2;
  points.forEach((p, i) => {
    const key = binOf(p.x, p.y);
    if (bins.has(key)) bins.get(key)!.push(i);
    else bins.set(key, [i]);
  });
  const boxes = points.map(() => ({ x0: Infinity, y0: Infinity, x1: -1, y1: -1 }));
  for (let y = 0; y < height; y++)
    for (let x = 0; x < width; x++) {
      if (!data[y * width + x]) continue;
      const px = (x + 0.5) * cell, py = (y + 0.5) * cell, home = binOf(px, py);
      let best = -1, near = Infinity;
      for (let j = -2; j <= 2; j++)
        for (let i = -2; i <= 2; i++)
          for (const n of bins.get(home + j * columns + i) ?? []) {
            const d = (points[n].x - px) ** 2 + (points[n].y - py) ** 2;
            if (d < near) (near = d), (best = n);
          }
      if (best < 0) continue;
      const box = boxes[best];
      box.x0 = Math.min(box.x0, x);
      box.x1 = Math.max(box.x1, x);
      box.y0 = Math.min(box.y0, y);
      box.y1 = Math.max(box.y1, y);
    }

  const position: number[] = [], normal: number[] = [], pivot: number[] = [], random: number[] = [], tint: number[] = [], face: number[] = [], first: number[] = [], second: number[] = [], rim: number[] = [];
  const thick = em * 0.085;
  let pieces = 0;

  /** `plug` is the hole this piece is shot out of. */
  const add = (outline: Point[], holes: Point[][], plug?: Hole) => {
    const size = area(outline);
    const x0 = Math.min(...outline.map((p) => p.x)), x1 = Math.max(...outline.map((p) => p.x));
    const y0 = Math.min(...outline.map((p) => p.y)), y1 = Math.max(...outline.map((p) => p.y));
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    // The line that most of its edge lies in.
    const votes = ink.colors.map(() => 0);
    for (const p of outline)
      for (const [i, j] of [[0, 0], [1, 0], [0, 1], [1, 1]]) {
        const n = (Math.floor(p.y / cell - 0.5) + j) * width + Math.floor(p.x / cell - 0.5) + i;
        if (data[n] > 200) votes[ink.line[n]]++;
      }
    const color = new Color(ink.colors[votes.indexOf(Math.max(...votes))]);
    const dice4 = [roll(), roll(), roll(), roll()];
    // 0 a crumb, 1 a large piece: crumbs fly further.
    const weight = Math.min(1, Math.abs(size) / (em * em * 0.07));
    // The two holes it feels most: when each is made, which way it is pushed, and how hard. A plug has only its own.
    const felt = hits
      .map((hit) => ({ hit, d: Math.hypot(cx - hit.x, cy - hit.y) / em }))
      .sort((a, b) => a.d - b.d)
      .slice(0, 2)
      .map(({ hit, d }) => [hit.at + d * 0.05, (cx - hit.x) / em / (d + 0.05), (hit.y - cy) / em / (d + 0.05), Math.exp(-d * 3.4)]);
    const [near, next] = plug ? [[plug.at, roll() - 0.5, roll() - 0.5, -1], [0, 0, 0, 0]] : [felt[0] ?? [99, 0, 0, 0], felt[1] ?? [99, 0, 0, 0]];
    const put = (p: Point, z: number, n: readonly [number, number, number], kind: number) => {
      position.push(p.x - cx, cy - p.y, z);
      normal.push(...n);
      pivot.push(cx, cy, weight);
      random.push(...dice4);
      tint.push(color.r, color.g, color.b);
      face.push(kind);
      first.push(...near);
      second.push(...next);
      const torn = plug ? undefined : hits.find((hit) => Math.abs(tear(hit, p.x, p.y)) < cell * 1.6);
      rim.push(torn ? torn.at : 99);
    };
    const flat = [outline, ...holes].flat();
    const vectors = (loop: Point[]) => loop.map((p) => new Vector2(p.x, p.y));
    for (const [a, b, c] of ShapeUtils.triangulateShape(vectors(outline), holes.map(vectors))) {
      // Whichever way round the triangles come, the front faces the reader.
      const [p, q, r] = [flat[a], flat[b], flat[c]];
      const turn = (q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x) > 0;
      const [q1, r1] = turn ? [r, q] : [q, r];
      for (const v of [p, q1, r1]) put(v, 0, [0, 0, 1], 0);
      for (const v of [p, r1, q1]) put(v, -thick, [0, 0, -1], 2);
    }
    for (const loop of [outline, ...holes])
      loop.forEach((p, i) => {
        const q = loop[(i + 1) % loop.length];
        const dx = q.x - p.x, dy = q.y - p.y, length = Math.hypot(dx, dy) || 1;
        const n = [-dy / length, -dx / length, 0] as const;
        for (const [v, z] of [[p, 0], [p, -thick], [q, 0], [q, 0], [p, -thick], [q, -thick]] as const) put(v, z, n, 1);
      });
    pieces++;
  };

  points.forEach((seed, index) => {
    const box = boxes[index];
    if (box.x1 < 0) return;
    // Two samples of room, so every outline closes.
    const x0 = box.x0 - 3, y0 = box.y0 - 3, w = box.x1 - x0 + 4, h = box.y1 - y0 + 4;
    const reach = Math.hypot(w, h) * cell;
    const others = points.filter((o, i) => i !== index && Math.hypot(o.x - seed.x, o.y - seed.y) < reach * 2);
    const torn = hits.filter((hit) => Math.hypot(hit.x - seed.x, hit.y - seed.y) < reach * 1.5 + hit.r * 2);
    const field = new Float32Array(w * h).fill(-1);
    for (let y = 1; y < h - 1; y++)
      for (let x = 1; x < w - 1; x++) {
        const sx = x + x0, sy = y + y0;
        const covered = sx < 0 || sy < 0 || sx >= width || sy >= height ? 0 : data[sy * width + sx];
        // Ink goes from none to full over about one sample.
        let v = (covered - 127.5) / 127.5;
        if (v > -1) {
          const px = (sx + 0.5) * cell, py = (sy + 0.5) * cell;
          for (const hit of torn) v = Math.min(v, tear(hit, px, py) / cell);
          if (v > -1) for (const o of others) {
            const dx = o.x - seed.x, dy = o.y - seed.y, length = Math.hypot(dx, dy);
            const inside = -((px - (seed.x + o.x) / 2) * dx + (py - (seed.y + o.y) / 2) * dy) / length + OVERLAP;
            v = Math.min(v, inside / cell);
          }
        }
        field[y * w + x] = v;
      }
    const loops = trace(field, w, h).map((loop) => simplify(loop.map((p) => ({ x: (p.x + x0 + 0.5) * cell, y: (p.y + y0 + 0.5) * cell })), 0.16));
    const outlines = loops.filter((loop) => loop.length > 2 && area(loop) < -1);
    const holes = loops.filter((loop) => loop.length > 2 && area(loop) > 1);
    for (const outline of outlines) add(outline, holes.filter((hole) => holds(outline, hole[0])));
  });

  // What each bullet knocks out. Until then it fills its hole without a seam.
  for (const hit of hits) {
    const x0 = Math.floor((hit.x - hit.r * 1.4) / cell) - 3, y0 = Math.floor((hit.y - hit.r * 1.4) / cell) - 3;
    const n = Math.ceil((hit.r * 2.8) / cell) + 7;
    const field = new Float32Array(n * n).fill(-1);
    for (let y = 1; y < n - 1; y++)
      for (let x = 1; x < n - 1; x++) {
        const sx = x + x0, sy = y + y0;
        const covered = sx < 0 || sy < 0 || sx >= width || sy >= height ? 0 : data[sy * width + sx];
        field[y * n + x] = Math.min((covered - 127.5) / 127.5, (OVERLAP - tear(hit, (sx + 0.5) * cell, (sy + 0.5) * cell)) / cell);
      }
    for (const loop of trace(field, n, n)) {
      const outline = simplify(loop.map((p) => ({ x: (p.x + x0 + 0.5) * cell, y: (p.y + y0 + 0.5) * cell })), 0.16);
      if (outline.length > 2 && area(outline) < -1) add(outline, [], hit);
    }
  }

  const geometry = new BufferGeometry();
  const set = (name: string, values: number[], size: number) => geometry.setAttribute(name, new BufferAttribute(new Float32Array(values), size));
  set("position", position, 3);
  set("normal", normal, 3);
  set("pivot", pivot, 3);
  set("dice", random, 4);
  set("tint", tint, 3);
  set("face", face, 1);
  set("first", first, 4);
  set("second", second, 4);
  set("rim", rim, 1);
  return { geometry, pieces };
}
