import type { Mood } from "../fox";
import type { Box, Light } from "../stage";
import { clamp, Follow } from "../spring";
import type { Detective, Goal } from "./detective";
import type { Act } from "./pose";
import { mix, smooth, turning } from "./ease";

// After the big phone: the fox leaps down onto the next headline, between two papers, reads both, and is there again at the end, looking
// for the last button (detective.ts). The leap and the search play by themselves. The reading does not: it is wherever the scroll has got to.

/** Seconds from the crouch to standing again. */
const LEAP = 1.05;
/** It leaves once the floor it stands on is this far up the window, and goes back when it is this far down again. */
const LEAVE = 0.5, RETURN = 0.55;
/** Off the ground between these parts of the leap. This high above the straight line, in window heights. */
const AIR = { from: 0.2, to: 0.76 }, ARC = 0.1;

/**
 * The reading, in shares of the scroll while the papers stay in place: down the offer, one calm turn of the head, down
 * the contract. The rest is for looking at the finished papers. How long that scroll is, is `--reading` in
 * what-we-check.module.css.
 */
const READ = { offer: { from: 0.04, to: 0.35 }, contract: { from: 0.63, to: 0.92 } } as const;
/** Where the papers do not stay in place, one line of light lies over both: this far down the window at most. */
const LOWEST = 0.75;
/**
 * How it goes after the scroll: a notch of the wheel becomes one move of a third of a second. `most` is the top speed,
 * in readings a second. The body comes after the head.
 */
const PACE = { light: 14, most: 0.7, body: 7 } as const;
/** So far past the papers, as a share of the window, nothing is followed any more: all is as it ends. */
const PAST = 0.35;
/** How much of the way to the papers it turns its head. The eyes do the rest. */
const TURNS = 0.33;

/** At the end it sets off once this share of its box is in the window, or half of it for this many seconds. */
const ARRIVES = { most: 0.84, half: 0.5, after: 0.9 } as const;

type Spot = { el: HTMLElement; left: number; width: number; bottom: number; height: number };
type Row = { el: HTMLElement; y: number; lit: boolean };
type Paper = { el: HTMLElement; rows: Row[]; x: number; half: number; slope: number; top: number; bottom: number };

/** The fox standing in its box: this tall and wide, in the units the stage fits. */
const STANDS = { height: 5.95, width: 5.1 }, SITS = { height: 4.75, width: 4.75 };

const hump = (a: number, b: number, c: number, t: number) => smooth(a, b, t) * (1 - smooth(b, c, t));

export class Tour {
  /** 0 with the big phone, 1 between the papers. */
  private q = 0;
  /** At the end of the page instead. It changes over while neither place can be seen. */
  private last = false;
  /** How far the reading is, 0 to 1: just behind where the scroll wants it. */
  private follow = new Follow(0, PACE.light, PACE.most);
  private goal = 0;
  /** How far its body is turned to the offer (-1) or the contract (1). */
  private side = new Follow(0, PACE.body);
  /** For how long half of the last screen's fox could have been seen. */
  private near = 0;
  /** The last button, by its place on the page and in the window. */
  private button: HTMLElement;
  /** Where the last screen begins on the page. */
  private lastTop = 0;
  private finds: Goal = { left: 0, right: 1, top: 0, bottom: 1 };
  private findsAt: Goal = { left: 0, right: 1, top: 0, bottom: 1 };
  /** Seen as finished by the page. */
  private told = false;
  private height = 1;
  private track: HTMLElement;
  private screen: HTMLElement;
  /** Where the screen with the papers begins on the page, how long it stays in place, and where the light falls if it does not. */
  private begins = 0;
  private stay = 0;
  /** How much taller than the window it is, with large letters. That much goes by before it stays. */
  private skip = 0;
  private line = 0;
  private spots: { check: Spot; end: Spot };
  private papers: Paper[];
  private ray: Light & { flat: { half: number; slope: number } } = { x: 0, y: 0, halfHeight: 0, power: 0, centre: { x: 0, y: 0 }, flat: { half: 0, slope: 0 } };
  /** Where on the papers its eyes are, and what it looks at in the end. */
  private eye = { x: 0, y: 0 };
  private seen = { x: 0, y: 0 };

  constructor(private page: HTMLElement, private detective: Detective) {
    const spot = (name: string): Spot => ({ el: page.querySelector<HTMLElement>(`[data-fox="${name}"]`)!, left: 0, width: 1, bottom: 0, height: 1 });
    this.spots = { check: spot("check"), end: spot("end") };
    this.papers = [...page.querySelectorAll<HTMLElement>("[data-paper]")].map((el) => ({
      el,
      rows: [...el.querySelectorAll<HTMLElement>("[data-term]")].map((row) => ({ el: row, y: 0, lit: false })),
      x: 0,
      half: 0,
      slope: 0,
      top: 0,
      bottom: 0,
    }));
    this.button = page.querySelector<HTMLElement>("[data-goal]")!;
    this.screen = page.querySelector<HTMLElement>("[data-screen]")!;
    this.track = this.screen.parentElement!;
    // Without the fox the papers are simply finished, so only it may say that they are not.
    page.toggleAttribute("data-unread", true);
  }

  /** Where everything is on the page. Only here is the page asked. */
  measure(height: number) {
    this.height = height;
    const y = window.scrollY;
    // Everything on the screen with the papers is kept by its place on that screen, which itself may stay for a while.
    const tall = this.screen.offsetHeight, extra = this.track.offsetHeight - tall;
    this.stay = extra > 2 ? extra : 0;
    this.skip = this.stay ? Math.max(0, tall - height) : 0;
    this.screen.style.top = this.skip ? `${-this.skip}px` : "";
    const screen = this.screen.getBoundingClientRect();
    this.begins = this.track.getBoundingClientRect().top + y + this.skip;
    for (const spot of Object.values(this.spots)) {
      const box = spot.el.getBoundingClientRect(), from = spot === this.spots.end ? -y : screen.top;
      Object.assign(spot, { left: box.left, width: box.width, bottom: box.bottom - from, height: box.height });
    }
    this.lastTop = this.button.closest("section")!.getBoundingClientRect().top + y;
    const { left, right, top, bottom } = this.button.getBoundingClientRect();
    Object.assign(this.finds, { left, right, top: top + y, bottom: bottom + y });
    for (const paper of this.papers) {
      const { el, rows } = paper, box = el.getBoundingClientRect();
      for (const row of rows) {
        const own = row.el.getBoundingClientRect();
        row.y = own.top + own.height / 2 - screen.top;
      }
      const turn = new DOMMatrix(getComputedStyle(el).transform);
      Object.assign(paper, { x: box.left + box.width / 2, half: el.offsetWidth / 2, slope: (el.offsetWidth / 2) * turn.b, top: rows[0].y - 14, bottom: rows[rows.length - 1].y + 14 });
    }
    // A link to the papers lands where the light is about to reach the first line.
    const lands = parseFloat(getComputedStyle(this.track).scrollMarginTop) || 0;
    this.line = Math.min(lands + this.first, height * LOWEST);
  }

  private get first() {
    return Math.min(this.papers[0].top, this.papers[1].top);
  }
  private get end() {
    return Math.max(this.papers[0].bottom, this.papers[1].bottom);
  }
  /** The upper edge of the screen with the papers, in the window. */
  private top(s: number) {
    return this.begins - this.skip - s + clamp(s - this.begins, 0, this.stay);
  }
  /** Where the scroll wants the reading to be. Below 0 it has not begun, above 1 it is over. */
  private wanted(s: number) {
    if (this.stay) return (s - this.begins) / this.stay;
    return (this.line - this.top(s) - this.first) / (this.end - this.first);
  }

  /** It has left the big phone. */
  get on() {
    return this.q > 0;
  }
  private get read() {
    return this.follow.value;
  }
  get atLast() {
    return this.last;
  }
  /** On the last screen it is still outside the picture: nothing to draw. */
  get hidden() {
    return this.last && this.detective.waits;
  }
  /** 0 when it faces the reader, 1 when it is taken up with the papers. */
  private get intent() {
    const { read, stay } = this;
    return this.last ? 0 : stay ? smooth(0, READ.offer.from * 2, read) * (1 - smooth(READ.contract.to, 1, read)) : smooth(0, 0.06, read) * (1 - smooth(0.94, 1, read));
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
    return Math.max(this.spots.check.bottom, this.end) + this.top(s) < -this.height * 0.02;
  }
  /** Straight to where it belongs. `floor` is where it stood in front of the big phone, on the page. */
  jump(s: number, up: boolean, floor: number) {
    this.q = up && this.wants(s, floor) ? 1 : 0;
    this.last = this.q === 1 && this.atEnd(s);
    this.goal = this.q ? clamp(this.wanted(s), 0, 1) : 0;
    this.follow.set(this.goal);
    this.side.set(this.turned);
    this.shine(s);
  }

  clock(dt: number, s: number, up: boolean, floor: number) {
    const go = up && this.wants(s, floor);
    this.last = go && this.atEnd(s);
    // Past both: nobody sees how it got there.
    if (this.last) this.q = 1;
    else this.q = clamp(this.q + (go ? dt : -dt) / LEAP, 0, 1);

    const { height } = this, wanted = this.wanted(s), top = this.top(s);
    // Well past them, or nobody can see them: no more following, everything is as it ends.
    const long = this.stay || this.end - this.first, away = height * PAST;
    const hidden = top + this.end < 0 || top + this.first > height, past = this.last || (wanted - 1) * long > away;
    // Not before it has landed.
    this.goal = past ? 1 : this.q < 0.95 ? 0 : clamp(wanted, 0, 1);
    // Where the light stands still there is nothing to race: only the lines move.
    this.follow.most = this.stay ? PACE.most : Infinity;
    if (past || hidden || -wanted * long > away) this.follow.set(this.goal);
    else this.follow.step(this.goal, dt);
    if (hidden) this.side.set(this.turned);
    else this.side.step(this.turned, dt);
    this.shine(s);

    this.search(dt, s);
  }

  /** The last screen: it comes in once per visit, stands still in time while it is out of the window, and starts afresh after that. */
  private search(dt: number, s: number) {
    const { detective, height } = this, { bottom, height: tall } = this.spots.end, top = bottom - tall - s;
    if (!this.last || this.lastTop - s > height) {
      if (!detective.waits) detective.reset();
      this.near = 0;
      return;
    }
    if (bottom - s < 0 || top > height) return;
    const seen = (height - top) / tall;
    if (!detective.waits) detective.clock(dt);
    else if (seen > ARRIVES.most || (this.near = seen > ARRIVES.half ? this.near + dt : 0) > ARRIVES.after) detective.begin();
  }

  /** Which paper it turns to: -1 the offer, 1 the contract. Below it lie both. */
  private get turned() {
    if (!this.stay) return 0;
    const { offer, contract } = READ, { read } = this;
    return -smooth(0, offer.from * 2, read) + 2 * smooth(offer.to, contract.from, read) - smooth(contract.to, 1, read);
  }

  /** The line of light, and every term it has passed. Scrolled back, they go out again. */
  private shine(s: number) {
    const { read, ray, eye, papers, stay } = this, [a, b] = papers, { offer, contract } = READ, top = this.top(s);
    const share = (part: { from: number; to: number }) => clamp((read - part.from) / (part.to - part.from), 0, 1);
    // Down a paper it sets off and stops softly, and runs evenly in between.
    const down = (part: { from: number; to: number }) => turning(0, 0.2, 0.8, 1, share(part));
    // One paper after the other while they stay in place. Otherwise both at once: the light stands still in the window
    // and the lines pass under it, so it cannot fall out of step with a page that the browser scrolls.
    const ya = stay ? mix(a.top, a.bottom, down(offer)) : mix(this.first, this.end, this.goal);
    const yb = stay ? mix(b.top, b.bottom, down(contract)) : ya;
    this.mark(a, ya);
    this.mark(b, yb);
    const told = read >= (stay ? contract.to : 1);
    if (told !== this.told) this.page.toggleAttribute("data-read", (this.told = told));

    // From one paper to the other the light goes out, the head turns, and it comes on again over there.
    const over = share({ from: offer.to, to: contract.from }), there = over > 0.5;
    const lit = stay
      ? smooth(offer.from * 0.25, offer.from, read) * (1 - smooth(contract.to, contract.to + 0.04, read)) * (1 - smooth(0, 0.35, over) + smooth(0.65, 1, over))
      : smooth(0, 0.04, read) * (1 - smooth(0.96, 1, read));
    ray.power = this.last ? 0 : 0.85 * lit * smooth(AIR.to, 0.95, this.q);

    const left = a.x - a.half, right = b.x + b.half;
    ray.x = stay ? (there ? b.x : a.x) : (left + right) / 2;
    ray.y = stay ? (there ? yb : ya) + top : this.line;
    ray.flat.half = stay ? (there ? b.half : a.half) : (right - left) / 2;
    ray.flat.slope = stay ? (there ? b.slope : a.slope) : 0;
    ray.halfHeight = this.height * 0.035;
    // The depth of the page stays the same from one paper to the other.
    ray.centre.x = stay ? a.x : ray.x;
    ray.centre.y = (a.top + a.bottom) / 2 + top;
    // The eyes do not jump across with the light: they sweep.
    const sweep = stay ? smooth(0, 1, over) : 0;
    eye.x = stay ? mix(a.x, b.x, sweep) : ray.x;
    eye.y = stay ? mix(ya, yb, sweep) + top : ray.y;
  }

  private mark({ rows }: Paper, y: number) {
    for (const row of rows) if (row.lit !== row.y <= y) row.el.toggleAttribute("data-lit", (row.lit = !row.lit));
  }

  get light() {
    return this.ray.power > 0 ? this.ray : null;
  }

  get mood(): Mood {
    return this.reads ? "scan" : "calm";
  }
  /** Taken up with something, so none of its own small habits. */
  get busy() {
    return this.q < 1 || this.reads || this.read !== this.goal || this.last;
  }
  /** At the papers: from the first turn to them to the last. */
  get reads() {
    return this.intent > 0;
  }

  /** What it looks at, in window pixels: where it will land, the light, or the reader. */
  look(s: number, box: Box) {
    const { eye, seen, q, last, intent } = this, face = { x: box.left + box.width * 0.6, y: box.bottom - box.height * 0.6 };
    if (last) return Object.assign(seen, face);
    if (q < 0.8) return Object.assign(seen, { x: this.spots.check.left + this.spots.check.width / 2, y: this.height });
    // From the reader to the papers and back, without a jump.
    return intent > 0 ? Object.assign(seen, { x: mix(face.x, eye.x, intent * TURNS), y: mix(face.y, eye.y, intent * TURNS) }) : null;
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
    const own = this.last ? spot.bottom - s : spot.bottom + this.top(s), reach = own - height * 0.985, soft = height * 0.02;
    const floor = this.last ? own : height * 0.985 + (reach > 0 ? 0 : reach) - soft * Math.log1p(Math.exp(-Math.abs(reach) / soft));
    const k = clamp((q - AIR.from) / (AIR.to - AIR.from), 0, 1);
    // Down first and across after: clear of the big phone and what is written on it.
    box.left = mix(box.left, spot.left + (spot.width - wide) / 2, k * k);
    box.width = mix(box.width, wide, k);
    box.height = mix(box.height, tall, k);
    box.bottom = mix(box.bottom, floor, k * k * (1.6 - 0.6 * k)) - 4 * k * (1 - k) * ARC * height;
    if (!this.last) return;
    const { left, right, top, bottom } = this.finds;
    this.detective.place(box, Object.assign(this.findsAt, { left, right, top: top - s, bottom: bottom - s }), height);
  }

  /** What it does with its body, on top of how it stands. `phone` is what it was doing in front of the big one. */
  act(phone: Act): Act {
    const { q, read } = this, out: Act = {};
    const keep = 1 - smooth(0, 0.22, q);
    if (keep > 0) for (const key in phone) out[key as keyof Act] = (phone[key as keyof Act] ?? 0) * keep;
    const add = (more: Act) => {
      for (const key in more) out[key as keyof Act] = (out[key as keyof Act] ?? 0) + (more[key as keyof Act] ?? 0);
    };
    if (q < 1) {
      const crouch = hump(0.02, 0.15, 0.25, q), air = smooth(0.19, 0.3, q) * (1 - smooth(0.66, 0.78, q)), land = hump(0.74, 0.84, 1, q);
      add({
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
      const { contract } = READ, { stay } = this;
      const left = Math.max(0, -this.side.value), right = Math.max(0, this.side.value);
      // Both papers lie below it: it bends over them.
      const over = stay ? 0 : smooth(0, 0.06, read) * (1 - smooth(0.9, 1, read));
      const knows = stay ? smooth(contract.to + 0.02, 1, read) : smooth(0.94, 1, read);
      add({
        yaw: 0.66 * smooth(0.55, 0.95, q) - 0.26 * left + 0.26 * right,
        bend: 0.07 * (left + right) + 0.1 * over,
        push: 0.08 * (left + right),
        sway: 0.3 * right - 0.24 * left,
        fan: 0.3 * knows,
        smile: 0.75 * knows,
        browR: 0.9 * knows,
      });
      return out;
    }
    add(this.detective.act());
    return out;
  }

  dispose() {
    this.page.removeAttribute("data-unread");
    this.page.removeAttribute("data-read");
    this.screen.style.top = "";
    for (const { rows } of this.papers) for (const { el } of rows) el.removeAttribute("data-lit");
  }
}
