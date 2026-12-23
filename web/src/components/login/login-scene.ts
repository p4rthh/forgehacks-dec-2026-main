import {
  Color,
  Group,
  InstancedMesh,
  Matrix4,
  Mesh,
  MeshStandardMaterial,
  NeutralToneMapping,
  PerspectiveCamera,
  Scene,
  SRGBColorSpace,
  Vector3,
  WebGLRenderer,
} from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { Fox } from "@/fox/fox";
import { ARCTIC } from "@/fox/look";
import { buildRig, type Rig } from "@/fox/rig";
import { clamp, Spring } from "@/fox/spring";
import { studioEnvironment, studioFloor } from "@/fox/studio";
import { Paws } from "./fox-paws";
import { FlyHome } from "./fly-home";

// The login picture: the fox in front of a wall of drawers. One drawer, with the amber label, is yours.
// It watches what you type, covers its eyes for the password (fox-paws.ts), and the drawer opens when you are in.
// The fox itself comes from src/fox and is only used here, never changed.

/** Everything to adjust by hand. */
const WALL = {
  drawer: "#2a5bd0",
  handle: "#c9d8f7",
  label: "#e6eeff",
  mine: "#ffc94d",
  paper: "#ffffff",
  /** Size of one drawer front, the gap between them, and how far behind the fox they are. */
  width: 1.72,
  height: 0.98,
  gap: 0.07,
  z: -2.7,
  columns: 19,
  rows: 9,
  /** Which drawer is yours, counted from the one right behind the fox. */
  mineAt: { column: -1, row: 2 },
  /** How far it slides out. */
  open: 1.25,
  /** How far the papers rise out of it. */
  lift: 0.42,
};
/** Seconds it looks at the visitor after its paws come down. */
const GREET = 1.6;
const FOV = 28;
const FOX_BOX = { height: 4.75, width: 4.75, centre: 0.22 };

/** "peek" is "hide" with one paw held open. */
export type FoxMood = "idle" | "watch" | "hide" | "peek" | "open";

export type LoginScene = {
  /** `at` is the window point it watches. */
  set(mood: FoxMood, at?: { x: number; y: number }): void;
  /** A small start, when something went wrong. */
  startle(): void;
  dispose(): void;
};

type Options = { spot: HTMLElement; still: boolean; onReady(): void };

/** Throws if WebGL is not available. */
export function createLoginScene(canvas: HTMLCanvasElement, { spot, still, onReady }: Options): LoginScene {
  const small = Math.min(window.innerWidth, window.innerHeight) < 600;
  const renderer = new WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: "high-performance" });
  renderer.outputColorSpace = SRGBColorSpace;
  renderer.toneMapping = NeutralToneMapping;
  renderer.setClearAlpha(0);
  let ratio = Math.min(window.devicePixelRatio || 1, small ? 2 : 1.75);

  const scene = new Scene();
  const camera = new PerspectiveCamera(FOV, 1, 0.5, 80);
  const environment = studioEnvironment(renderer, ARCTIC);
  scene.environment = environment.texture;
  scene.environmentIntensity = ARCTIC.ambient;
  const studio = studioFloor(renderer, small ? 1024 : 1536);
  studio.paint(ARCTIC);
  scene.add(studio.group);
  const wall = buildWall();
  scene.add(wall.group);

  let rig: Rig | null = null;
  let fox: Fox | null = null;
  let paws: Paws | null = null;
  let ornament: FlyHome | null = null;
  let sinceHiding = Infinity;
  let mood: FoxMood = "idle";
  let at: { x: number; y: number } | null = null;
  let pointer: { x: number; y: number } | null = null;
  let pointerAge = Infinity;
  let disposed = false;
  let width = 0, height = 0, dirty = true;
  const look = new Vector3();
  const drawer = new Spring(0, 1.1, 0.82);

  function layout() {
    const box = spot.getBoundingClientRect();
    if (!canvas.clientWidth || !canvas.clientHeight || !box.width || !box.height) return;
    dirty = false;
    width = canvas.clientWidth;
    height = canvas.clientHeight;
    renderer.setPixelRatio(ratio);
    renderer.setSize(width, height, false);
    const scale = Math.min(box.height / FOX_BOX.height, box.width / FOX_BOX.width);
    camera.aspect = width / height;
    camera.position.set(0, 2.75, height / scale / (2 * Math.tan((FOV * Math.PI) / 360)));
    camera.lookAt(0, 1.95, 0);
    camera.clearViewOffset();
    camera.updateMatrixWorld();
    // Slide the picture, not the fox, so it looks the same wherever it sits on the page.
    look.set(FOX_BOX.centre, 0, 1.62).project(camera);
    const canvasBox = canvas.getBoundingClientRect();
    const dx = box.left - canvasBox.left + box.width / 2 - ((look.x + 1) / 2) * width;
    const dy = box.bottom - canvasBox.top - ((1 - look.y) / 2) * height;
    camera.setViewOffset(width, height, -dx, -dy, width, height);
  }

  /** The world point drawn at a window pixel, on the plane `z`. */
  function toWorld({ x, y }: { x: number; y: number }, z: number) {
    const box = canvas.getBoundingClientRect();
    look.set(((x - box.left) / width) * 2 - 1, 1 - ((y - box.top) / height) * 2, 0.5).unproject(camera).sub(camera.position);
    return look.multiplyScalar((z - camera.position.z) / look.z).add(camera.position);
  }

  function update(dt: number) {
    if (!fox || !rig || !paws) return;
    pointerAge += dt;
    const hiding = mood === "hide" || mood === "peek";
    sinceHiding = hiding ? 0 : sinceHiding + dt;
    paws.covering = hiding;
    paws.open = mood === "peek";
    fox.busy = mood !== "idle" || sinceHiding < GREET;
    fox.mood = mood === "open" ? "solved" : "calm";
    if (hiding) fox.lookAt(look.copy(camera.position));
    else if (width && mood === "watch" && at) fox.lookAt(toWorld(at, 3));
    else if (sinceHiding < GREET) fox.lookAt(look.copy(camera.position));
    else if (width && pointer && pointerAge < 2.6) fox.lookAt(toWorld(pointer, 3));
    else fox.lookAt(null);
    fox.update(dt);
    ornament?.update(dt);

    drawer.target = mood === "open" ? 1 : 0;
    const steps = Math.ceil(dt / 0.008);
    for (let i = 0; i < steps; i++) drawer.step(dt / steps);
    wall.slide(drawer.value);

    studio.contact.position.x = rig.root.position.x;
    studio.contact.rotation.z = rig.root.rotation.y;
    scene.updateMatrixWorld();
    fox.settle();
  }

  let frame = 0, last = 0, onScreen = true, slow = 0, counted = 0;
  function tick(now: number) {
    frame = requestAnimationFrame(tick);
    const gap = (now - last) / 1000;
    last = now;
    if (dirty) layout();
    if (!width) return;
    update(clamp(gap, 0.001, 0.05));
    renderer.render(scene, camera);
    // A machine that cannot keep up gets fewer pixels.
    if (gap >= 0.25) return;
    counted++;
    if (gap > 0.021) slow++;
    if (counted < 60) return;
    if (slow > 24 && ratio > 1) {
      ratio = Math.max(1, ratio - 0.25);
      dirty = true;
    }
    slow = counted = 0;
  }
  function play() {
    const run = !disposed && !!fox && !still && onScreen && !document.hidden;
    if (run && !frame) {
      last = performance.now();
      frame = requestAnimationFrame(tick);
    } else if (!run && frame) {
      cancelAnimationFrame(frame);
      frame = 0;
    }
  }
  /** Without motion it is a picture: it changes pose at once and only when something happens. */
  function drawStill() {
    if (!still || !fox || disposed) return;
    layout();
    if (!width) return;
    for (let i = 0; i < 240; i++) update(1 / 60);
    renderer.render(scene, camera);
  }

  const listen = new AbortController();
  const passive = { passive: true, signal: listen.signal };
  if (!still) {
    window.addEventListener("pointermove", (event) => {
      pointer = { x: event.clientX, y: event.clientY };
      pointerAge = 0;
    }, passive);
  }
  document.addEventListener("visibilitychange", play, passive);
  // Without this the browser would not bring a lost picture back.
  canvas.addEventListener("webglcontextlost", (event) => event.preventDefault(), { signal: listen.signal });
  canvas.addEventListener("webglcontextrestored", drawStill, passive);
  const resize = new ResizeObserver(() => {
    dirty = true;
    drawStill();
  });
  const seen = new IntersectionObserver(([entry]) => {
    onScreen = entry.isIntersecting;
    play();
  });

  async function start() {
    const built = await buildRig(small ? 0.85 : 1);
    if (disposed) return built.dispose();
    rig = built;
    rig.paint(ARCTIC);
    ornament = new FlyHome(rig);
    fox = new Fox(rig);
    fox.mood = "calm";
    const own = (paws = new Paws(rig, !still));
    fox.after = (dt) => own.apply(dt);
    scene.add(rig.root);
    layout();
    // Already awake and at ease in the first picture.
    for (let i = 0; i < 150; i++) update(1 / 60);
    await renderer.compileAsync(scene, camera);
    if (disposed) return;
    if (still) drawStill();
    else if (width) renderer.render(scene, camera);
    resize.observe(spot);
    resize.observe(canvas);
    seen.observe(canvas);
    onReady();
    play();
  }
  start().catch((error) => {
    if (disposed) return;
    console.error("The login picture could not be drawn", error);
    dispose();
  });

  function dispose() {
    disposed = true;
    cancelAnimationFrame(frame);
    listen.abort();
    resize.disconnect();
    seen.disconnect();
    wall.dispose();
    studio.dispose();
    paws?.dispose();
    rig?.dispose();
    environment.dispose();
    renderer.dispose();
  }

  return {
    set(next, point) {
      const same = next === mood;
      mood = next;
      at = point ?? null;
      // A still picture does not follow each letter.
      if (still && same) return;
      if (same) paws?.typed();
      if (next !== "idle") {
        // Before the act is over: that puts the ornament back on the hat in one frame.
        ornament?.start();
        fox?.stopAct();
      }
      drawStill();
    },
    startle() {
      fox?.pet();
    },
    dispose,
  };
}

/** Rows of drawers. All are drawn in three calls, except yours, which can move. */
function buildWall() {
  const { width, height, gap, z, columns, rows, mineAt } = WALL;
  const group = new Group();
  const box = (w: number, h: number, d: number, r: number) => new RoundedBoxGeometry(w, h, d, 3, r);
  const front = box(width, height, 0.3, 0.05);
  const handle = box(0.5, 0.07, 0.12, 0.03);
  const label = box(0.46, 0.2, 0.03, 0.012);
  const paint = (color: string, roughness: number) => new MeshStandardMaterial({ color, roughness });
  const blue = paint(WALL.drawer, 0.5), metal = paint(WALL.handle, 0.32), card = paint(WALL.label, 0.8);
  const amber = paint(WALL.mine, 0.6), paper = paint(WALL.paper, 0.85);
  amber.emissive = new Color(WALL.mine);
  amber.emissiveIntensity = 0.25;

  const cells: [number, number][] = [];
  const half = (columns - 1) / 2;
  for (let c = -half; c <= half; c++) for (let r = 0; r < rows; r++) if (c !== mineAt.column || r !== mineAt.row) cells.push([c, r]);
  const place = ([c, r]: [number, number]) => new Vector3(c * (width + gap), (r + 0.5) * (height + gap), z);
  const matrix = new Matrix4();
  const HANDLE = new Vector3(0, -0.16, 0.2), LABEL = new Vector3(0, 0.17, 0.155);
  const many = (geometry: RoundedBoxGeometry, material: MeshStandardMaterial, offset = new Vector3()) => {
    const mesh = new InstancedMesh(geometry, material, cells.length);
    cells.forEach((cell, i) => mesh.setMatrixAt(i, matrix.makeTranslation(place(cell).add(offset))));
    mesh.receiveShadow = true;
    // Its own bounds would be those of one drawer.
    mesh.frustumCulled = false;
    group.add(mesh);
    return mesh;
  };
  const instanced = [many(front, blue), many(handle, metal, HANDLE), many(label, card, LABEL)];

  const mine = new Group();
  const home = place([mineAt.column, mineAt.row]);
  mine.position.copy(home);
  const extra: RoundedBoxGeometry[] = [];
  const add = (geometry: RoundedBoxGeometry, material: MeshStandardMaterial, x = 0, y = 0, dz = 0) => {
    const mesh = new Mesh(geometry, material);
    mesh.position.set(x, y, dz);
    mesh.castShadow = mesh.receiveShadow = true;
    mine.add(mesh);
    if (![front, handle, label].includes(geometry)) extra.push(geometry);
    return mesh;
  };
  add(front, blue);
  add(handle, metal, HANDLE.x, HANDLE.y, HANDLE.z);
  add(label, amber, LABEL.x, LABEL.y, LABEL.z);
  const deep = 1.5;
  for (const side of [-1, 1]) add(box(0.05, height * 0.72, deep, 0.02), blue, side * (width / 2 - 0.07), -0.08, -deep / 2);
  add(box(width - 0.12, 0.05, deep, 0.02), blue, 0, -height * 0.42, -deep / 2);
  // The saved checks inside: two white sheets and an amber one.
  const papers = [-0.3, -0.52, -0.74].map((dz, i) => {
    const sheet = add(box(width - 0.36, 0.7, 0.03, 0.012), i === 1 ? amber : paper, 0, -0.02 + (i === 1 ? 0.07 : 0), dz);
    sheet.rotation.x = -0.1;
    return { sheet, low: sheet.position.y };
  });
  group.add(mine);

  return {
    group,
    slide(open: number) {
      mine.position.z = home.z + open * WALL.open;
      for (const { sheet, low } of papers) sheet.position.y = low + open * WALL.lift;
    },
    dispose() {
      [front, handle, label, ...extra].forEach((g) => g.dispose());
      [blue, metal, card, amber, paper].forEach((m) => m.dispose());
      instanced.forEach((m) => m.dispose());
    },
  };
}
