import type { PerspectiveCamera } from "three";
import type { Box } from "../stage";
import { clamp } from "../spring";
import type { Detective, Goal } from "./detective";
import type { Act } from "./pose";
import { mix, smooth } from "./ease";
import { BEAT, type Lean } from "./lean";

// After the big phone: the fox leaps down between two papers and leans on the offer (lean.ts), and is there again at the
// end, looking for the last button (detective.ts). Leap, lean and search play by themselves; the scroll only says when.

/** Seconds from the crouch to standing again. */
const LEAP = 1.05;
/** It leaves once the floor it stands on is this far up the window, and goes back when it is this far down again. */
const LEAVE = 0.5, RETURN = 0.55;
/** On an upright screen it leaves when the papers it goes behind are this far up the window, and goes back likewise. */
const SEEN = { leave: 0.84, back: 0.93 };
/** Off the ground between these parts of the leap. This high above the straight line, in window heights. */
const AIR = { from: 0.2, to: 0.76 }, ARC = 0.1;
/** It lets go of the paper this much faster than it leant on it. */
const LETS_GO = 3.4;

/** At the end it sets off once this share of its box is in the window, or half of it for this many seconds. */
const ARRIVES = { most: 0.84, half: 0.5, after: 0.9 } as const;

type Spot = { el: HTMLElement; left: number; width: number; bottom: number; height: number };
/** A paper: its middle, half its size, and how far it is turned, in radians. */
type Paper = { el: HTMLElement; x: number; y: number; half: number; tall: number; turn: number };

/** The fox standing in its box: this tall and wide, in the units the stage fits. */
const STANDS = { height: 5.95, width: 5.1 }, SITS = { height: 4.75, width: 4.75 };
/** Leaning it is a little lower. */
const LEANS = { height: 5.8, width: 4.6 };
/** Behind the papers: this much of it shows above them, and this much is hidden. */
const BUST = { height: 3.6, width: 3.7, hidden: 2.3 };

const hump = (a: number, b: number, c: number, t: number) => smooth(a, b, t) * (1 - smooth(b, c, t));

export class Tour {
  /** 0 with the big phone, 1 between the papers. */
  private q = 0;
  /** At the end of the page instead. It changes over while neither place can be seen. */
  private last = false;
  /** For how long half of the last screen's fox could have been seen. */
  private near = 0;
  /** The last button, by its place on the page and in the window. */
  private button: HTMLElement;
  /** Where the last screen begins on the page. */
  private lastTop = 0;
  private finds: Goal = { left: 0, right: 1, top: 0, bottom: 1 };
  private findsAt: Goal = { left: 0, right: 1, top: 0, bottom: 1 };
  private width = 1;
  private height = 1;
  private screen: HTMLElement;
  /** The upper edge of the screen with the papers, on the page. Everything on it is kept by its place there. */
  private begins = 0;
  private spots: { check: Spot; end: Spot };
  private offer: Paper;
  private contract: Paper;
  private edge = { ax: 0, ay: 0, bx: 0, by: 0, cx: 0, cy: 0 };
  /** How far the paper has given way, as it was last drawn. */
  private given = 0;
  private seen = { x: 0, y: 0 };

  constructor(page: HTMLElement, private lean: Lean, private detective: Detective) {
    const find = (selector: string) => page.querySelector<HTMLElement>(selector)!;
    const spot = (name: string): Spot => ({ el: find(`[data-fox="${name}"]`), left: 0, width: 1, bottom: 0, height: 1 });
    const paper = (name: string): Paper => ({ el: find(`[data-paper="${name}"]`), x: 0, y: 0, half: 1, tall: 1, turn: 0 });
    this.spots = { check: spot("check"), end: spot("end") };
    this.offer = paper("offer");
    this.contract = paper("contract");
    this.screen = find("[data-screen]");
    this.button = find("[data-goal]");
  }

  /** Where everything is on the page. Only here is the page asked. */
  measure(width: number, height: number) {
    this.width = width;
    this.height = height;
    this.bend(0);
    const y = window.scrollY, screen = this.screen.getBoundingClientRect();
    this.begins = screen.top + y;
    for (const spot of Object.values(this.spots)) {
      const box = spot.el.getBoundingClientRect(), from = spot === this.spots.end ? -y : screen.top;
      Object.assign(spot, { left: box.left, width: box.width, bottom: box.bottom - from, height: box.height });
    }
    this.lastTop = this.button.closest("section")!.getBoundingClientRect().top + y;
    const { left, right, top, bottom } = this.button.getBoundingClientRect();
    Object.assign(this.finds, { left, right, top: top + y, bottom: bottom + y });
    for (const paper of [this.offer, this.contract]) {
      const { el } = paper, box = el.getBoundingClientRect(), { a, b } = new DOMMatrix(getComputedStyle(el).transform);
      Object.assign(paper, { x: box.left + box.width / 2, y: box.top + box.height / 2 - screen.top, half: el.offsetWidth / 2, tall: el.offsetHeight / 2, turn: Math.atan2(b, a) });
    }
    // Side by side with the papers, or behind them.
    const { lean, offer, contract } = this;
    lean.ledge = this.spots.check.bottom < offer.y - offer.tall * 0.8;
    lean.cut(lean.ledge ? [
      { ...offer, round: parseFloat(getComputedStyle(offer.el).borderTopRightRadius) || 0, folded: 0 },
      { ...contract, round: 0, folded: parseFloat(getComputedStyle(contract.el, "::before").width) || 0 },
    ] : []);
  }

  /** The paper gives a little under the weight. */
  private bend(give: number) {
    if (Math.abs(give - this.given) < 0.002 && (give || !this.given)) return;
    this.given = give;
    const { style } = this.offer.el, { x, y, turn } = this.gives(give);
    style.translate = give ? `${x.toFixed(2)}px ${y.toFixed(2)}px` : "";
    style.rotate = give ? `${turn.toFixed(5)}rad` : "";
  }
  private gives(give: number) {
    const { half, tall } = this.offer;
    return this.lean.ledge ? { x: 0, y: 2.5 * give, turn: (2.2 / half) * give } : { x: -4 * give, y: 0, turn: (-3.2 / tall) * give };
  }

  /** A point of a paper in the window: `u` and `v` from its middle, 1 being its edge. */
  private point(paper: Paper, u: number, v: number, s: number) {
    const more = paper === this.offer ? this.gives(this.given) : { x: 0, y: 0, turn: 0 };
    const turn = paper.turn + more.turn, x = u * paper.half, y = v * paper.tall, c = Math.cos(turn), d = Math.sin(turn);
    return { x: paper.x + more.x + x * c - y * d, y: paper.y + more.y + x * d + y * c + this.top(s) };
  }

  /** The upper edge of the screen with the papers, in the window. */
  private top(s: number) {
    return this.begins - s;
  }

  /** It has left the big phone. */
  get on() {
    return this.q > 0;
  }
  get atLast() {
    return this.last;
  }
  /** On the last screen it is still outside the picture: nothing to draw. */
  get hidden() {
    return this.last && this.detective.waits;
  }
  /** It stands on the page between the papers, and goes where the page goes. */
  get planted() {
    return this.q === 1 && !this.last && this.lean.on;
  }
  get resting() {
    return !this.last && this.lean.resting;
  }
  /** Behind the papers, where no floor is to be seen. */
  get behind() {
    return this.lean.ledge && !this.last && this.q > AIR.from;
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
    const { q, height } = this;
    if (this.lean.ledge) return this.point(this.offer, 1, -1, s).y < height * (q > 0.5 ? SEEN.back : SEEN.leave);
    return floor - s < height * (q > 0.5 ? RETURN : LEAVE);
  }
  private atEnd(s: number) {
    return this.point(this.contract, 0, 1, s).y < -this.height * 0.02;
  }
  /** Its own floor is in the window, so there is something to lean on. */
  private lands(s: number) {
    return this.lean.ledge || this.spots.check.bottom + this.top(s) < this.height * 0.99;
  }
  /** Straight to where it belongs. `floor` is where it stood in front of the big phone, on the page. */
  jump(s: number, up: boolean, floor: number) {
    this.q = up && this.wants(s, floor) ? 1 : 0;
    this.last = this.q === 1 && this.atEnd(s);
    this.lean.set(0);
  }

  clock(dt: number, s: number, up: boolean, floor: number) {
    const { lean, height } = this, go = up && this.wants(s, floor), before = this.last;
    this.last = go && this.atEnd(s);
    // Past both: nobody sees how it got there.
    if (this.last) {
      this.q = 1;
      if (lean.on) lean.set(0);
    } else if (before) lean.set(go ? BEAT.done : 0);
    // It lets go of the paper before it leaps back.
    else if (!go && lean.on) {
      if (this.top(s) > height) lean.set(0);
      else lean.t = Math.max(0, Math.min(lean.t, BEAT.hip) - dt * LETS_GO);
    }
    else {
      this.q = clamp(this.q + (go ? dt : -dt) / LEAP, 0, 1);
      // It comes out of the landing into the lean.
      if (go && this.q > 0.9 && (lean.on || this.lands(s))) lean.t = Math.min(BEAT.done, lean.t + dt);
    }
    lean.clock(dt);
    const give = lean.give.value;
    this.bend(lean.on || Math.abs(give) > 0.004 ? give : 0);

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

  /** Taken up with something, so none of its own small habits. */
  get busy() {
    return this.q < 1 || !this.resting;
  }

  /** What it looks at, in window pixels: where it will land, or the reader. */
  look(box: Box) {
    const { seen, q, last, lean } = this;
    if (q < 0.8) return Object.assign(seen, { x: this.spots.check.left + this.spots.check.width / 2, y: this.height });
    if (!last && lean.resting) return null;
    return Object.assign(seen, { x: box.left + box.width * 0.6, y: box.bottom - box.height * 0.6 });
  }

  /** Changes the box the fox stands in. `box` comes as it is in front of the big phone. */
  place(box: Box, s: number) {
    if (!this.on) return;
    const { height, width, q, lean, last } = this, spot = last ? this.spots.end : this.spots.check, behind = !last && lean.ledge;
    // The box is for a sitting fox. Standing it is taller, so the picture is drawn smaller until all of it fits.
    const narrow = spot.width < 480 ? 0.25 : 0;
    const fits = (size: { height: number; width: number }) => Math.min(spot.height / size.height, spot.width / (size.width + narrow));
    const less = fits(behind ? BUST : last ? STANDS : LEANS) / fits(SITS), wide = spot.width * less, tall = spot.height * less;
    // Until its own floor arrives, the lower edge of the window is the floor. Once it leans, it goes with the paper.
    const own = last ? spot.bottom - s : spot.bottom + this.top(s) + (behind ? BUST.hidden * fits(BUST) : 0), reach = own - height * 0.985, soft = height * 0.02;
    const waits = height * 0.985 + (reach > 0 ? 0 : reach) - soft * Math.log1p(Math.exp(-Math.abs(reach) / soft));
    const floor = last || behind ? own : mix(waits, own, smooth(0, BEAT.touch, lean.t));
    const k = clamp((q - AIR.from) / (AIR.to - AIR.from), 0, 1);
    const to = { left: spot.left + (spot.width - wide) / 2, width: wide, height: tall, bottom: floor };
    if (!last) {
      const at = behind ? this.point(this.offer, 0.9, -1, s) : this.point(this.offer, 1, 0, s);
      lean.put(to, at.x, at.y, 1, width, height);
    }
    // Down first and across after: clear of the big phone and what is written on it.
    box.left = mix(box.left, to.left, k * k);
    // On an upright screen it goes round the words, which are on the left.
    if (behind) box.left += 9.5 * k * k * k * (1 - k) * 0.23 * width;
    box.width = mix(box.width, to.width, k);
    box.height = mix(box.height, to.height, k);
    box.bottom = mix(box.bottom, to.bottom, k * k * (1.6 - 0.6 * k)) - 4 * k * (1 - k) * ARC * height;
    if (!last) return;
    const { left, right, top, bottom } = this.finds;
    this.detective.place(box, Object.assign(this.findsAt, { left, right, top: top - s, bottom: bottom - s }), height);
  }

  /** Tells the lean where the paper is drawn. Once the camera is where it belongs. */
  touch(camera: PerspectiveCamera, s: number) {
    const { lean, offer, contract, edge, width, height } = this;
    lean.counter.visible = lean.ledge && !this.last && this.q > 0.4;
    if (lean.counter.visible) lean.hide(camera, width, height, [offer, contract].map((paper) => ({ ...this.point(paper, 0, 0, s), turn: paper.turn + (paper === offer ? this.gives(this.given).turn : 0) })));
    if (!lean.on) return;
    const a = this.point(offer, 1, lean.ledge ? -1 : 1, s), b = this.point(offer, lean.ledge ? -1 : 1, -1, s), c = this.point(contract, 0, -1, s);
    lean.touch(camera, width, height, Object.assign(edge, { ax: a.x, ay: a.y, bx: b.x, by: b.y, cx: c.x, cy: c.y }));
  }

  /** What it does with its body, on top of how it stands. `phone` is what it was doing in front of the big one. */
  act(phone: Act): Act {
    const { q } = this, out: Act = {};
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
      add({ yaw: 0.66 * smooth(0.55, 0.95, q) });
      add(this.lean.act());
      return out;
    }
    add(this.detective.act());
    return out;
  }

  dispose() {
    this.bend(0);
  }
}
