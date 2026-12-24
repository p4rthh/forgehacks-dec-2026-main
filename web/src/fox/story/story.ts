import { type DirectionalLight, Group, PerspectiveCamera, Scene, type ShaderMaterial, ShadowMaterial, type Mesh, Vector3 } from "three";
import { clamp } from "../spring";
import { aimAt, type Box, type Light, type Story, type StoryHost } from "../stage";
import { CATCH, CLEAR, COIL, HIT, LIT, ON, RELEASE, SLIDE, THROW } from "./beats";
import { Blade, PURPLE } from "./blade";
import { Detective } from "./detective";
import { mix, smooth, turning } from "./ease";
import { acting, moodAt, sees } from "./acting";
import { Film } from "./film";
import { Flight } from "./flight";
import { Handset } from "./handset";
import { Lean } from "./lean";
import { Stunt } from "./pose";
import { TAKES_OUT } from "./script";
import { inkOf, Title } from "./title";
import { Tour } from "./tour";

/** 1 at a moment, gone a quarter of a second either side of it. */
const bump = (at: number, t: number) => smooth(at - 0.25, at, t) * (1 - smooth(at, at + 0.25, t));

/** The parts of the page the story plays on. */
export type StoryPage = {
  /** Everything below. Cut off after the first screen while the attack plays. */
  within: HTMLElement;
  /** As long as the first screen is held, plus the screen. */
  track: HTMLElement;
  /** The first screen. Stays put while the headline breaks. */
  hero: HTMLElement;
  heroSpot: HTMLElement;
  /** The links at the top, which leave with it. */
  bar: HTMLElement;
  headline: () => HTMLElement | null;
  /** The next section, the part of it that stays in the window, and where the fox lands in that. */
  next: HTMLElement;
  nextScreen: HTMLElement;
  nextSpot: HTMLElement;
  /** What the big phone lies on. */
  stage: HTMLElement;
  /** The sections after it, where the fox goes on. */
  rest: HTMLElement;
};

const FOV = 28;
/** Red, for the eyes, the lines, what falls on the shell, and the rays. */
const RED = { eye: [1, 0.045, 0.025], line: [1, 0.1, 0.06], spill: [1, 0.1, 0.05], beam: "#ff1d12" } as const;
const BLUE = { eye: [0.035, 0.3, 1], line: [0.16, 0.5, 1], spill: [0.1, 0.36, 1] } as const;
/** Part of the way down over which the fox rolls. */
const ROLL = { from: 0.03, to: 0.8 };
/** This many pixels the other way before it believes the reader has turned round. */
const TURN_ROUND = 24;
/** No scrolling for this long: it finishes what it is doing by itself. */
const PAUSE = 0.16;
/** Whatever goes wrong, the page is let go after this many milliseconds. */
const PATIENCE = 4800;
/** Unless the attack is only slow: as long as it moved a moment ago, it is looked at again this often, and this many times. */
const SLOW = { ago: 1000, again: 1200, times: 8 };
/** Between the last piece of the headline and the page setting off by itself, in seconds, and how long it glides. */
const BEAT = 0.14, GLIDE = 2.5;
/** A finger that is still down by then is given this long to lift. After that the page is simply its own again. */
const LIFT = 1.3;
/** After the glide, whatever is left of a push on the wheel is let run out: until it pauses, and never longer than this. */
const RUN_OUT = { pause: 180, most: 1100 };
/** So far into the roll, the big phone arrives. */
const ENTER = 0.62;
/** The fox in its box: sitting it is this tall and wide, standing this. */
const SITS = { height: 4.75, width: 4.75 }, STANDS = { height: 5.95, width: 5.1 };

function findShadow(scene: Scene) {
  let found: ShadowMaterial | null = null;
  scene.traverse((o) => {
    const { material } = o as Mesh;
    if (material instanceof ShadowMaterial) found = material;
  });
  return found as ShadowMaterial | null;
}

/**
 * From the first scroll to the end of "How it works": throw the hat, cut the headline, roll, stand, and play the three
 * steps. Three clocks run it. `t` is the attack, in seconds: once begun it plays through, and the page ends below the
 * first screen until it has; then the page glides down by itself, once, unless the reader takes over. `r` is the roll
 * (0..1): the scroll only says where it should be heading. `film.t` is the steps. Everything drawn follows from them.
 */
export function foxStory(page: StoryPage) {
  return ({ fox, rig, scene, camera, renderer, beam, contact, look }: StoryHost): Story => {
    const flight = new Flight(), stunt = new Stunt(rig, flight), blade = new Blade(rig), title = new Title(), film = new Film(page.stage, page.next), handset = new Handset(rig, rig.chest);
    const leaning = new Lean(rig), detective = new Detective(rig, stunt, camera, scene), tour = new Tour(page.rest, leaning, detective);
    stunt.lean = leaning;
    scene.add(title.shield, blade.loose, leaning.counter);
    leaning.counter.visible = false;

    // One unit is one pixel on the page's own plane.
    const flat = new PerspectiveCamera(FOV, 1, 50, 9000);
    const back = new Scene(), sheet = new Group();
    back.add(sheet);
    sheet.add(title.mesh, title.sparks.mesh, title.sparks.lines);
    /** Stands where the first screen is seen from, wherever the page is. */
    const home = new PerspectiveCamera();
    const lights = scene.getObjectsByProperty("isDirectionalLight", true) as unknown as DirectionalLight[];
    const powers = lights.map((l) => l.intensity);
    /** The shadow it throws on the floor. */
    const cast = findShadow(scene);
    const shade = (contact as Mesh<never, ShaderMaterial>).material.uniforms.uStrength;

    let width = 1, height = 1;
    const at = { track: 0, pin: 0, skip: 0, hero: 0, next: 0, stay: 0, headX: 0, headY: 0 };
    const from: Box = { left: 0, width: 1, bottom: 0, height: 1 }, to: Box = { left: 0, width: 1, bottom: 0, height: 1 };
    const box: Box = { left: 0, width: 1, bottom: 0, height: 1 };
    const target = { x: 0, y: 0 }, point = new Vector3();
    let t = 0, r = 0, scroll = -1, still = 0, down = true, turned = 0, heading = 0, speed = 0, homing = 0;
    /** Follows the scroll like something with weight, for whatever is in the air. */
    let glide = 0, glideSpeed = 0;
    /** Not held this time round: sent past by a link, or let go by the timer. */
    let free = false, leap = false, held = false, patience = 0;
    let looking: { x: number; y: number } | null = null;
    /** How brightly the blade burns. */
    let hot = 0;
    let light: Light | null = null;
    let forward = true, red: boolean | null = null, broken = false;
    /** This run began at the start and has only gone forward. Otherwise the hat stays on. */
    let live = false;
    /** What is left of the moment in which everything stands still, when the blade meets the first letter. */
    let stop = 0, frozen = false;
    /** The one time the page moves by itself. `last` is where it was put. */
    let drift: { from: number; last: number; t: number } | null = null, finger = false;
    const lean = { x: 0, y: 0 };
    let empty = false;
    let builder = 0, over = false, acted = false;
    const flying = { x: 0, y: 0 };

    /** The top of the first screen in the window, for a scroll position. */
    const heroTop = (s: number) => at.track - Math.min(s, at.track + at.skip) - Math.max(0, s - at.track - at.skip - at.pin);

    function measure(w: number, h: number) {
      width = w;
      height = h;
      const y = window.scrollY;
      const track = page.track.getBoundingClientRect();
      at.hero = page.hero.offsetHeight;
      // A first screen taller than the window is read to its end before it is held.
      at.skip = Math.max(0, at.hero - h);
      page.hero.style.top = page.bar.style.top = `${-at.skip}px`;
      at.track = track.top + y;
      at.pin = Math.max(0, track.height - at.hero);
      const hero = page.hero.getBoundingClientRect(), spot = page.heroSpot.getBoundingClientRect();
      Object.assign(from, { left: spot.left, width: spot.width, bottom: spot.bottom - hero.top, height: spot.height });
      const next = page.next.getBoundingClientRect(), nextScreen = page.nextScreen.getBoundingClientRect(), nextSpot = page.nextSpot.getBoundingClientRect();
      at.next = next.top + y;
      at.stay = Math.max(1, next.height - nextScreen.height);
      Object.assign(to, { left: nextSpot.left, width: nextSpot.width, bottom: nextSpot.bottom - nextScreen.top + at.next, height: nextSpot.height });
      film.measure();
      tour.measure(w, h);
      page.within.style.setProperty("--home-cut", `${Math.ceil(at.track + track.height)}px`);
      const headline = page.headline()?.getBoundingClientRect();
      if (headline) {
        at.headX = headline.left;
        at.headY = headline.top - hero.top;
      }
      flat.aspect = w / h;
      flat.position.z = h / 2 / Math.tan((FOV * Math.PI) / 360);
      flat.far = flat.position.z * 2;
      flat.updateProjectionMatrix();
      flat.updateMatrixWorld();
      // Cutting the letters up takes a moment, so not while a window is being dragged.
      window.clearTimeout(builder);
      builder = window.setTimeout(build, 200);
    }

    function build() {
      const headline = page.headline();
      if (!headline) return;
      const hero = page.hero.getBoundingClientRect().top;
      if (!title.build(headline, `${width}|${height}|${JSON.stringify(from)}`, () => plan(headline, hero))) return;
      warm();
    }

    /** Lays the way of the hat through the words, as they are with the page at its top. */
    function plan(headline: HTMLElement, hero: number) {
      const ink = inkOf(headline)!, lift = heroTop(0) - hero;
      const sits = { ...from, bottom: from.bottom + heroTop(0) };
      ink.top += lift;
      ink.bottom += lift;
      aimAt(home, sits, width, height);
      flight.plan(home, width, height, ink, sits.bottom - sits.height > ink.top + (ink.bottom - ink.top) * 0.6);
      return flight.traces.map((trace) => trace.map((p) => ({ ...p, y: p.y - lift }))) as [typeof flight.traces[0], typeof flight.traces[1]];
    }

    /** Sends the new pieces to the graphics card before they are needed: one pixel, which the next frame covers. */
    function warm() {
      const all = [title.mesh, title.sparks.mesh, title.sparks.lines], seen = all.map((m) => m.visible);
      all.forEach((m) => (m.visible = true));
      renderer.setScissor(0, 0, 1, 1);
      renderer.setScissorTest(true);
      renderer.render(back, flat);
      renderer.setScissorTest(false);
      all.forEach((m, i) => (m.visible = seen[i]));
    }

    /** The page simply ends below the first screen for now, so wheel, finger, keys and scrollbar all stop there by themselves. */
    function hold(on: boolean) {
      if (on === held) return;
      held = on;
      page.within.toggleAttribute("data-hold", on);
      window.clearTimeout(patience);
      patience = 0;
    }
    /** Lets the page go at once, whatever the attack is doing. */
    function letGo() {
      free = true;
      hold(false);
    }
    /** When the attack last moved on. */
    let moving = 0;
    function wait(ms: number, times: number) {
      patience = window.setTimeout(() => (times && performance.now() - moving < SLOW.ago ? wait(SLOW.again, times - 1) : letGo()), ms);
    }
    /** The page is the reader's again. */
    function stopDrift() {
      drift = null;
      window.removeEventListener("wheel", steady);
    }
    let ended = 0, wheeled = 0;
    /** During the glide, pushing further down adds nothing; pushing up ends it. */
    function steady(event: WheelEvent) {
      if (event.ctrlKey) return;
      // When the wheel was turned, not when a busy page gets round to it.
      const now = event.timeStamp;
      if (event.deltaY < 0) return stopDrift();
      if (!drift && (now - ended > RUN_OUT.most || now - Math.max(wheeled, ended) > RUN_OUT.pause)) return stopDrift();
      wheeled = now;
      event.preventDefault();
    }
    function glideDown(from: number) {
      drift = { from, last: from, t: 0 };
      window.addEventListener("wheel", steady, { passive: false });
    }
    /** One slow start, one slow stop. Returns where the page is now. */
    function drifting(s: number, dt: number) {
      if (!drift) return s;
      // The scrollbar, or something else, has moved it.
      if (Math.abs(s - drift.last) > 3) return stopDrift(), s;
      drift.t = Math.min(GLIDE, drift.t + dt);
      const k = drift.t / GLIDE;
      window.scrollTo({ top: mix(drift.from, at.next, k * k * k * (k * (6 * k - 15) + 10)), behavior: "instant" });
      drift.last = window.scrollY;
      if (k === 1) (drift = null), (ended = performance.now());
      return window.scrollY;
    }
    const listen = new AbortController(), quietly = { passive: true, signal: listen.signal };
    window.addEventListener("scroll", () => {
      if (held && !patience && window.scrollY > at.track + 2) wait(PATIENCE, SLOW.times);
    }, quietly);
    window.addEventListener("touchstart", () => ((finger = true), stopDrift()), quietly);
    for (const lift of ["touchend", "touchcancel"] as const) window.addEventListener(lift, (event) => (finger = event.touches.length > 0), quietly);
    for (const take of ["keydown", "pointerdown"] as const) window.addEventListener(take, stopDrift, quietly);
    window.addEventListener("pointermove", (event) => {
      if (event.pointerType === "mouse") Object.assign(lean, { x: (event.clientX / width) * 2 - 1, y: (event.clientY / height) * 2 - 1 });
    }, quietly);
    // A link to something further down goes straight there, and what is there is ready.
    document.addEventListener("click", (event) => {
      const link = event.target instanceof Element ? event.target.closest<HTMLAnchorElement>("a[href^='#']") : null;
      const goal = link && link.hash.length > 1 ? document.getElementById(link.hash.slice(1)) : null;
      // Opened in another tab, this page stays where it is.
      if (!goal || page.hero.contains(goal) || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      leap = true;
      letGo();
    }, { capture: true, signal: listen.signal });
    for (const below of [page.next, page.rest]) below.addEventListener("focusin", letGo, quietly);

    const lane = () => at.track + at.skip + at.pin;
    const rolled = (s: number) => clamp(((s - lane()) / Math.max(1, at.next - lane()) - ROLL.from) / (ROLL.to - ROLL.from), 0, 1);

    /** The step that belongs to a place on the page. */
    const stepAt = (s: number) => clamp(Math.floor(((s - at.next + height * 0.02) / at.stay) * 3), 0, 2);
    /** The top of the next screen in the window. It stays there while the steps go by. */
    const screenTop = (s: number) => at.next - Math.min(s, at.next) - Math.max(0, s - at.next - at.stay);

    /** What the scene it is in adds to how it stands. */
    const posture = () => (tour.on ? tour.act(acting(film.t)) : film.t > 0 ? acting(film.t) : null);

    /** Loaded part-way down, or sent there by a link: be there already. */
    function jump(s: number) {
      r = rolled(s) >= 0.5 ? 1 : 0;
      t = r || (s > lane() * 0.5 && s > 4) ? CLEAR : 0;
      stopDrift();
      if (r) film.begin(stepAt(s));
      else film.t = 0;
      tour.jump(s, r >= 1, to.bottom + at.stay);
      stunt.snap(t, r, posture());
      down = true;
      turned = 0;
      speed = glideSpeed = stop = 0;
      frozen = false;
      glide = s;
      leap = false;
    }

    function clocks(dt: number) {
      const s = drifting(window.scrollY, dt), moved = scroll < 0 ? 0 : s - scroll;
      if (scroll < 0 || (leap && moved) || moved < -height * 0.55) {
        scroll = s;
        forward = true;
        if (s > at.track + 2) free = true;
        return jump(s);
      }
      scroll = s;
      still = moved ? 0 : still + dt;
      // Which way the reader is going, ignoring a wobble.
      if (moved && moved > 0 !== down) {
        turned += Math.abs(moved);
        if (turned > TURN_ROUND) (down = !down), (turned = 0);
      } else if (moved) turned = 0;
      if (s <= at.track + 2) down = false;
      else if (!t && moved > 0) down = true;

      const way = rolled(s);
      const before = t;
      frozen = stop > 0;
      const playing = t > 0 && t < RELEASE && forward;
      if (down || playing) {
        t = Math.min(CLEAR, t + (frozen ? 0 : dt));
        stop = Math.max(0, stop - dt);
        if (live && before < flight.hit && t >= flight.hit) (t = flight.hit), (stop = HIT);
      }
      // Back on the first screen: everything runs home. The letters set off while the fox still rolls, and hurry once it sits.
      else if (r < 0.35 && s <= lane() + 1) {
        homing += ((r ? 0.72 : 2.4) - homing) * (1 - Math.exp(-dt * 6));
        t = Math.max(r ? RELEASE : 0, t - dt * homing);
      }
      if (t > before) moving = performance.now();
      if (t >= before) homing = 0;
      forward = t > before || (t === before && forward && t > 0);
      if (!forward) live = false;
      else if (!before) live = flight.ready;
      // Whole again: nothing left to run home but the fox.
      if (!forward && !r && t < SLIDE - 0.25) t = 0;
      if (t <= 0 && s <= at.track + 2) {
        free = false;
        // Back at the start before the time was up: the next run gets all of it.
        window.clearTimeout(patience);
        patience = 0;
      }
      const waits = finger && t < RELEASE + LIFT;
      const holds = !free && !r && s <= lane() + 1 && (t < RELEASE + BEAT || (held && waits));
      const over = held && !holds && !free && down && t >= RELEASE && !finger;
      hold(holds);
      // The headline is gone: the page sets off after the fox.
      if (over) glideDown(s);

      heading = down ? Math.max(r, way) : Math.min(r, way);
      if (still > PAUSE && heading > 0.02 && heading < 1) heading = down ? 1 : 0;
      // First the attack, all of it.
      if (down && t < RELEASE) heading = Math.min(heading, r);
      // It gathers speed and loses it again; it never changes from one frame to the next.
      speed += (clamp((heading - r) * 4.5, -0.85, 0.6) - speed) * (1 - Math.exp(-dt * 16));
      if (Math.abs(heading - r) < 0.001 && Math.abs(speed) < 0.02) (r = heading), (speed = 0);
      else {
        const next = clamp(r + speed * dt, 0, 1);
        r = speed > 0 ? Math.min(next, Math.max(heading, r)) : Math.max(next, Math.min(heading, r));
      }
      const pull = 13;
      glideSpeed += (pull * pull * (s - glide) - 2 * pull * glideSpeed) * dt;
      glide += glideSpeed * dt;
      if (live) for (const [moment, at] of [["throw", THROW], ["catch", CATCH], ["on", ON]] as const) if (before < at && t >= at) stunt.feel(moment);
      film.clock(dt, r > ENTER, stepAt(s));
      tour.clock(dt, s, r >= 1, to.bottom + at.stay);
    }


    function place() {
      // In the air it does not follow the page's every jolt. On the ground it does.
      const air = smooth(0.02, 0.2, r) * (1 - smooth(0.78, 0.95, r)), s = mix(scroll, glide, air);
      const top = heroTop(s), k = turning(0, 0.24, 0.4, 0.72, r);
      // A quick flick must not carry it off the top before it has jumped: it slides to a stop there instead.
      const least = height * 0.76, ease = height * 0.05;
      const start = least + ease * Math.log1p(Math.exp((top + from.bottom - least) / ease));
      // Until its own floor arrives, the lower edge of the window is the floor.
      const reach = to.bottom - at.next + screenTop(s) - height * 0.985, soft = height * 0.02;
      const floor = height * 0.985 + (reach > 0 ? 0 : reach) - soft * Math.log1p(Math.exp(-Math.abs(reach) / soft));
      // Standing it is taller, so the picture draws back during the roll until all of it fits.
      const fits = (size: typeof SITS) => Math.min(to.height / size.height, to.width / (to.width < 480 ? size.width + 0.25 : size.width));
      // On a phone the words are right above it: room for the ears to move.
      const less = (fits(STANDS) / fits(SITS)) * (to.width < 480 ? 0.93 : 1), wide = to.width * less, tall = to.height * less;
      box.left = mix(from.left, to.left + (to.width - wide) / 2, k);
      box.width = mix(from.width, wide, k);
      box.height = mix(from.height, tall, k);
      box.bottom = mix(start, r > 0 ? floor : start, k);
      tour.place(box, mix(scroll, glide, tour.air));
    }

    function paint() {
      const night = r > 0.3 && tour.day < 0.5;
      if (night !== red) {
        red = night;
        const c = night ? RED : BLUE;
        rig.face.uScanEye.value.set(...(c.eye as [number, number, number]));
        rig.face.uScanLine.value.set(...(c.line as [number, number, number]));
        beam.paint(night ? RED.beam : look.beam, night ? 1 : 0);
      }
      const dark = smooth(0.15, 0.85, r) * (1 - tour.day);
      scene.environmentIntensity = look.ambient * mix(1, 0.74, dark);
      lights.forEach((l, i) => (l.intensity = powers[i] * (i ? mix(1, 2.5, dark) : mix(1, 0.78, dark))));
    }

    /**
     * While the fox leans on a paper, the canvas lies on the page like the paper does, instead of on the window. The
     * browser scrolls the page without asking us, and only so elbow and paper never part by a frame.
     */
    let pinned = false;
    function pin(on: boolean) {
      const { style } = renderer.domElement;
      if (on) style.transform = `translateY(${scroll}px)`;
      if (on === pinned) return;
      pinned = on;
      Object.assign(style, on ? { position: "absolute", bottom: "auto", height: "100dvh" } : { position: "", bottom: "", height: "", transform: "" });
    }

    // Everything the stunt adds is written last, on top of the fox's own life.
    fox.after = (dt) => {
      detective.show(tour.atLast);
      if (t <= 0 && r <= 0 && !stunt.busy) return;
      if (tour.on) tour.touch(camera, scroll);
      else leaning.counter.visible = false;
      stunt.apply(frozen ? 0 : dt, live || t <= 0 ? t : CLEAR, r, posture(), fox.tail);
      handset.group.visible = film.t > TAKES_OUT.from + 0.2 && tour.holds > 0.02;
      if (handset.group.visible) {
        handset.glow(film.t);
        handset.group.scale.setScalar(0.4 + 0.6 * smooth(TAKES_OUT.from + 0.2, TAKES_OUT.to - 0.1, film.t) * tour.holds);
      }
      const burns = live && r <= 0 ? smooth(LIT.from, LIT.from + 0.06, t) * (1 - smooth(ON - 0.03, ON + 0.12, t)) : 0;
      const caught = smooth(LIT.from, LIT.to, t), flies = smooth(COIL + 0.08, THROW, t) * (1 - smooth(CATCH - 0.16, CATCH - 0.06, t));
      blade.set(burns && caught, burns, t, flight, flight.grips[1], flies);
      hot = burns * caught;
      const near = 1 - smooth(0.12, 0.2, r) * (1 - smooth(0.8, 0.94, r));
      const down = tour.behind ? 0 : near * (1 - tour.air);
      contact.visible = down > 0.01;
      shade.value = look.shadow.contact * down;
      if (cast) cast.opacity = look.shadow.cast * down;
    };

    const story: Story = {
      get idle() {
        return t <= 0 && r <= 0 && !stunt.busy;
      },
      get resting() {
        return r >= 1 && (tour.on ? tour.resting : film.resting);
      },
      measure,
      box,
      get look() {
        return looking;
      },
      get light() {
        return light;
      },
      update(dt) {
        clocks(dt);
        place();
        paint();
        const idle = story.idle;
        if (t > 0 !== broken && title.pieces) {
          broken = t > 0;
          page.hero.toggleAttribute("data-broken", broken);
        }
        film.draw(dt, screenTop(scroll), height, lean);
        light = !tour.on && film.light.power > 0 ? film.light : null;
        looking = null;
        fox.only = r > 0.9 ? ["dish", "fan", "curl"] : null;
        if (idle) {
          pin(false);
          // Its own small habits come back.
          if (acted) acted = fox.busy = false;
          return;
        }
        acted = true;
        // Between the steps it waits with its phone in its paws, and only small things move.
        const busy = r < 0.97 || (tour.on ? tour.busy : !film.resting);
        if (busy || !fox.busy) fox.stopAct();
        fox.busy = busy;
        fox.mood = film.t > 0 ? moodAt(film.t) : "calm";
        if (tour.on) {
          fox.mood = "calm";
          looking = tour.look(box);
        } else if (r > 0.1) {
          // The big phone, or its own. Never the pointer.
          const row = sees(film.t);
          if (row) {
            looking = film.point(18, row.y, screenTop(scroll), target);
            const x = target.x - (box.left + box.width / 2), y = box.bottom - box.height * 0.68 - target.y, far = Math.hypot(x, y) || 1;
            stunt.across.set((0.2 * x) / far, -0.03 + 0.11 * Math.max(0, y / far));
          } else {
            handset.group.getWorldPosition(point).project(camera);
            looking = Object.assign(target, { x: ((point.x + 1) / 2) * width, y: ((1 - point.y) / 2) * height });
          }
        } else if (live && t < CATCH) {
          // The headline while it has something in mind, then the hat, all the way round.
          const { room, em } = title, k = smooth(COIL, THROW + 0.05, t);
          looking = Object.assign(target, { x: mix(at.headX - room.x + em * 2, flying.x, k), y: mix(heroTop(scroll) + at.headY - room.y + em * 1.6, flying.y, k) });
        } else {
          const { em } = title;
          looking = Object.assign(target, { x: at.headX + em * 2, y: heroTop(scroll) + at.headY + em * 1.5 });
        }
      },
      settle() {
        // Loose pieces have weight too: they lag behind the page instead of being carried along by it.
        const loose = smooth(SLIDE, SLIDE + 0.25, t);
        const top = heroTop(mix(scroll, glide, loose)) + at.headY - title.room.y, left = at.headX - title.room.x;
        const fall = height * 3.6, x = left - width / 2, y = height / 2 - top;
        sheet.position.set(x, y, 0);
        title.set(t, fall, live ? 1 : 0, live ? 1 : smooth(SLIDE - 0.25, SLIDE, t));
        title.mesh.visible = broken && t < CLEAR;
        if (!title.mesh.visible) title.sparks.mesh.visible = title.sparks.lines.visible = false;
        // The hat goes between the letters, so it has to know how far away they are.
        title.shield.visible = live && title.mesh.visible && t > COIL && t < CATCH;
        if (title.shield.visible) title.guard(camera, x, y, width, height);
        point.copy(stunt.hat).project(camera);
        flying.x = ((point.x + 1) / 2) * width;
        flying.y = ((1 - point.y) / 2) * height;
        // Red on white goes pink quickly.
        if (red) rig.face.uSpill.value *= 0.55;
        const spill = rig.face.uScanSpill.value;
        if (hot > 0) {
          // The blade lights the fox, from a little in front of the hat while it is worn.
          spill.set(...PURPLE);
          const worn = 1 - Flight.away(t);
          point.copy(stunt.hat).setY(stunt.hat.y - 0.5 * worn).applyMatrix4(camera.matrixWorldInverse);
          rig.face.uSpillAt.value.copy(point).setZ(point.z + 1.9 * worn + 0.3);
          rig.face.uSpill.value = (1.7 + 0.9 * Math.max(bump(THROW, t), bump(CATCH, t))) * hot;
        } else if (handset.group.visible && !light) {
          // Its own screen lights its face and chest.
          spill.set(...handset.color);
          rig.face.uSpillAt.value.set(0, 0.35, -0.5).applyMatrix4(handset.group.matrixWorld).applyMatrix4(camera.matrixWorldInverse);
          rig.face.uSpill.value = 1.7 * smooth(TAKES_OUT.from + 0.3, TAKES_OUT.to, film.t);
        } else spill.set(...((red ? RED : BLUE).spill as [number, number, number]));
      },
      draw(foxes) {
        pin(tour.on && tour.planted);
        // Nothing of it is in the window: one empty picture, and no more work.
        if (tour.on && (tour.hidden || box.bottom < -height * 0.1 || box.bottom - box.height * 1.25 > height)) {
          if (!empty) renderer.clear();
          empty = true;
          return;
        }
        empty = false;
        detective.draw(renderer, width, height);
        if (title.mesh.visible) {
          renderer.render(back, flat);
          renderer.autoClear = false;
          renderer.clearDepth();
        }
        foxes();
        renderer.autoClear = true;
      },
      async prepare() {
        await document.fonts.ready;
        if (over) return;
        window.clearTimeout(builder);
        build();
        await renderer.compileAsync(back, flat);
        if (over) return;
        // Once with everything on it, so nothing has to be fetched in the middle of the show.
        handset.group.visible = title.shield.visible = true;
        detective.show(true);
        blade.set(1, 1, THROW, flight, 0, 1);
        leaning.shades.group.visible = true;
        rig.tuft(1);
        rig.stand(true);
        renderer.render(scene, camera);
        handset.group.visible = title.shield.visible = false;
        detective.show(false);
        blade.set(0, 0, 0, null);
        leaning.shades.group.visible = false;
        rig.tuft(0);
        rig.stand(false);
        warm();
      },
      dispose() {
        over = true;
        window.clearTimeout(builder);
        listen.abort();
        hold(false);
        page.within.style.removeProperty("--home-cut");
        fox.after = null;
        pin(false);
        page.hero.removeAttribute("data-broken");
        page.hero.style.top = page.bar.style.top = "";
        stopDrift();
        film.dispose();
        tour.dispose();
        leaning.dispose();
        handset.dispose();
        detective.dispose();
        title.dispose();
        blade.dispose();
      },
    };
    return story;
  };
}
