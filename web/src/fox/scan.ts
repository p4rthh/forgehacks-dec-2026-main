import { clamp, easeInOut } from "./spring";

type Word = { el: HTMLElement; left: number };
type Line = { left: number; right: number; top: number; bottom: number; words: Word[]; seconds: number };

/** Long enough for the light to climb from the tail to the ears before the rays come on. */
const NOTICE = 0.55;
const CHARGE = 0.62;
const FLYBACK = 0.2;
const SOLVED = 2.1;
/** The last line is the point of the sentence: read slower, then left glowing while the fox winks. */
const LAST_SLOWER = 1.5;
const LAST_GLOW = 1.3;
/** How long the letters stay blue behind the light, in line heights. */
const TRAIL = 3.4;

export type ScanPhase = "notice" | "charge" | "read" | "solved" | "done";

/** Reads one element line by line. Owns the timing and the letters; the stage draws the light. */
export class Scan {
  phase: ScanPhase = "notice";
  /** Where the light lands, in window pixels. */
  x = 0;
  y = 0;
  halfHeight = 0;
  /** 0 while the light is off, 1 while it reads, less while it jumps to the next line. */
  power = 0;

  private t = 0;
  private line = 0;
  private lineT = 0;
  private fly = 0;
  private fronts: number[];
  readonly lines: Line[];

  constructor(readonly target: HTMLElement) {
    this.lines = measure(target);
    this.fronts = this.lines.map(() => -Infinity);
    this.aim(0, 0);
    target.dataset.scanning = "";
  }

  private aim(index: number, k: number) {
    const line = this.lines[index];
    if (!line) return;
    this.x = line.left + (line.right - line.left) * k;
    this.y = (line.top + line.bottom) / 2;
    this.halfHeight = (line.bottom - line.top) / 2;
  }

  update(dt: number) {
    this.t += dt;
    if (this.phase === "notice" && this.t > NOTICE) this.phase = "charge";
    else if (this.phase === "charge") {
      this.power = clamp((this.t - NOTICE - CHARGE * 0.55) / (CHARGE * 0.45), 0, 1);
      if (this.t > NOTICE + CHARGE) this.phase = "read";
    } else if (this.phase === "read") this.read(dt);
    else if (this.phase === "solved") {
      this.power = Math.max(0, this.power - dt / 0.16);
      if (this.t > SOLVED) this.phase = "done";
    }
    this.paint(dt);
  }

  private read(dt: number) {
    const line = this.lines[this.line];
    if (this.fly > 0) {
      this.fly -= dt;
      const k = easeInOut(clamp(1 - this.fly / FLYBACK, 0, 1));
      const from = this.lines[this.line - 1];
      this.x = from.right + (line.left - from.right) * k;
      this.y = (from.top + from.bottom) / 2 + ((line.top + line.bottom - from.top - from.bottom) / 2) * k;
      this.power = 1 - 0.75 * Math.sin(Math.PI * k);
      return;
    }
    this.lineT += dt;
    const t = clamp(this.lineT / line.seconds, 0, 1);
    this.power = 1;
    this.aim(this.line, t * 0.55 + easeInOut(t) * 0.45);
    this.fronts[this.line] = this.x;
    if (t < 1) return;
    this.lineT = 0;
    if (this.line < this.lines.length - 1) {
      this.line++;
      this.fly = FLYBACK;
    } else {
      this.phase = "solved";
      delete this.target.dataset.scanning;
      this.t = 0;
    }
  }

  private paint(dt: number) {
    this.lines.forEach((line, i) => {
      // Not reached yet, or finished.
      if (!Number.isFinite(this.fronts[i])) return;
      const height = line.bottom - line.top;
      // Once the light has moved on, the colour keeps draining off the end of the line.
      const last = i === this.lines.length - 1;
      const held = last && this.phase === "solved" && this.t < LAST_GLOW;
      const reading = this.phase === "read" && i === this.line && this.fly <= 0;
      // The last line's trail is long enough to keep all of it blue.
      const trail = last ? Math.max(height * TRAIL, (line.right - line.left) / 0.35) : height * TRAIL;
      if (!reading && !held) this.fronts[i] += trail * 3.5 * dt;
      if (this.fronts[i] > line.right + trail + height) {
        line.words.forEach(clear);
        this.fronts[i] = Infinity;
      } else if (this.fronts[i] !== Infinity) {
        for (const word of line.words) {
          word.el.style.setProperty("--beam", `${(this.fronts[i] - word.left).toFixed(1)}px`);
          word.el.style.setProperty("--trail", `${trail.toFixed(0)}px`);
        }
      }
    });
  }

  /** The middle of the first line, which sets how deep in the scene the page is taken to be. */
  get centre() {
    const { left, right, top, bottom } = this.lines[0];
    return { x: (left + right) / 2, y: (top + bottom) / 2 };
  }

  /** Stops reading at once. The light goes out and the colour drains off the letters by itself. */
  finish() {
    if (this.phase !== "solved") this.t = 0;
    this.phase = "solved";
    this.t = Math.max(this.t, LAST_GLOW);
    delete this.target.dataset.scanning;
  }

  dispose() {
    delete this.target.dataset.scanning;
    this.lines.forEach((line) => line.words.forEach(clear));
  }
}

/** Back to the resting colour. How a word is drawn never changes, only where its colours sit. */
function clear({ el }: Word) {
  el.style.removeProperty("--beam");
  el.style.removeProperty("--trail");
}

/** Groups the element's words into the lines they are really laid out on. */
function measure(target: HTMLElement): Line[] {
  const lines: Line[] = [];
  for (const el of target.querySelectorAll<HTMLElement>("[data-word]")) {
    const box = el.getBoundingClientRect();
    // The word's box is larger than its letters, so that nothing of them is cut off.
    const { paddingLeft, paddingTop } = getComputedStyle(el);
    const padX = parseFloat(paddingLeft), padY = parseFloat(paddingTop);
    const top = box.top + padY, bottom = box.bottom - padY, left = box.left + padX, right = box.right - padX;
    // A hidden or empty word: nothing to read.
    if (bottom <= top || right <= left) continue;
    let line = lines.at(-1);
    if (!line || Math.abs(line.top - top) > (bottom - top) * 0.5) {
      line = { left, right, top, bottom, words: [], seconds: 0 };
      lines.push(line);
    }
    line.right = Math.max(line.right, right);
    line.words.push({ el, left: box.left });
  }
  for (const line of lines) line.seconds = clamp((line.right - line.left) / (line.bottom - line.top) / 7.5, 0.5, 1.15);
  const last = lines.at(-1);
  if (last) last.seconds *= LAST_SLOWER;
  return lines;
}
