import { BufferAttribute, BufferGeometry, Color, ShapeUtils, Vector2 } from "three";

/** A picture of the headline: how much ink there is at each sample, `cell` pixels apart. */
export type Ink = { data: Uint8Array; /** Which line of text each sample belongs to. */ line: Uint8Array; /** And which word, from 1. */ word: Uint8Array; width: number; height: number; cell: number; /** 0xRRGGBB per line. */ colors: number[] };
export type Point = { x: number; y: number };
/** A cut right across the picture: how far down it runs at each place, and when the blade is there. */
export type Cut = { y: Float32Array; at: Float32Array; /** Pixels between two samples. */ step: number };

/** The value of a cut at `x`, and how steep it is there. */
export function along(cut: Cut, of: "y" | "at", x: number) {
  const row = cut[of], i = Math.min(row.length - 2, Math.max(0, Math.floor(x / cut.step)));
  return row[i] + (row[i + 1] - row[i]) * (x / cut.step - i);
}
export const slope = (cut: Cut, x: number) => (along(cut, "y", x + cut.step) - along(cut, "y", x - cut.step)) / (2 * cut.step);

/** Neighbouring pieces overlap by this many pixels, so the unbroken headline shows no seams. */
const OVERLAP = 0.7;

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
 * Cuts the picture of the headline along one line and then the other, which lies below it. What is left of a word on one
 * side of a cut is one block. Coordinates are pixels from the picture's top left corner, y down, except `position`, which
 * is relative to the block's own middle and has y up.
 */
export function slice(ink: Ink, cuts: readonly [Cut, Cut], em: number) {
  const { data, word, width, height, cell } = ink;
  const position: number[] = [], normal: number[] = [], pivot: number[] = [], tint: number[] = [], face: number[] = [], slip: number[] = [], tip: number[] = [];
  const thick = em * 0.13;
  type Shape = { outline: Point[]; holes: Point[][] };
  const blocks: { layer: number; shapes: Shape[]; word: number; cx: number; cy: number; wide: number; tall: number }[] = [];

  // Above the first cut, between the two, and below the second.
  const lines = cuts.map((cut) =>
    Array.from({ length: width }, (_, x) => {
      const at = (x + 0.5) * cell;
      return { y: along(cut, "y", at), flat: 1 / Math.hypot(1, slope(cut, at)) };
    }),
  );
  // How much of each word is on each side. A sliver stays with the larger part next to it: only pieces with some weight fall.
  const count = word.reduce((a, b) => Math.max(a, b), 0) + 1, much = new Float64Array(count * 3), stays = new Int8Array(count * 3), lineOf = new Uint8Array(count);
  const zone = (x: number, py: number) => (py < lines[0][x].y ? 0 : py < lines[1][x].y ? 1 : 2);
  for (let i = 0; i < word.length; i++) {
    if (!word[i]) continue;
    lineOf[word[i]] = ink.line[i];
    much[word[i] * 3 + zone(i % width, (((i / width) | 0) + 0.5) * cell)] += (data[i] / 255) * cell * cell;
  }
  for (let n = 1; n < count; n++) {
    const sizes = [0, 1, 2].map((k) => much[n * 3 + k]), whole = sizes[0] + sizes[1] + sizes[2];
    for (let k = 0; k < 3; k++) {
      const next = k === 1 ? (sizes[0] > sizes[2] ? 0 : 2) : 1;
      stays[n * 3 + k] = sizes[k] < whole * 0.2 && sizes[next] > sizes[k] ? next : k;
    }
    for (let k = 0; k < 3; k++) stays[n * 3 + k] = stays[n * 3 + stays[n * 3 + k]];
  }
  for (let layer = 0; layer < 3; layer++) {
    const w = width + 4, h = height + 4, field = new Float32Array(w * h).fill(-1);
    for (let y = 0; y < height; y++)
      for (let x = 0; x < width; x++) {
        const covered = data[y * width + x];
        if (!covered) continue;
        const py = (y + 0.5) * cell, of = word[y * width + x] * 3, side = zone(x, py);
        // Given away, or taken in whole.
        if (stays[of + layer] !== layer) continue;
        // Ink goes from none to full over about one sample.
        let v = (covered - 127.5) / 127.5;
        const taken = side !== layer && stays[of + side] === layer;
        if (layer > 0 && !taken) v = Math.min(v, ((py - lines[layer - 1][x].y) * lines[layer - 1][x].flat + OVERLAP / 2) / cell);
        if (layer < 2 && !taken) v = Math.min(v, ((lines[layer][x].y - py) * lines[layer][x].flat + OVERLAP / 2) / cell);
        field[(y + 2) * w + x + 2] = Math.max(-1, v);
      }
    const loops = trace(field, w, h).map((loop) => simplify(loop.map((p) => ({ x: (p.x - 1.5) * cell, y: (p.y - 1.5) * cell })), 0.16));
    const holes = loops.filter((loop) => loop.length > 2 && area(loop) > 1);
    const parts = new Map<number, Shape[]>();
    for (const outline of loops) {
      if (outline.length < 3 || area(outline) > -1) continue;
      const votes = new Map<number, number>();
      for (const p of outline) {
        const n = word[Math.min(height - 1, Math.max(0, Math.round(p.y / cell - 0.5))) * width + Math.min(width - 1, Math.max(0, Math.round(p.x / cell - 0.5)))];
        if (n) votes.set(n, (votes.get(n) ?? 0) + 1);
      }
      const n = [...votes].sort((a, b) => b[1] - a[1])[0]?.[0] ?? 1;
      parts.set(n, [...(parts.get(n) ?? []), { outline, holes: holes.filter((hole) => holds(outline, hole[0])) }]);
    }
    for (const [n, shapes] of parts) {
      const [x0, x1, y0, y1] = shapes.flatMap((s) => s.outline).reduce(([a, b, c, d], p) => [Math.min(a, p.x), Math.max(b, p.x), Math.min(c, p.y), Math.max(d, p.y)], [1e9, -1e9, 1e9, -1e9]);
      blocks.push({ layer, shapes, word: n, cx: (x0 + x1) / 2, cy: (y0 + y1) / 2, wide: x1 - x0, tall: y1 - y0 });
    }
  }

  for (const { layer, shapes, word: n, cx, cy, wide, tall } of blocks) {
    // It slides down the cut it lies on, together with everything else on that cut. The lowest runs out of support first.
    const k = layer < 2 ? slope(cuts[layer], (width * cell) / 2) : -slope(cuts[1], (width * cell) / 2) * 0.25, way = Math.sign(k) || 1, run = Math.hypot(1, k);
    const ahead = blocks.filter((o) => o.layer === layer && (o.cx - cx) * way > 1).length;
    const begins = [0, 0.07, 0.2][layer], leaves = begins + (layer < 2 ? 0.15 + 0.04 * ahead : 0.02 * ahead);
    // The longer it is, the slower it turns.
    const turn = (way * (layer < 2 ? 1.5 : 0.5) * em) / Math.max(em * 0.6, Math.hypot(wide, tall));
    const line = lineOf[n], color = new Color(ink.colors[line]);
    const put = (p: Point, z: number, normals: readonly [number, number, number], kind: number) => {
      position.push(p.x - cx, cy - p.y, z);
      normal.push(...normals);
      pivot.push(cx, cy);
      tint.push(color.r, color.g, color.b);
      face.push(kind);
      // Which way down, y up, and how much of its weight pulls it that way.
      slip.push(way / run, -Math.abs(k) / run, layer < 2 ? Math.abs(k) / run : 0);
      tip.push(begins, leaves, turn);
    };
    const vectors = (loop: Point[]) => loop.map((p) => new Vector2(p.x, p.y));
    for (const { outline, holes } of shapes) {
      const flat = [outline, ...holes].flat();
      for (const [a, b, c] of ShapeUtils.triangulateShape(vectors(outline), holes.map(vectors))) {
        // Whichever way round the triangles come, the front faces the reader.
        const [p, q, r] = [flat[a], flat[b], flat[c]];
        const turned = (q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x) > 0;
        const [q1, r1] = turned ? [r, q] : [q, r];
        for (const v of [p, q1, r1]) put(v, 0, [0, 0, 1], 0);
        for (const v of [p, r1, q1]) put(v, -thick, [0, 0, -1], 2);
      }
      for (const loop of [outline, ...holes])
        loop.forEach((p, i) => {
          const q = loop[(i + 1) % loop.length];
          const dx = q.x - p.x, dy = q.y - p.y, length = Math.hypot(dx, dy) || 1;
          const m = [-dy / length, -dx / length, 0] as const;
          for (const [v, z] of [[p, 0], [p, -thick], [q, 0], [q, 0], [p, -thick], [q, -thick]] as const) put(v, z, m, 1);
        });
    }
  }

  const geometry = new BufferGeometry();
  const set = (name: string, values: number[], size: number) => geometry.setAttribute(name, new BufferAttribute(new Float32Array(values), size));
  set("position", position, 3);
  set("normal", normal, 3);
  set("pivot", pivot, 2);
  set("tint", tint, 3);
  set("face", face, 1);
  set("slip", slip, 3);
  set("tip", tip, 3);
  return { geometry, pieces: blocks.length };
}
