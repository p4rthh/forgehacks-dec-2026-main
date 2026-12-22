import { Color, Mesh, ShaderMaterial, Vector2, Vector3 } from "three";
import { FIRE, FLIGHT, gunOf, ROUNDS, RUPTURE, SHOTS } from "./beats";
import { shatter, type Hole, type Ink, type Point } from "./shards";

/** The headline as solid pieces, drawn exactly where the real one is. Units are pixels, y up, from the top left corner of a
    picture that has `room` around the headline's box. */
export class Title {
  readonly mesh: Mesh;
  /** Where each bullet lands, in pixels from the picture's top left corner. */
  hits: Hole[] = [];
  em = 100;
  room = { x: 0, y: 0 };
  pieces = 0;
  private material = titleMaterial();
  private made = "";
  private looked = "";

  constructor() {
    this.mesh = new Mesh(undefined, this.material);
    this.mesh.frustumCulled = false;
  }

  /** Reads the real headline and cuts it up. Does nothing if it still looks the same. */
  build(heading: HTMLElement) {
    const box = heading.getBoundingClientRect();
    // Looking is cheap, drawing is not.
    const seen = [heading.textContent, box.width, box.height, box.left % 1, window.devicePixelRatio].join("|");
    if (seen === this.looked) return false;
    const picture = draw(heading, box);
    if (!picture) return false;
    this.looked = seen;
    if (picture.key === this.made) return false;
    this.made = picture.key;
    this.em = picture.em;
    this.room = picture.room;
    this.hits = sweep(picture);
    const { geometry, pieces } = shatter(picture.ink, this.hits, picture.em);
    this.mesh.geometry.dispose();
    this.mesh.geometry = geometry;
    this.pieces = pieces;
    this.material.uniforms.uEm.value = picture.em;
    if (this.hits.length) this.material.uniforms.uLast.value.set(this.hits.at(-1)!.x, this.hits.at(-1)!.y);
    return true;
  }

  /** What a gun points at: it runs along the holes it is making. */
  aim(gun: number, time: number, out: Point) {
    const { hits } = this;
    let a = gun, b = gun;
    while (b + 2 < hits.length && SHOTS[b] < time) (a = b), (b += 2);
    if (!hits[b]) return out;
    const k = a === b ? 1 : Math.min(1, Math.max(0, (time - SHOTS[a]) / (SHOTS[b] - SHOTS[a])));
    out.x = hits[a].x + (hits[b].x - hits[a].x) * k;
    out.y = hits[a].y + (hits[b].y - hits[a].y) * k;
    return out;
  }

  /** `fall` is how hard things fall, in pixels per second per second. */
  set(time: number, fall: number) {
    this.material.uniforms.uT.value = time;
    this.material.uniforms.uFall.value = fall;
  }

  dispose() {
    this.mesh.geometry.dispose();
    this.material.dispose();
  }
}

/** The far gun works down from the first line, the near one up from the last, and they meet in the middle. */
function sweep({ rows, em, spot }: NonNullable<ReturnType<typeof draw>>): Hole[] {
  const holes: Hole[] = [];
  const each = ROUNDS / 2, random = (n: number) => (Math.sin(n * 127.1 + 11.7) * 43758.5453) % 1;
  for (let i = 0; i < ROUNDS; i++) {
    const gun = gunOf(i), run = (Math.floor(i / 2) + 0.5) / each * (rows / 2), pass = Math.floor(run), part = run - pass;
    const left = (pass + gun) % 2 === 1;
    const along = 0.03 + 0.94 * (left ? part : 1 - part) + random(i) * 0.03;
    const at = spot(gun ? rows - 1 - pass : pass, along, random(i + 90) * 0.26, holes);
    holes.push({ ...at, r: em * (0.056 + 0.02 * Math.abs(random(i + 40))), at: SHOTS[i] + FLIGHT });
  }
  return holes;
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
  let key = `${pen.font}|${box.width}|${box.height}`;
  for (const word of words) {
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
    // Green says which line a sample belongs to: tall letters reach into the line above.
    pen.fillStyle = `rgb(255 ${(rows.length - 1) * 16} 0)`;
    pen.fillText(word.textContent ?? "", snap(box.left + left) - box.left, base);
    row.right = Math.max(row.right, right);
    // The colour it rests in, not the colour of a scan that happens to be running.
    row.color = new Color(own.getPropertyValue("--home-rest").trim() || own.color).getHex();
    key += `|${word.textContent}@${left.toFixed(1)},${top.toFixed(1)}`;
  }
  const pixels = pen.getImageData(0, 0, width, height).data;
  const data = new Uint8Array(width * height), line = new Uint8Array(width * height);
  for (let i = 0; i < data.length; i++) {
    data[i] = pixels[i * 4 + 3];
    line[i] = Math.round(pixels[i * 4 + 1] / 16);
  }
  const colors = rows.map((row) => row.color);
  const ink: Ink = { data, line, width, height, cell: 1 / dots, colors };
  return {
    ink,
    em,
    key: key + colors.join(""),
    rows: rows.length,
    /** The nearest solid ink to a place along a line, `up` letter heights off its middle, clear of the holes there are. */
    spot(index: number, along: number, up: number, taken: Point[]): Point {
      const row = rows[index];
      const x = (row.left + (row.right - row.left) * along + roomX) * dots, y = ((row.top + row.bottom) / 2 + up * em + roomY) * dots;
      const solid = (i: number, j: number) => (data[(j | 0) * width + (i | 0)] ?? 0) > 200;
      for (let r = 0; r < em * 1.2 * dots; r += 2 * dots)
        for (let a = 0; a < 16; a++) {
          const i = x + Math.cos(a * 0.3927) * r, j = y + Math.sin(a * 0.3927) * r, inside = em * 0.04 * dots;
          if (taken.some((o) => Math.hypot(o.x - i / dots, o.y - j / dots) < em * 0.17)) continue;
          if (solid(i, j) && solid(i - inside, j) && solid(i + inside, j) && solid(i, j - inside) && solid(i, j + inside)) return { x: i / dots, y: j / dots };
        }
      return { x: x / dots, y: y / dots };
    },
    room: { x: roomX, y: roomY },
  };
}

/** The whole flight is worked out from the clock on the graphics card, so it runs backward as easily as forward. */
const titleMaterial = () =>
  new ShaderMaterial({
    side: 2,
    uniforms: {
      uT: { value: 0 },
      uFall: { value: 2000 },
      uEm: { value: 100 },
      uLast: { value: new Vector2() },
      uLight: { value: new Vector3(-0.42, 0.62, 0.66).normalize() },
    },
    vertexShader: /* glsl */ `
      attribute vec3 pivot, tint; attribute vec4 dice, first, second; attribute float face, rim;
      uniform float uT, uFall, uEm; uniform vec2 uLast;
      varying vec3 vTint, vNormal; varying float vFace, vAway, vHot, vSolid;
      vec3 turned(vec3 v, vec3 axis, float a) { float c = cos(a), s = sin(a); return v * c + cross(axis, v) * s + axis * dot(axis, v) * (1.0 - c); }
      void main() {
        vec2 out2 = vec2(0.0); float open = 0.0, hot = 0.0;
        bool plug = first.w < 0.0;
        for (int i = 0; i < 2; i++) {
          vec4 hole = i == 0 ? first : second;
          /* The crack runs outward from the hole and opens most beside it. */
          float since = uT - hole.x, reach = smoothstep(0.0, 0.07, since) * max(hole.w, 0.0);
          float shake = sin(max(since, 0.0) * 80.0) * exp(-max(since, 0.0) * 18.0);
          out2 += hole.yz * reach * (0.024 + 0.022 * shake);
          open += reach * 0.6;
        }
        /* The more holes, the looser all of it hangs. */
        float riddled = smoothstep(${FIRE.from.toFixed(3)}, ${(FIRE.to + 0.3).toFixed(3)}, uT);
        open += 0.35 * riddled * riddled;
        /* The torn edge glows and cools. */
        float glow = uT - rim;
        hot = step(0.0, glow) * exp(-max(glow, 0.0) * 6.0);
        float t = 0.0; vec3 fly = vec3(0.0);
        {
          vec2 from = (pivot.xy - uLast) / uEm; from.y = -from.y;
          float d = length(from);
          t = max(0.0, uT - ${RUPTURE.toFixed(3)} - d * 0.03 - dice.w * 0.05);
          /* Out from the last hole and toward the reader. Heavy pieces are slower. */
          float push = mix(1.5, 0.75, pivot.z) * (0.65 + 0.7 * dice.x) / (0.7 + 0.32 * d);
          vec2 way = normalize(from + (dice.xy - 0.5) * 0.7);
          fly = vec3(way * vec2(3.6, 3.0) * push + vec2(0.0, 1.5 * dice.y), (0.3 + 4.6 * dice.z * dice.z) * push) * uEm;
        }
        if (plug) {
          t = max(0.0, uT - first.x);
          fly = vec3(first.y * 5.0 + 1.1, 1.4 + 2.6 * dice.y, 2.0 * dice.z) * uEm;
        }
        float slow = (1.0 - exp(-1.5 * t)) / 1.5;
        vec3 axis = normalize(dice.yzx - 0.5 + vec3(0.0, 0.0, 1e-3));
        float spin = t * mix(9.0, 4.0, pivot.z) * (0.5 + dice.w) + open * (dice.x - 0.5) * 0.055;
        vec3 p = position; if (plug) p *= 1.0 - smoothstep(0.18, 0.5, t); else p.xy *= 1.0 - 0.05 * min(open, 1.0);
        /* Flat until it comes loose: from the side the page would already show how thick the letters are. */
        p.z *= 0.03 + 0.97 * smoothstep(0.0, 0.14, t) + 0.12 * min(open, 1.0);
        p = turned(p, axis, spin);
        p += vec3(pivot.x, -pivot.y, 0.0) + vec3(out2 * uEm, open * uEm * 0.03 * dice.z) + fly * slow - vec3(0.0, 0.5 * uFall * t * t, 0.0);
        vNormal = turned(normal, axis, spin);
        vTint = tint; vFace = face; vHot = hot;
        /* How far it has left the page: only then does the light treat it as a solid thing. */
        vAway = smoothstep(0.0, 0.10, t);
        vSolid = max(vAway, smoothstep(0.02, 0.2, open));
        gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
      }`,
    fragmentShader: /* glsl */ `
      varying vec3 vTint, vNormal; varying float vFace, vAway, vHot, vSolid; uniform vec3 uLight;
      void main() {
        vec3 n = normalize(vNormal);
        /* 1 for a face that looks straight at the reader, so nothing changes as it comes loose. */
        float lit = 0.42 + 0.58 * clamp(dot(n, uLight) / uLight.z, 0.0, 1.25);
        float glint = pow(max(dot(reflect(-uLight, n), vec3(0.0, 0.0, 1.0)), 0.0), 24.0) * 0.5 * vAway * step(vFace, 0.5);
        vec3 side = vTint * vec3(0.30, 0.38, 0.62);
        vec3 base = vFace < 0.5 ? vTint : vFace < 1.5 ? side * (0.75 + 0.5 * lit) : vTint * vec3(0.5, 0.58, 0.8);
        vec3 color = mix(vTint, base, vSolid) * mix(1.0, lit, vAway) + glint;
        color = mix(color, vec3(1.0, 0.36, 0.03), min(1.0, vHot * 1.25)) + vec3(0.9, 0.5, 0.2) * vHot * vHot * 0.6;
        gl_FragColor = vec4(color, 1.0);
        #include <colorspace_fragment>
      }`,
  });
