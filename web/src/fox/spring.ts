/** A damped spring. Retargeting it keeps its speed, so motion can be interrupted at any moment. */
export class Spring {
  value: number;
  target: number;
  velocity = 0;

  /** `frequency` is roughly how many times a second it could swing; `damping` 1 never overshoots. */
  constructor(
    value: number,
    public frequency: number,
    public damping = 1,
  ) {
    this.value = this.target = value;
  }

  step(dt: number) {
    const w = this.frequency * Math.PI * 2;
    this.velocity += (w * w * (this.target - this.value) - 2 * this.damping * w * this.velocity) * dt;
    this.value += this.velocity * dt;
    return this.value;
  }

  kick(velocity: number) {
    this.velocity += velocity;
  }
}

export const clamp = (x: number, a: number, b: number) => Math.min(b, Math.max(a, x));
export const random = (a: number, b: number) => a + Math.random() * (b - a);
export const easeInOut = (t: number) => (t < 0.5 ? 2 * t * t : 1 - (2 - 2 * t) ** 2 / 2);
/** 0 → 1 → 0 across t 0..1, with soft shoulders `edge` wide. */
export const hump = (t: number, edge = 0.25) => {
  const s = (x: number) => {
    const c = clamp(x, 0, 1);
    return c * c * (3 - 2 * c);
  };
  return s(t / edge) * s((1 - t) / edge);
};
