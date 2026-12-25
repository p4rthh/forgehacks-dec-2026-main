import { clamp, Spring } from "../spring";
import { mix, smooth } from "./ease";
import { across, ARRIVES, FEE, FROM, JOLTS, LASER, look, MOVING, PAY, TO } from "./script";

/** How the big phone stands once it is there, in degrees, and how far away the eye is, in units. */
const POSE = { x: 2, y: 15, z: -1 }, EYE = 190;
/** A step that is skipped, and one that is taken back, still go by; only much faster. */
const SKIP = 0.28, REWIND = 0.45;
const RADIANS = Math.PI / 180;

/** Runs the big phone. The scroll says which step; the step then plays by itself, and `t` is where it has got to. */
export class Film {
  t = 0;
  step = 0;
  /** The light that passes over the numbers, in window pixels. */
  readonly light = { x: 0, y: 0, halfHeight: 0, power: 0, centre: { x: 0, y: 0 } };
  private pace = 0;
  private toward = 0;
  private phone: HTMLElement;
  private tilt: HTMLElement;
  private shine: HTMLElement;
  private parts: { name: string; all: (HTMLElement | SVGElement)[]; drawn: string }[];
  private steps: HTMLElement[];
  private drawn = "";
  private unit = 1;
  private fine = 1;
  private at = { x: 0, y: 0 };
  private jolt = new Spring(0, 5, 0.42);
  private leanX = new Spring(0, 0.9, 1);
  private leanY = new Spring(0, 0.9, 1);

  constructor(private stage: HTMLElement, section: HTMLElement) {
    this.phone = stage.querySelector<HTMLElement>("[data-phone]")!;
    this.tilt = stage.querySelector<HTMLElement>("[data-tilt]")!;
    this.shine = stage.querySelector<HTMLElement>("[data-shine]")!;
    this.parts = MOVING.map((name) => ({ name, all: [...stage.querySelectorAll<HTMLElement>(`[data-part="${name}"]`)], drawn: "" }));
    this.steps = [...section.querySelectorAll<HTMLElement>("[data-step]")];
  }

  /** Where the phone is inside its screen. Only here is the page asked. */
  measure() {
    const phone = this.phone.getBoundingClientRect(), stage = this.stage.getBoundingClientRect();
    this.unit = phone.width / 38.4;
    this.at.x = phone.left - stage.left + phone.width / 2;
    this.at.y = phone.top - stage.top + phone.height / 2;
    this.fine = parseFloat(getComputedStyle(this.phone).getPropertyValue("--fine")) || 1;
    this.drawn = "";
  }

  /** Turned to: the step plays from its beginning. */
  begin(step: number) {
    this.mark(step);
    this.t = FROM[step];
    this.pace = 0;
  }

  get resting() {
    return this.t === TO[this.step];
  }
  get playing() {
    return this.pace === 1;
  }

  private mark(step: number) {
    this.step = step;
    this.steps.forEach((li, i) => li.toggleAttribute("data-now", i === step));
  }

  /** `on`: the fox is there. Without it everything runs back to before the beginning. */
  clock(dt: number, on: boolean, step: number) {
    if (step !== this.step) this.mark(step);
    const first = !on ? 0 : step ? FROM[step] : 0, last = on ? TO[step] : 0;
    const before = this.t;
    if (this.t < first || this.t > last) {
      const goal = this.t < first ? first : last;
      // The same time for any distance, but never slower than it plays.
      if (this.toward !== goal || Math.abs(this.pace) <= 1) {
        const way = goal - this.t;
        this.pace = Math.sign(way) * Math.max(1.5, Math.abs(way) / (way > 0 ? SKIP : REWIND));
      }
      this.toward = goal;
      this.t = goal > this.t ? Math.min(goal, this.t + this.pace * dt) : Math.max(goal, this.t + this.pace * dt);
    } else {
      this.pace = 1;
      this.t = Math.min(last, this.t + dt);
    }
    if (this.playing) for (const { at, by } of JOLTS) if (before < at && this.t >= at) this.jolt.kick(by * 16);
  }

  /** From a place on the phone's screen to the window. */
  point(x: number, y: number, top: number, out: { x: number; y: number }) {
    const dx = (x - 18) * this.unit, dy = (y - 34.5) * this.unit, eye = EYE * this.unit;
    const near = eye / (eye + dx * Math.sin(POSE.y * RADIANS));
    out.x = this.at.x + dx * Math.cos(POSE.y * RADIANS) * near;
    out.y = top + this.at.y + (dy + dx * Math.sin(POSE.z * RADIANS)) * near;
    return out;
  }

  /** Writes the picture. `lean` is where the pointer is, -1..1 each way; `top` where the screen begins in the window. */
  draw(dt: number, top: number, height: number, lean: { x: number; y: number }) {
    const { t } = this, shown = t > 0 && top > -height && top < height;
    this.phone.style.visibility = shown ? "visible" : "hidden";
    this.light.power = 0;
    if (!shown) return;
    this.leanX.target = lean.x;
    this.leanY.target = lean.y;
    const steps = Math.ceil(dt / 0.01);
    for (let i = 0; i < steps; i++) for (const s of [this.jolt, this.leanX, this.leanY]) s.step(dt / steps);
    // One entrance, for the phone as a whole: up from below, turning to the fox as it comes.
    const k = 1 - (1 - clamp(t / ARRIVES, 0, 1)) ** 4, away = 1 - k;
    const y = 52 * away + this.jolt.value * 0.6;
    const turnX = POSE.x + 14 * away - this.leanY.value * 1.6 + this.jolt.value * 0.7, turnY = POSE.y + 24 * away + this.leanX.value * 2.4;
    const whole = `translate3d(0, ${y.toFixed(3)}em, 0) rotateX(${turnX.toFixed(3)}deg) rotateY(${turnY.toFixed(3)}deg) rotateZ(${(POSE.z - 5 * away).toFixed(3)}deg) scale(${1 / this.fine})`;
    if (whole !== this.drawn) {
      this.drawn = whole;
      this.tilt.style.transform = whole;
      this.shine.style.transform = `translateX(${(this.leanX.value * -3 - 22 * away).toFixed(2)}em)`;
      this.phone.style.opacity = `${smooth(0, 0.22, t)}`;
    }
    for (const part of this.parts) {
      const next = look(part.name, t), key = `${next.transform}${next.opacity}${next.clipPath}`;
      if (key === part.drawn) continue;
      part.drawn = key;
      for (const { style } of part.all) {
        if (next.transform) style.transform = next.transform;
        if (next.opacity) style.opacity = next.opacity;
        if (next.clipPath) style.clipPath = next.clipPath;
        if (next.visibility) style.visibility = next.visibility;
      }
    }
    if (!LASER || !this.playing) return;
    for (const row of [PAY, FEE]) {
      const power = smooth(row.from - 0.16, row.from, t) * (1 - smooth(row.to, row.to + 0.14, t));
      if (power <= 0) continue;
      this.point(across(row, t), row.y, top, this.light);
      this.point(18, row.y, top, this.light.centre);
      this.light.halfHeight = this.unit * mix(3, 4.6, power);
      this.light.power = power;
    }
  }

  dispose() {
    this.phone.removeAttribute("style");
    this.steps.forEach((li, i) => li.toggleAttribute("data-now", i === 0));
  }
}
