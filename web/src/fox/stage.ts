import { NeutralToneMapping, type Object3D, PerspectiveCamera, Scene, SRGBColorSpace, Vector3, WebGLRenderer } from "three";
import { Beam } from "./beam";
import { Fox, type Act } from "./fox";
import type { FoxLook } from "./look";
import { buildRig, type Rig } from "./rig";
import { Scan } from "./scan";
import { smoothstep } from "./sdf";
import { clamp, random } from "./spring";
import { studioEnvironment, studioFloor } from "./studio";

/** How big the fox is in world units, with room for its ears, tail and movement. */
const FOX = { height: 4.75, width: 4.75, centre: 0.22 };
const FOV = 28;
/** Pointer still for this long: the fox goes back to its own life. */
const REST_AFTER = 2.6;
/** Its ears stay this many pixels below the links' lower edge, with a soft stop of `give` pixels. */
const DUCK = { clear: -4, give: 9 };

/** Where the fox sits, in window pixels. */
export type Box = { left: number; width: number; bottom: number; height: number };

/** A light that travels over the page. The stage draws the rays from the eyes to it. */
export type Light = {
  x: number;
  y: number;
  halfHeight: number;
  power: number;
  centre: { x: number; y: number };
  /** Set, the line of light lies flat and reads downward: half its width, and how much lower its right end is. */
  flat?: { half: number; slope: number };
};

const foot = new Vector3();
/** Points a camera so that the fox stands in this box. */
export function aimAt(camera: PerspectiveCamera, box: Box, width: number, height: number) {
  // Narrow screens cut nothing but the edge of the tail.
  const scale = Math.min(box.height / FOX.height, box.width / (box.width < 480 ? FOX.width + 0.25 : FOX.width));
  camera.fov = FOV;
  camera.aspect = width / height;
  camera.position.set(0, 2.75, height / scale / (2 * Math.tan((FOV * Math.PI) / 360)));
  camera.lookAt(0, 1.95, 0);
  camera.clearViewOffset();
  camera.updateMatrixWorld();
  // Slide the picture, not the fox, so perspective is the same wherever it sits on the page.
  foot.set(FOX.centre, 0, 1.62).project(camera);
  const dx = box.left + box.width / 2 - ((foot.x + 1) / 2) * width;
  const dy = box.bottom - ((1 - foot.y) / 2) * height;
  camera.setViewOffset(width, height, -dx, -dy, width, height);
}

/** What the page's scroll makes the fox do. While it is not `idle` it has the fox to itself. */
export interface Story {
  readonly idle: boolean;
  /** Nothing but small movements from here on: time to look its best. */
  readonly resting: boolean;
  /** Read the page's layout here, and nowhere else. */
  measure(width: number, height: number): void;
  /** Before the fox moves. */
  update(dt: number): void;
  readonly box: Box | null;
  /** What the fox looks at, in window pixels. */
  readonly look: { x: number; y: number } | null;
  readonly light: Light | null;
  /** Once every part is where it belongs. */
  settle(): void;
  /** Draws around the fox. `fox` draws the fox itself. */
  draw(fox: () => void): void;
  /** Everything it will ever need is on the graphics card after this. */
  prepare(): Promise<unknown>;
  dispose(): void;
}

export type StoryHost = { fox: Fox; rig: Rig; scene: Scene; camera: PerspectiveCamera; renderer: WebGLRenderer; beam: Beam; contact: Object3D; look: FoxLook };

/** The fox, as the rest of the page sees it. All points are window pixels. */
export type FoxController = {
  /** Look at a point. `null` lets it look around by itself. */
  lookAt(point: { x: number; y: number } | null): void;
  /** Read an element line by line. Its words must be marked with `data-word`. */
  scan(target: HTMLElement): void;
  play(act: Act): void;
  /** Sit inside this element's box and follow it. */
  moveTo(spot: HTMLElement): void;
  dispose(): void;
};

export type StageOptions = {
  look: FoxLook;
  spot: HTMLElement;
  /** Read this now and then without being asked. */
  autoScan?: () => HTMLElement | null;
  /** The lower edge of what is above it, in window pixels: it ducks rather than put an ear over that. */
  ceiling?: () => number;
  /** Calm, still fox: one frame, no scan. */
  still: boolean;
  /** What happens as the page scrolls, and the part of the page it covers. Not used while `still`. */
  story?: { within: HTMLElement; begin(host: StoryHost): Story };
  onReady(): void;
  /** It could not be drawn after all, and is gone. */
  onFail(): void;
};

/** One canvas over the whole window with the fox in it. Throws if WebGL is not available. */
export function createStage(canvas: HTMLCanvasElement, options: StageOptions): FoxController {
  const small = Math.min(window.innerWidth, window.innerHeight) < 600;
  const renderer = new WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: "high-performance" });
  renderer.outputColorSpace = SRGBColorSpace;
  renderer.toneMapping = NeutralToneMapping;
  renderer.toneMappingExposure = 1;
  renderer.setClearAlpha(0);
  /** Screen pixels, one for one. It may go lower while a lot is moving, never while the fox is at rest. */
  const sharp = () => Math.min(window.devicePixelRatio || 1, 2);
  /** At rest, coarse screens get more than that: a white fox on a dark ground shows every step of its edges. */
  let extra = true;
  const sharpest = () => (extra && sharp() < 1.5 ? sharp() * 1.5 : sharp());
  let ratio = sharp();
  /** What this machine can pay for while a lot is moving. Found out once, not again after every rest. */
  let paid = Infinity;
  const moving = () => Math.min(sharp(), paid);

  const scene = new Scene();
  const studio = studioFloor(renderer, small ? 1024 : 1536);
  const { group: floor, contact } = studio;
  const beam = new Beam();
  const { look } = options;
  const environment = studioEnvironment(renderer, look);
  scene.environment = environment.texture;
  scene.environmentIntensity = look.ambient;
  studio.paint(look);
  beam.paint(look.beam);
  scene.add(floor, beam.group);

  const camera = new PerspectiveCamera(FOV, 1, 0.5, 80);
  let spot = options.spot;
  let rig: Rig | null = null;
  let fox: Fox | null = null;
  let scan: Scan | null = null;
  let story: Story | null = null;
  let disposed = false;

  let width = 0, height = 0;
  let layoutDirty = true;
  let ceiling = 0;
  const point = new Vector3();

  function layout() {
    const box = spot.getBoundingClientRect();
    // Nothing to fit to: keep the last picture and try again. `width` is 0 until the first fit.
    if (!canvas.clientWidth || !canvas.clientHeight || !box.width || !box.height) return;
    layoutDirty = false;
    fit();
    story?.measure(width, height);
    ceiling = options.ceiling?.() ?? 0;
    place(box);
  }

  let screen = window.devicePixelRatio;
  function fit() {
    // Another screen, or the page was zoomed.
    if (screen !== window.devicePixelRatio) {
      screen = window.devicePixelRatio;
      paid = Infinity;
      ratio = sharp();
      width = 0;
    }
    if (width !== canvas.clientWidth || height !== canvas.clientHeight) {
      width = canvas.clientWidth;
      height = canvas.clientHeight;
      renderer.setPixelRatio(ratio);
      renderer.setSize(width, height, false);
    }
  }

  const place = (box: Box) => aimAt(camera, box, width, height);

  /** The world point that is drawn at this window pixel, on the plane `z`. */
  function toWorld(x: number, y: number, z: number, out: Vector3) {
    out.set((x / width) * 2 - 1, 1 - (y / height) * 2, 0.5).unproject(camera).sub(camera.position);
    return out.multiplyScalar((z - camera.position.z) / out.z).add(camera.position);
  }

  /** Lowers the head by as much as an ear would otherwise go over the ceiling. */
  function duck({ neck, earTip }: Rig) {
    let drop = 0;
    for (const side of [-1, 1] as const) {
      const y = ((1 - earTip(side, point).project(camera).y) / 2) * height;
      const room = y - ceiling - DUCK.clear;
      if (room >= DUCK.give) continue;
      const pixels = room <= -DUCK.give ? -room : (DUCK.give - room) ** 2 / (4 * DUCK.give);
      earTip(side, point).y -= 1;
      const below = ((1 - point.project(camera).y) / 2) * height;
      drop = Math.max(drop, pixels / (below - y));
    }
    if (!drop) return;
    neck.position.y -= drop;
    neck.updateMatrixWorld();
  }

  // Looking
  let pointer: { x: number; y: number } | null = null;
  let pointerAge = Infinity;
  const lookPoint = new Vector3();
  const centre = new Vector3();
  const landing = new Vector3(), landA = new Vector3(), landB = new Vector3();
  const barA = new Vector3(), barB = new Vector3();
  const eyes = [new Vector3(), new Vector3()] as const;
  let elapsed = 0;
  let nextScan = 2.1;

  /** How far in front of the fox the page's text floats: further when it is further away, for gentle angles. */
  function pageDepth(x: number, y: number) {
    toWorld(x, y, 0, point);
    const away = Math.hypot(point.x, point.y - 2.6);
    return clamp(away * 0.85, 2.2, camera.position.z * 0.45);
  }

  function beginScan(target: HTMLElement) {
    scan?.dispose();
    scan = new Scan(target);
    // Nothing in it to read.
    if (!scan.lines.length) return endScan();
    if (fox) {
      fox.stopAct();
      fox.busy = true;
    }
  }

  function endScan() {
    scan?.dispose();
    scan = null;
    beam.group.visible = false;
    nextScan = elapsed + random(9, 14);
    if (fox && (!story || story.idle)) {
      fox.busy = false;
      if (fox.mood !== "asleep") fox.mood = "calm";
    }
  }

  let petted = 0;
  function update(dt: number) {
    if (!fox || !rig) return;
    elapsed += dt;
    pointerAge += dt;
    if (fox.mood === "asleep" && elapsed > 0.45) {
      fox.mood = "calm";
      fox.pet();
    }

    // The words can be replaced mid-scan, for example by switching language.
    if (scan && !scan.target.isConnected) endScan();
    story?.update(dt);
    const free = !story || story.idle;

    if (story?.box) place(story.box);
    // The page has moved on: whatever it was reading, it stops.
    if (scan && !free && scan.phase !== "solved") scan.finish();
    if (scan) {
      const before = scan.phase;
      scan.update(dt);
      if (scan.phase !== before && scan.phase === "solved") {
        fox.nod();
      }
      // The lens finds its focus just before the light comes on.
      if (scan.phase !== before && scan.phase === "charge") fox.wind(1.6);
      if (free) fox.mood = scan.phase === "notice" ? "notice" : scan.phase === "charge" || scan.phase === "read" ? "scan" : "solved";
      if (scan.phase === "done") endScan();
    } else if (free && options.autoScan && elapsed > nextScan && !fox.acting && (pointerAge > 0.7 || elapsed > nextScan + 3)) {
      const target = options.autoScan();
      if (target) beginScan(target);
    }
    if (!scan && free) {
      petted = Math.max(0, petted - dt);
      if (fox.mood !== "asleep") fox.mood = petted > 0 ? "petted" : "calm";
    }

    const light: Light | null = free ? scan : story!.light;
    if (!free && story!.look) {
      const { x, y } = story!.look;
      fox.lookAt(toWorld(x, y, pageDepth(x, y), lookPoint));
    } else if (free && scan && scan.phase !== "solved") {
      const z = pageDepth(scan.centre.x, scan.centre.y);
      fox.lookAt(toWorld(scan.x, scan.y, z, lookPoint));
    } else if (pointer && pointerAge < REST_AFTER) {
      fox.lookAt(toWorld(pointer.x, pointer.y, 3, lookPoint));
    } else fox.lookAt(null);

    fox.update(dt);
    contact.position.x = rig.root.position.x;
    contact.rotation.z = rig.root.rotation.y;
    scene.updateMatrixWorld();
    if (free) duck(rig);
    fox.settle();

    if (light && light.power > 0) {
      const z = pageDepth(light.centre.x, light.centre.y);
      rig.eyePosition(-1, eyes[0]);
      rig.eyePosition(1, eyes[1]);
      // From the side the fan lands along the upright line. From below it opens across its own direction
      // instead, so it always has width.
      centre.copy(eyes[0]).add(eyes[1]).multiplyScalar(0.5);
      point.copy(centre).project(camera);
      const ex = ((point.x + 1) / 2) * width, ey = ((1 - point.y) / 2) * height;
      const away = Math.hypot(light.x - ex, light.y - ey) || 1;
      const steep = Math.abs(light.y - ey) / away;
      const cross = smoothstep(0.35, 0.8, steep);
      let px = (-(light.y - ey) / away) * cross, py = ((light.x - ex) / away) * cross + Math.sign(light.x - ex || 1) * (1 - cross);
      const unit = Math.hypot(px, py) || 1;
      px /= unit;
      py /= unit;
      const { flat } = light;
      const reach = (Math.abs(py) * 1.0 + Math.abs(px) * 0.4) * light.halfHeight;
      const flip = py < 0 ? -1 : 1;
      toWorld(light.x - px * reach * flip, light.y - py * reach * flip, z, landA);
      toWorld(light.x + px * reach * flip, light.y + py * reach * flip, z, landB);
      const bar = light.halfHeight * 1.08;
      if (flat) {
        // The rays open over the whole line and end on it.
        const near = light.x > ex ? -1 : 1;
        toWorld(light.x + near * flat.half, light.y + near * flat.slope - light.halfHeight, z, landA);
        toWorld(light.x - near * flat.half * 0.9, light.y - near * flat.slope * 0.9, z, landB);
        toWorld(light.x - flat.half, light.y - flat.slope, z, barA);
        toWorld(light.x + flat.half, light.y + flat.slope, z, barB);
      } else {
        toWorld(light.x, light.y - bar, z, barA);
        toWorld(light.x, light.y + bar, z, barB);
      }
      beam.set({ eyes, a: landA, b: landB, barA, barB, power: light.power, clear: flat ? 1 : cross, time: elapsed, flat: !!flat });
      toWorld(light.x, light.y, z, landing);
      rig.face.uSpillAt.value.copy(centre).lerp(landing, 0.3).applyMatrix4(camera.matrixWorldInverse);
      rig.face.uSpill.value = 1.3 * light.power;
    } else {
      beam.group.visible = false;
      rig.face.uSpill.value = 0;
    }
    story?.settle();
  }

  // The loop: only while the tab and the fox can be seen, and never at a cost the machine cannot pay.
  let frame = 0;
  let last = 0;
  let onScreen = true;
  let slow = 0, counted = 0;
  /** How long it has been at rest; and whether this machine then only draws every other frame. */
  let calm = 0, spare = false, skipped = 0;
  function tick(now: number) {
    frame = requestAnimationFrame(tick);
    const gap = (now - last) / 1000;
    last = now;
    if (layoutDirty) layout();
    if (!width) return;
    const rests = !!story?.resting;
    // Frames at rest say nothing about what it can pay for in motion, and the other way round.
    if (rests !== calm > 0) slow = counted = 0;
    calm = rests ? calm + gap : 0;
    if (calm ? calm > 0.3 && ratio < sharpest() : ratio > moving()) {
      // The new size and the new picture arrive in the same frame, so nothing is seen to change but the edges.
      ratio = calm ? sharpest() : moving();
      renderer.setPixelRatio(ratio);
      slow = counted = 0;
    }
    if (!calm) spare = false;
    else if (spare && (skipped = skipped ? 0 : gap)) return;
    update(clamp(gap + (spare ? gap : 0), 0.001, 0.05));
    if (story && !story.idle) story.draw(drawFox);
    else drawFox();
    if (gap < 0.25) {
      counted++;
      if (gap > 0.021) slow++;
      if (counted === 60) {
        if (slow > 24 && calm && ratio > sharp()) {
          extra = false;
          ratio = sharp();
          renderer.setPixelRatio(ratio);
        } else if (slow > 24 && calm) spare = true;
        else if (slow > 24 && ratio > 1) {
          ratio = paid = Math.max(1, ratio - 0.25);
          renderer.setPixelRatio(ratio);
        }
        slow = counted = 0;
      }
    }
  }
  const drawFox = () => renderer.render(scene, camera);
  function play() {
    const run = !disposed && !!fox && !options.still && onScreen && !document.hidden;
    if (run && !frame) {
      last = performance.now();
      frame = requestAnimationFrame(tick);
    } else if (!run && frame) {
      cancelAnimationFrame(frame);
      frame = 0;
    }
  }
  /** How high the still fox holds its head before it ducks. */
  let neckRest = 0;
  function drawStill() {
    if (!rig || !fox || !options.still) return;
    layout();
    if (!width) return;
    rig.neck.position.y = neckRest;
    scene.updateMatrixWorld();
    duck(rig);
    fox.settle();
    renderer.render(scene, camera);
  }

  const onPointer = (event: PointerEvent) => {
    pointer = { x: event.clientX, y: event.clientY };
    pointerAge = 0;
  };
  const onDown = (event: PointerEvent) => {
    onPointer(event);
    if (!fox || scan || (story && !story.idle) || !(event.target instanceof Element) || event.target.closest("a, button")) return;
    // Close enough to the head counts as a pat.
    rig!.neck.getWorldPosition(point);
    point.y += 0.8;
    const top = point.clone().setY(point.y + 1.3).project(camera);
    point.project(camera);
    const x = ((point.x + 1) / 2) * width, y = ((1 - point.y) / 2) * height;
    const radius = (Math.abs(top.y - point.y) / 2) * height;
    if (Math.hypot(event.clientX - x, event.clientY - y) < radius) {
      fox.stopAct();
      fox.pet();
      petted = 1.3;
    }
  };
  const onLayout = () => {
    layoutDirty = true;
    drawStill();
  };
  const onResize = () => {
    if (scan && scan.phase !== "solved") endScan();
    onLayout();
  };
  const onScroll = () => {
    // The story follows the scroll by itself, without asking the page where anything is.
    if (story) return;
    if (scan && scan.phase !== "solved") endScan();
    onLayout();
  };

  const resize = new ResizeObserver(onResize);
  const seen = new IntersectionObserver(([entry]) => {
    onScreen = entry.isIntersecting;
    // Its last picture must not stay behind when it leaves.
    canvas.style.visibility = onScreen ? "" : "hidden";
    play();
  });
  const listen = new AbortController();
  const passive = { passive: true, signal: listen.signal };
  if (!options.still) {
    window.addEventListener("pointermove", onPointer, passive);
    window.addEventListener("pointerdown", onDown, passive);
  }
  window.addEventListener("scroll", onScroll, passive);
  // The loop draws again by itself; a still fox has to be asked.
  canvas.addEventListener("webglcontextrestored", drawStill, passive);
  document.addEventListener("visibilitychange", play, passive);

  const start = async () => {
    const built = await buildRig(small ? 0.85 : 1);
    if (disposed) return built.dispose();
    rig = built;
    rig.paint(look);
    fox = new Fox(rig);
    scene.add(rig.root);
    if (options.still) {
      // Settle into a quiet, awake pose and stay there.
      fox.mood = "calm";
      fox.busy = true;
      fox.lookAt(new Vector3(-0.4, 2.5, 8));
      for (let i = 0; i < 240; i++) fox.update(1 / 60);
      contact.position.x = rig.root.position.x;
      contact.rotation.z = rig.root.rotation.y;
      neckRest = rig.neck.position.y;
    } else {
      story = options.story?.begin({ fox, rig, scene, camera, renderer, beam, contact, look }) ?? null;
      fox.update(0.001);
    }
    layout();
    scene.updateMatrixWorld();
    if (width) duck(rig);
    fox.settle();
    await Promise.all([renderer.compileAsync(scene, camera), story?.prepare()]);
    if (disposed) return;
    if (width) renderer.render(scene, camera);
    resize.observe(spot);
    resize.observe(canvas);
    // The page around it grows when its words change, which can move the box without resizing it.
    if (canvas.parentElement) resize.observe(canvas.parentElement);
    seen.observe(story ? options.story!.within : spot);
    options.onReady();
    play();
  };
  start().catch((error) => {
    if (disposed) return;
    console.error("The fox could not be drawn", error);
    dispose();
    options.onFail();
  });

  function dispose() {
    disposed = true;
    cancelAnimationFrame(frame);
    listen.abort();
    resize.disconnect();
    seen.disconnect();
    scan?.dispose();
    story?.dispose();
    beam.dispose();
    studio.dispose();
    rig?.dispose();
    environment.dispose();
    renderer.dispose();
  }

  return {
    lookAt(at) {
      pointer = at;
      pointerAge = at ? 0 : Infinity;
    },
    scan(target) {
      if (!options.still && !disposed) beginScan(target);
    },
    play: (act) => fox?.play(act),
    moveTo(next) {
      if (disposed) return;
      resize.unobserve(spot);
      if (!story) seen.unobserve(spot);
      spot = next;
      resize.observe(spot);
      if (!story) seen.observe(spot);
      onLayout();
    },
    dispose,
  };
}
