import { clamp } from "../spring";

export const smooth = (a: number, b: number, t: number) => {
  const k = clamp((t - a) / (b - a), 0, 1);
  return k * k * (3 - 2 * k);
};
export const mix = (a: number, b: number, t: number) => a + (b - a) * t;

type Key = readonly [at: number, value: number];
/** A value that passes through these keys at a speed that never jumps: it only stops where it turns round or holds. */
export function track(keys: readonly Key[], t: number) {
  const last = keys.length - 1;
  if (t <= keys[0][0]) return keys[0][1];
  if (t >= keys[last][0]) return keys[last][1];
  let i = 1;
  while (t >= keys[i][0]) i++;
  const gap = (n: number) => keys[n][0] - keys[n - 1][0], slope = (n: number) => (keys[n][1] - keys[n - 1][1]) / gap(n);
  const speed = (n: number) => {
    if (n === 0 || n === last) return 0;
    const a = slope(n), b = slope(n + 1);
    if (a * b <= 0) return 0;
    const u = 2 * gap(n + 1) + gap(n), v = gap(n + 1) + 2 * gap(n);
    return (u + v) / (u / a + v / b);
  };
  const h = gap(i), k = (t - keys[i - 1][0]) / h, k2 = k * k, k3 = k2 * k;
  return (2 * k3 - 3 * k2 + 1) * keys[i - 1][1] + (k3 - 2 * k2 + k) * h * speed(i - 1) + (3 * k2 - 2 * k3) * keys[i][1] + (k3 - k2) * h * speed(i);
}

/** How far something has come that gathers speed from `a` to `b` and then runs on at 1. */
export const gathering = (a: number, b: number, t: number) => {
  const k = clamp((t - a) / (b - a), 0, 1);
  return (b - a) * k * k * k * (1 - k / 2) + Math.max(0, t - b);
};
/** From 0 to 1: gathers speed from `a` to `b`, runs evenly, and slows down from `c` to `d`. */
export const turning = (a: number, b: number, c: number, d: number, t: number) => (gathering(a, b, t) - gathering(c, d, t)) / ((c + d - a - b) / 2);
