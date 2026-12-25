import { BufferGeometry, Color, DataTexture, FloatType, Mesh, type PerspectiveCamera, RGBAFormat, ShaderMaterial, Vector2, Vector3 } from "three";
import { SLIDE } from "./beats";
import { PURPLE } from "./blade";
import { planeDepth, type Target, type Trace } from "./flight";
import { slice, type Cut, type Ink } from "./slices";
import { Sparks } from "./sparks";

const COLUMNS = 256;

/** The headline as solid pieces, drawn exactly where the real one is. Units are pixels, y up, from the top left corner of a
    picture that has `room` around the headline's box. */
export class Title {
  readonly mesh: Mesh<BufferGeometry, ShaderMaterial>;
  /** The same letters, only as something the hat can be behind. Goes into the fox's scene, drawn after the fox. */
  readonly shield: Mesh<BufferGeometry, ShaderMaterial>;
  readonly sparks = new Sparks();
  em = 100;
  room = { x: 0, y: 0 };
  pieces = 0;
  private material = titleMaterial();
  private looked = "";

  constructor() {
    this.mesh = new Mesh(new BufferGeometry(), this.material);
    this.shield = new Mesh(this.mesh.geometry, shieldMaterial());
    this.shield.renderOrder = 10;
    this.shield.visible = false;
    this.mesh.frustumCulled = this.shield.frustumCulled = false;
  }

  /** Reads the real headline and cuts it up along `traces`, given in window pixels. Does nothing if `seen` is still the same. */
  build(heading: HTMLElement, seen: string, traces: () => readonly [Trace, Trace]) {
    const box = heading.getBoundingClientRect();
    // Looking is cheap, drawing is not.
    seen = [seen, heading.textContent, box.width, box.height, box.left % 1, box.top % 1, window.devicePixelRatio].join("|");
    if (seen === this.looked) return false;
    const picture = draw(heading, box);
    if (!picture) return false;
    this.looked = seen;
    this.em = picture.em;
    this.room = picture.room;
    const { ink, room, em } = picture, wide = ink.width * ink.cell;
    const ways = traces();
    this.sparks.lay(ways, box.left - room.x, box.top - room.y, box.left, box.left + picture.right, em);
    const cuts = ways.map((trace) => cutOf(trace, box.left - room.x, box.top - room.y, wide)) as [Cut, Cut];
    const { geometry, pieces } = slice(ink, cuts, em);
    this.mesh.geometry.dispose();
    this.mesh.geometry = this.shield.geometry = geometry;
    this.pieces = pieces;
    const { uCuts, uWide, uEm } = this.material.uniforms;
    const rows = new Float32Array(COLUMNS * 4);
    for (let i = 0; i < COLUMNS; i++) rows.set([cuts[0].y[i], cuts[0].at[i], cuts[1].y[i], cuts[1].at[i]], i * 4);
    uCuts.value?.dispose();
    uCuts.value = new DataTexture(rows, COLUMNS, 1, RGBAFormat, FloatType);
    uCuts.value.needsUpdate = true;
    uWide.value = wide;
    uEm.value = em;
    return true;
  }

  /** `fall` is how hard things fall, in pixels per second per second. `heat` 0: the cuts are only there, they do not glow. */
  set(time: number, fall: number, heat: number, seam: number) {
    const { uT, uFall, uHeat, uSeam } = this.material.uniforms;
    uT.value = time;
    uFall.value = fall;
    uHeat.value = heat;
    uSeam.value = seam;
    this.sparks.mesh.visible = this.sparks.lines.visible = heat > 0;
    this.sparks.mesh.material.uniforms.uT.value = time;
    this.sparks.mesh.material.uniforms.uFall.value = fall;
  }

  /** Lines the shield up with the letters: `x` and `y` are the picture's corner from the middle of the window. */
  guard(camera: PerspectiveCamera, x: number, y: number, width: number, height: number) {
    const { uAt, uHalf, uDepth } = this.shield.material.uniforms;
    uAt.value.set(x, y);
    uHalf.value.set(width / 2, height / 2);
    planeDepth(camera, uDepth.value);
  }

  dispose() {
    this.mesh.geometry.dispose();
    this.material.uniforms.uCuts.value?.dispose();
    this.material.dispose();
    this.shield.material.dispose();
    this.sparks.dispose();
  }
}

/** A cut from one side of the picture to the other, from what the blade has touched. Past its ends it runs straight on. */
function cutOf(trace: Trace, left: number, top: number, wide: number): Cut {
  const y = new Float32Array(COLUMNS), at = new Float32Array(COLUMNS), step = wide / (COLUMNS - 1);
  const points = trace.map((p) => ({ x: p.x - left, y: p.y - top, at: p.at })).sort((a, b) => a.x - b.x);
  if (points.length < 2) return { y: y.fill(-1e4), at: at.fill(1e3), step };
  const last = points.length - 1, reach = Math.max(1, Math.round(last * 0.06));
  const ends = [[points[0], points[reach]], [points[last], points[last - reach]]].map(([p, q]) => ({ p, y: (q.y - p.y) / (q.x - p.x || 1), at: (q.at - p.at) / (q.x - p.x || 1) }));
  for (let i = 0, n = 1; i < COLUMNS; i++) {
    const x = i * step, end = x < points[0].x ? ends[0] : x > points[last].x ? ends[1] : null;
    if (end) {
      y[i] = end.p.y + end.y * (x - end.p.x);
      at[i] = end.p.at + end.at * (x - end.p.x);
      continue;
    }
    while (n < last && points[n].x < x) n++;
    const p = points[n - 1], q = points[n], k = q.x === p.x ? 0 : (x - p.x) / (q.x - p.x);
    y[i] = p.y + (q.y - p.y) * k;
    at[i] = p.at + (q.at - p.at) * k;
  }
  return { y, at, step };
}

/** Where the words are in the window: what the hat has to go through. */
export function inkOf(heading: HTMLElement): Target | null {
  const boxes = [...heading.querySelectorAll<HTMLElement>("[data-word]")].map((word) => {
    const at = word.getBoundingClientRect(), own = getComputedStyle(word), padX = parseFloat(own.paddingLeft), padY = parseFloat(own.paddingTop);
    return { left: at.left + padX, right: at.right - padX, top: at.top + padY, bottom: at.bottom - padY };
  });
  if (!boxes.length) return null;
  const all = (side: keyof (typeof boxes)[0]) => boxes.map((b) => b[side]);
  const left = Math.min(...all("left")), right = Math.max(...all("right")), top = Math.min(...all("top")), bottom = Math.max(...all("bottom")), half = (top + bottom) / 2;
  const middle = Math.max(...boxes.filter((b) => b.top < half && b.bottom > half).map((b) => (b.right - left) / (right - left)), 0.4);
  return { left, right, top, bottom, middle };
}

/** Draws the headline's words where the browser has put them, in the same font, and samples the ink. */
function draw(heading: HTMLElement, box: DOMRect) {
  const words = [...heading.querySelectorAll<HTMLElement>("[data-word]")];
  if (!words.length || !box.width || !box.height) return null;
  const style = getComputedStyle(heading);
  const em = parseFloat(style.fontSize);
  // One sample for each screen pixel, on the same grid, so the letters get the very same shapes.
  const dots = Math.max(1, window.devicePixelRatio || 1), snap = (n: number) => Math.round(n * dots) / dots;
  const least = Math.ceil(em * 0.3), roomX = least + box.left - snap(box.left), roomY = least + box.top - snap(box.top);
  const width = Math.ceil((box.width + least * 2) * dots), height = Math.ceil((box.height + least * 2) * dots);
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const pen = canvas.getContext("2d", { willReadFrequently: true });
  if (!pen) return null;
  pen.scale(dots, dots);
  pen.translate(roomX, roomY);
  pen.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
  pen.letterSpacing = style.letterSpacing === "normal" ? "0px" : style.letterSpacing;
  pen.fontKerning = "normal";
  // An empty box in a line of text stands on the line the letters stand on.
  const probe = document.createElement("span");
  probe.style.display = "inline-block";

  const rows: { top: number; bottom: number; left: number; right: number; color: number }[] = [];
  for (const [n, word] of words.entries()) {
    const at = word.getBoundingClientRect(), own = getComputedStyle(word);
    const padX = parseFloat(own.paddingLeft), padY = parseFloat(own.paddingTop);
    const left = at.left - box.left + padX, right = at.right - box.left - padX;
    const top = at.top - box.top + padY, bottom = at.bottom - box.top - padY;
    // The browser starts a line of letters on a whole screen pixel.
    word.append(probe);
    const base = snap(probe.getBoundingClientRect().bottom) - box.top;
    probe.remove();
    let row = rows.at(-1);
    if (!row || Math.abs(row.top - top) > (bottom - top) / 2) rows.push((row = { top, bottom, left, right, color: 0xffffff }));
    // Green says which line a sample belongs to, and blue which word: tall letters reach into the line above.
    pen.fillStyle = `rgb(255 ${(rows.length - 1) * 16} ${(n + 1) * 8})`;
    pen.fillText(word.textContent ?? "", snap(box.left + left) - box.left, base);
    row.right = Math.max(row.right, right);
    // The colour it rests in, not the colour of a scan that happens to be running.
    row.color = new Color(own.getPropertyValue("--home-rest").trim() || own.color).getHex();
  }
  const pixels = pen.getImageData(0, 0, width, height).data;
  const data = new Uint8Array(width * height), line = new Uint8Array(width * height), word = new Uint8Array(width * height);
  for (let i = 0; i < data.length; i++) {
    data[i] = pixels[i * 4 + 3];
    line[i] = Math.round(pixels[i * 4 + 1] / 16);
    word[i] = Math.round(pixels[i * 4 + 2] / 8);
  }
  // Where there is hardly any ink the colour is not exact: such a sample goes with the one next to it.
  for (let i = 1; i < data.length - 1; i++)
    if (data[i] && data[i] < 100) for (const j of [i - 1, i + 1, i - width, i + width]) if (data[j] >= 100) (word[i] = word[j]), (line[i] = line[j]);
  const colors = rows.map((row) => row.color);
  const ink: Ink = { data, line, word, width, height, cell: 1 / dots, colors };
  return {
    ink,
    em,
    right: Math.max(...rows.map((row) => row.right)),
    room: { x: roomX, y: roomY },
  };
}

/** Only depth, and only of the letters' faces, at the depth the headline has among the fox and its hat. */
const shieldMaterial = () =>
  new ShaderMaterial({
    colorWrite: false,
    side: 2,
    uniforms: { uAt: { value: new Vector2() }, uHalf: { value: new Vector2(1, 1) }, uDepth: { value: new Vector3() } },
    vertexShader: /* glsl */ `
      attribute vec2 pivot; attribute float face; uniform vec2 uAt, uHalf; uniform vec3 uDepth;
      void main() {
        vec2 p = (uAt + vec2(pivot.x + position.x, position.y - pivot.y)) / uHalf;
        gl_Position = face < 0.5 ? vec4(p, dot(uDepth, vec3(p, 1.0)), 1.0) : vec4(2.0, 2.0, 2.0, 1.0);
      }`,
    fragmentShader: "void main() { gl_FragColor = vec4(0.0); }",
  });

/** The whole fall is worked out from the clock on the graphics card, so it runs backward as easily as forward. */
const titleMaterial = () =>
  new ShaderMaterial({
    side: 2,
    uniforms: {
      uT: { value: 0 },
      uFall: { value: 2000 },
      uEm: { value: 100 },
      uWide: { value: 1 },
      uHeat: { value: 0 },
      uSeam: { value: 1 },
      uCuts: { value: null as DataTexture | null },
      uLight: { value: new Vector3(-0.42, 0.62, 0.66).normalize() },
    },
    vertexShader: /* glsl */ `
      attribute vec2 pivot; attribute vec3 tint, slip, tip; attribute float face;
      uniform float uT, uFall, uEm;
      varying vec3 vTint, vNormal; varying vec2 vHome; varying float vFace, vAway;
      vec3 turned(vec3 v, vec3 axis, float a) { float c = cos(a), s = sin(a); return v * c + cross(axis, v) * s + axis * dot(axis, v) * (1.0 - c); }
      void main() {
        float t = uT - ${SLIDE.toFixed(3)}, rest = tip.y - tip.x;
        /* On the slope its own weight pulls it along the cut. Off the slope the same weight pulls it straight down. */
        float on = clamp(t - tip.x, 0.0, rest), off = max(0.0, t - tip.y), pull = uFall * slip.z;
        vec2 way = slip.xy * pull * (0.5 * on * on + rest * off) - vec2(0.0, 0.5 * uFall * off * off);
        /* It tips over the edge as it runs out of support, and then keeps on turning as it was. */
        float over = uFall / uEm * tip.z * (off < 0.2 ? 0.5 * off * off : 0.2 * off - 0.02);
        vec3 axis = normalize(vec3(0.3, 0.0, -1.0));
        vAway = smoothstep(0.0, 0.1, off);
        vec3 p = position;
        /* Flat until it comes loose: from the side the page would already show how thick the letters are. */
        p.z *= 0.03 + 0.97 * vAway;
        p = turned(p, axis, over) + vec3(pivot.x, -pivot.y, 0.0) + vec3(way, 0.0);
        /* What was above falls in front of what was below, so no two blocks go through each other. */
        p.z += uEm * 0.9 * vAway * step(tip.x, 0.15) * (tip.x < 0.05 ? 2.0 : 1.0);
        vNormal = turned(normal, axis, over);
        vTint = tint; vFace = face; vHome = pivot + vec2(position.x, -position.y);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
      }`,
    fragmentShader: /* glsl */ `
      precision highp sampler2D;
      varying vec3 vTint, vNormal; varying vec2 vHome; varying float vFace, vAway;
      uniform vec3 uLight; uniform float uT, uEm, uWide, uHeat, uSeam; uniform sampler2D uCuts;
      const vec3 PURPLE = vec3(${PURPLE.map((n) => n.toFixed(3)).join(", ")});
      void main() {
        vec3 n = normalize(vNormal);
        /* 1 for a face that looks straight at the reader, so nothing changes as it comes loose. */
        float lit = 0.42 + 0.58 * clamp(dot(n, uLight) / uLight.z, 0.0, 1.25);
        float glint = pow(max(dot(reflect(-uLight, n), vec3(0.0, 0.0, 1.0)), 0.0), 24.0) * 0.5 * vAway * step(vFace, 0.5);
        vec3 side = vTint * vec3(0.30, 0.38, 0.62);
        vec3 base = vFace < 0.5 ? vTint : vFace < 1.5 ? side * (0.75 + 0.5 * lit) : vTint * vec3(0.5, 0.58, 0.8);
        vec3 color = mix(vTint, base, vAway) * mix(1.0, lit, vAway) + glint;
        float at = clamp(vHome.x / uWide, 0.0, 1.0) * ${(COLUMNS - 1).toFixed(1)}; int i = min(int(at), ${COLUMNS - 2});
        vec4 a = texelFetch(uCuts, ivec2(i, 0), 0), b = texelFetch(uCuts, ivec2(i + 1, 0), 0), cut = mix(a, b, at - float(i));
        vec2 steep = (b.xz - a.xz) * ${(COLUMNS - 1).toFixed(1)} / uWide;
        vec2 d = abs(vHome.y - cut.xz) / sqrt(1.0 + steep * steep), since = uT - cut.yw, done = step(vec2(0.0), since);
        gl_FragColor = vec4(color, 1.0);
        #include <colorspace_fragment>
        /* A hair of dark stays where the blade went. */
        vec2 seam = (1.0 - smoothstep(0.35, 1.25, d)) * done * uSeam * (1.0 - vAway);
        gl_FragColor.rgb *= 1.0 - 0.62 * max(seam.x, seam.y);
        /* White hot and razor thin, purple close round it. It burns until the blocks have come apart. */
        float waits = 1.0 - smoothstep(${(SLIDE + 0.12).toFixed(3)}, ${(SLIDE + 0.6).toFixed(3)}, uT);
        for (int k = 0; k < 2; k++) {
          float age = max(k == 0 ? since.x : since.y, 0.0), far = k == 0 ? d.x : d.y, hot = (k == 0 ? done.x : done.y) * uHeat * waits;
          float glow = exp(-far / (uEm * (0.014 + 0.02 * exp(-age * 9.0)))) * hot, core = (1.0 - smoothstep(0.012 * uEm, 0.012 * uEm + 1.0, far)) * hot;
          gl_FragColor.rgb = mix(gl_FragColor.rgb, PURPLE, min(1.0, glow));
          gl_FragColor.rgb = mix(gl_FragColor.rgb, vec3(1.0, 0.96, 1.0), core);
        }
      }`,
  });
