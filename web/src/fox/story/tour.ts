import type { Mood } from "../fox";
import type { Box, Light } from "../stage";
import { clamp } from "../spring";
import type { Act } from "./pose";
import { mix, smooth, track } from "./ease";

// After the big phone: the fox leaps down onto the next headline, between two papers, reads both, and is there again at the end to tip its
// hat. Scrolling only says where it should be; the leap, the reading and the greeting each play by themselves, once.

/** Seconds from the crouch to standing again. */
const LEAP = 1.05;
/** It leaves once the floor it stands on is this far up the window, and goes back when it is this far down again. */
const LEAVE = 0.5, RETURN = 0.55;
/** Off the ground between these parts of the leap. This high above the straight line, in window heights. */
const AIR = { from: 0.2, to: 0.76 }, ARC = 0.1;

/** The reading, in seconds: a look, down the offer, across, down the contract, and a look at the reader. */
const READ = { offer: { from: 0.95, to: 2.55 }, contract: { from: 3.0, to: 5.3 }, done: 6.6 } as const;
/** It starts when the first line is this far down the window: beside the papers, and above them on a narrow screen. */
const NEAR = { beside: 0.46, above: 0.78 } as const;

/** The greeting: up from under the brim, paw to the hat, the tip itself, and down again. */
const GREET = { up: 0.1, paw: 0.45, tip: 1.05, back: 1.75, done: 2.9 } as const;

type Spot = { el: HTMLElement; left: number; width: number; bottom: number; height: number };
type Row = { el: HTMLElement; y: number };
type Paper = { el: HTMLElement; rows: Row[]; x: number; half: number; slope: number; top: number; bottom: number };

/** The fox standing in its box: this tall and wide, in the units the stage fits. */
const STANDS = { height: 5.95, width: 5.1 }, SITS = { height: 4.75, width: 4.75 };

const hump = (a: number, b: number, c: number, t: number) => smooth(a, b, t) * (1 - smooth(b, c, t));

export class Tour {
  /** 0 with the big phone, 1 between the papers. */
  private q = 0;
  /** At the end of the page instead. It changes over while neither place can be seen. */
  private last = false;
  /** How long it has been reading, and greeting. */
  private read = 0;
  private greet = 0;
  private finished = false;
  private height = 1;
  private spots: { check: Spot; end: Spot };
  private papers: Paper[];
  private ray: Light & { flat: { half: number; slope: number } } = { x: 0, y: 0, halfHeight: 0, power: 0, centre: { x: 0, y: 0 }, flat: { half: 0, slope: 0 } };
  private eye = { x: 0, y: 0 };

  constructor(private page: HTMLElement) {
    const spot = (name: string): Spot => ({ el: page.querySelector<HTMLElement>(`[data-fox="${name}"]`)!, left: 0, width: 1, bottom: 0, height: 1 });
    this.spots = { check: spot("check"), end: spot("end") };
    this.papers = [...page.querySelectorAll<HTMLElement>("[data-paper]")].map((el) => ({
      el,
      rows: [...el.querySelectorAll<HTMLElement>("[data-term]")].map((row) => ({ el: row, y: 0 })),
      x: 0,
      half: 0,
      slope: 0,
      top: 0,
      bottom: 0,
    }));
    // Without the fox the papers are simply finished, so only it may say that they are not.
    page.toggleAttribute("data-unread", true);
  }

  /** Where everything is on the page. Only here is the page asked. */
  measure(height: number) {
    this.height = height;
    const y = window.scrollY;
    for (const spot of Object.values(this.spots)) {
      const box = spot.el.getBoundingClientRect();
      Object.assign(spot, { left: box.left, width: box.width, bottom: box.bottom + y, height: box.height });
    }
    for (const paper of this.papers) {
      const { el, rows } = paper, box = el.getBoundingClientRect();
      for (const row of rows) {
        const own = row.el.getBoundingClientRect();
        row.y = own.top + own.height / 2 + y;
      }
      const turn = new DOMMatrix(getComputedStyle(el).transform);
      Object.assign(paper, { x: box.left + box.width / 2, half: el.offsetWidth / 2, slope: (el.offsetWidth / 2) * turn.b, top: rows[0].y - 14, bottom: rows[rows.length - 1].y + 14 });
    }
  }

  /** It has left the big phone. */
  get on() {
    return this.q > 0;
  }
  get resting() {
    return this.q === 1 && (this.last ? this.greet === 0 || this.greet >= GREET.done : this.read === 0 || this.read >= READ.done);
  }
  /** 1 while it is off the ground. */
  get air() {
    return smooth(AIR.from, AIR.from + 0.06, this.q) * (1 - smooth(AIR.to - 0.06, AIR.to, this.q));
  }
  /** From the light of the dark screen to that of the cobalt ones. */
  get day() {
    return smooth(0.25, 0.75, this.q);
  }
  /** How much of its own phone is still out of the coat. */
  get holds() {
    return 1 - smooth(0.02, 0.2, this.q);
  }

  private wants(s: number, floor: number) {
    return floor - s < this.height * (this.q > 0.5 ? RETURN : LEAVE);
  }
  private atEnd(s: number) {
    // On a phone the fox leaves the window well before the papers under it do.
    return Math.max(this.spots.check.bottom, this.papers[0].bottom, this.papers[1].bottom) - s < -this.height * 0.02;
  }
  /** The papers are where they can be read. */
  private near(s: number) {
    const { top, bottom } = this.papers[0], { height } = this;
    const share = this.spots.check.bottom < top ? NEAR.above : NEAR.beside;
    return top - s < height * share && (top + bottom) / 2 - s > height * 0.1;
  }

  /** Straight to where it belongs. `floor` is where it stood in front of the big phone, on the page. */
  jump(s: number, up: boolean, floor: number) {
    this.q = up && this.wants(s, floor) ? 1 : 0;
    this.last = this.q === 1 && this.atEnd(s);
  }

  clock(dt: number, s: number, up: boolean, floor: number) {
    const go = up && this.wants(s, floor);
    this.last = go && this.atEnd(s);
    // Past both: nobody sees how it got there.
    if (this.last) this.q = 1;
    else this.q = clamp(this.q + (go ? dt : -dt) / LEAP, 0, 1);

    const { height } = this;
    if (this.read > 0 || (this.q > 0.9 && !this.last && this.near(s))) {
      this.read = Math.min(READ.done, this.read + dt);
      // Gone before it had finished: finished all the same.
      if (this.q < 0.5 || this.last || this.papers[0].top - s > height * 0.95) this.finish();
    }
    this.shine(s);
    if (this.last && (this.greet > 0 || this.spots.end.bottom - s < height * 1.04)) this.greet = Math.min(GREET.done, this.greet + dt);
  }

  /** Every term has its answer. */
  private finish() {
    if (this.finished) return;
    this.finished = true;
    this.read = READ.done;
    for (const { rows } of this.papers) for (const { el } of rows) el.toggleAttribute("data-lit", true);
    this.page.toggleAttribute("data-read", true);
  }

  /** The line of light goes down one paper and then the other. What it passes stays lit. */
  private shine(s: number) {
    const { read, ray, papers } = this;
    ray.power = 0;
    if (read >= READ.done) this.finish();
    if (read <= 0 || read >= READ.done) return;
    const { offer, contract } = READ, over = smooth(offer.to, contract.from, read);
    // A steady pace, only taken up and put down softly.
    const down = (part: { from: number; to: number }) => {
      const k = clamp((read - part.from) / (part.to - part.from), 0, 1);
      return mix(k, k * k * (3 - 2 * k), 0.5);
    };
    const [a, b] = papers, ya = mix(a.top, a.bottom, down(offer)), yb = mix(b.top, b.bottom, down(contract));
    [[a, ya, offer.from], [b, yb, contract.from]].forEach(([paper, y, from]) => {
      if (read >= (from as number)) for (const row of (paper as Paper).rows) if (row.y <= (y as number)) row.el.toggleAttribute("data-lit", true);
    });
    if (read >= contract.to) this.page.toggleAttribute("data-read", true);
    ray.x = mix(a.x, b.x, over);
    ray.y = mix(ya, yb, over) - s;
    ray.flat.half = mix(a.half, b.half, over) * (1 - 0.55 * Math.sin(Math.PI * over));
    ray.flat.slope = mix(a.slope, b.slope, over);
    ray.halfHeight = this.height * 0.035;
    ray.power = 0.85 * smooth(offer.from - 0.2, offer.from, read) * (1 - smooth(contract.to, contract.to + 0.2, read)) * (1 - Math.sin(Math.PI * over)) * smooth(AIR.to, 0.95, this.q);
    // The depth of the page stays the same from one paper to the other.
    ray.centre.x = a.x;
    ray.centre.y = (a.top + a.bottom) / 2 - s;
  }

  get light() {
    return this.ray.power > 0 ? this.ray : null;
  }

  get mood(): Mood {
    if (this.last || this.read <= 0 || this.read >= READ.contract.to + 0.1) return "calm";
    return this.read < 0.4 ? "notice" : "scan";
  }

  /** What it looks at, in window pixels: where it will land, the light, or the reader. */
  look(s: number, box: Box) {
    const { eye, ray, read, q, last } = this;
    if (last) {
      if (this.greet >= GREET.done) return null;
      return Object.assign(eye, { x: box.left + box.width * 0.6, y: box.bottom - box.height * 0.6 });
    }
    if (q < 0.8) return Object.assign(eye, { x: this.spots.check.left + this.spots.check.width / 2, y: this.height });
    if (read > 0 && read < READ.contract.to + 0.1) return Object.assign(eye, read < READ.offer.from ? { x: this.papers[0].x, y: this.papers[0].top - s } : { x: ray.x, y: ray.y });
    if (read > 0 && read < READ.done) return Object.assign(eye, { x: box.left + box.width / 2, y: box.bottom - box.height * 0.6 });
    return null;
  }

  /** Changes the box the fox stands in. `box` comes as it is in front of the big phone. */
  place(box: Box, s: number) {
    if (!this.on) return;
    const { height, q } = this, spot = this.last ? this.spots.end : this.spots.check;
    // The box is for a sitting fox. Standing it is taller, so the picture is drawn smaller until all of it fits.
    const narrow = spot.width < 480 ? 0.25 : 0;
    const fits = (size: typeof SITS) => Math.min(spot.height / size.height, spot.width / (size.width + narrow));
    const less = fits(STANDS) / fits(SITS), wide = spot.width * less, tall = spot.height * less;
    // Until its own floor arrives, the lower edge of the window is the floor.
    const own = spot.bottom - s, reach = own - height * 0.985, soft = height * 0.02;
    const floor = this.last ? own : height * 0.985 + (reach > 0 ? 0 : reach) - soft * Math.log1p(Math.exp(-Math.abs(reach) / soft));
    const k = clamp((q - AIR.from) / (AIR.to - AIR.from), 0, 1);
    // Down first and across after: clear of the big phone and what is written on it.
    box.left = mix(box.left, spot.left + (spot.width - wide) / 2, k * k);
    box.width = mix(box.width, wide, k);
    box.height = mix(box.height, tall, k);
    box.bottom = mix(box.bottom, floor, k * k * (1.6 - 0.6 * k)) - 4 * k * (1 - k) * ARC * height;
  }

  /** What it does with its body, on top of how it stands. `phone` is what it was doing in front of the big one. */
  act(phone: Act): Act {
    const { q, read, greet } = this, out: Act = {};
    const keep = 1 - smooth(0, 0.22, q);
    if (keep > 0) for (const key in phone) out[key as keyof Act] = (phone[key as keyof Act] ?? 0) * keep;
    const add = (more: Act) => {
      for (const key in more) out[key as keyof Act] = (out[key as keyof Act] ?? 0) + (more[key as keyof Act] ?? 0);
    };
    if (q < 1) {
      const crouch = hump(0.02, 0.15, 0.25, q), air = smooth(0.19, 0.3, q) * (1 - smooth(0.66, 0.78, q)), land = hump(0.74, 0.84, 1, q);
      add({
        coat: hump(0, 0.1, 0.22, q) * 0.9,
        lift: -0.4 * crouch - 0.42 * land + 0.05 * air,
        bend: 0.34 * crouch + 0.3 * land + 0.1 * air,
        neck: 0.08 * crouch + 0.12 * land - 0.12 * air,
        plant: -0.72 * air,
        yaw: -0.4 * smooth(0, 0.2, q) * (1 - smooth(0.6, 0.9, q)),
        ears: -0.5 * crouch - 0.9 * air + 0.3 * land,
        flare: 0.16 * air + 0.05 * land,
        collar: 0.6 * air,
        raise: -0.2 * crouch + 0.55 * air - 0.2 * land,
        fan: 0.55 * air,
        hatUp: 0.1 * smooth(0.5, 0.66, q) * (1 - smooth(0.72, 0.8, q)),
        lids: 0.1 * air,
      });
    }
    if (!this.last) {
      // Between the papers it faces the reader, and turns to each paper with its whole body.
      const { offer, contract } = READ, busy = read > 0 && read < READ.done;
      const left = busy ? smooth(0.1, 0.7, read) * (1 - smooth(offer.to - 0.05, contract.from, read)) : 0;
      const right = busy ? smooth(offer.to, contract.from + 0.1, read) * (1 - smooth(contract.to, contract.to + 0.45, read)) : 0;
      const knows = busy ? hump(contract.to + 0.1, contract.to + 0.5, READ.done, read) : 0;
      add({
        yaw: 0.66 * smooth(0.55, 0.95, q) - 0.34 * left + 0.42 * right,
        bend: 0.07 * (left + right),
        push: 0.08 * (left + right),
        sway: 0.4 * right - 0.3 * left,
        fan: 0.3 * knows,
        smile: 0.75 * knows,
        browR: 0.9 * knows,
        neck: busy ? track([[contract.to + 0.45, 0], [contract.to + 0.62, 0.22], [contract.to + 0.95, 0]], read) : 0,
      });
      return out;
    }
    // At the end it stands on the other side and faces the words. It waits with its face under the brim.
    const { up, paw, tip, back, done } = GREET, wait = 1 - smooth(up, up + 0.4, greet);
    const bow = hump(tip, tip + 0.3, back + 0.25, greet), hand = smooth(paw, tip - 0.08, greet) * (1 - smooth(back - 0.05, back + 0.55, greet));
    const glad = smooth(paw, tip, greet);
    add({
      yaw: 0.8,
      salute: hand,
      neck: 0.3 * wait + 0.3 * bow,
      hat: 0.12 * wait + 0.2 * bow,
      hatUp: 0.09 * bow,
      bend: 0.05 * wait + 0.14 * bow,
      tilt: -0.08 * bow,
      ears: -0.25 * bow,
      lids: -0.4 * bow,
      smile: 0.8 * glad * (1 - 0.5 * smooth(back + 0.5, done, greet)),
      browR: 0.5 * glad * (1 - smooth(back + 0.5, done, greet)),
      sway: 0.5 * hump(paw, tip + 0.2, done, greet),
      fan: 0.35 * hump(tip, tip + 0.4, done, greet),
      raise: 0.2 * bow,
    });
    return out;
  }

  dispose() {
    this.page.removeAttribute("data-unread");
    this.page.removeAttribute("data-read");
    for (const { rows } of this.papers) for (const { el } of rows) el.removeAttribute("data-lit");
  }
}
