import { Color, MeshBasicMaterial, MeshDepthMaterial, MeshPhysicalMaterial, ShaderMaterial, Vector2, Vector3, type IUniform } from "three";
import type { FoxLook } from "./look";
import { BEND, BRIM, COLLAR, EAR_WIDEST, EYE } from "./shapes";

const GLASS = "#05080e";
const SCAN_EYE = "uScanEye";

/** What the eyes and the light lines are doing. */
export type FaceUniforms = {
  /** How far each upper lid is raised, and how far each brow. x is the eye on the left of the screen. */
  uLids: IUniform<Vector2>;
  uBrows: IUniform<Vector2>;
  uGaze: IUniform<Vector2>;
  uPupil: IUniform<number>;
  /** 0 a level mouth, 1 a knowing half-smile. */
  uSmirk: IUniform<number>;
  /** 1 pulls the corner of the mouth up into the cheek, on the side of the far eye, where the lens is not. The shape itself, not only the line. */
  uGrin: IUniform<number>;
  uScan: IUniform<number>;
  uTime: IUniform<number>;
  /** How far the light has climbed through the lines: 0 the tip of the tail, 1 the ears. */
  uCharge: IUniform<number>;
  /** How awake the lines are at rest. */
  uGlowing: IUniform<number>;
  /** The smart lens: how lit its display is, and how far its rings have turned. */
  uDisplay: IUniform<number>;
  uDial: IUniform<number>;
  /** Where the scan's light falls on the fox from, in view space, and how strong it is. */
  uSpillAt: IUniform<Vector3>;
  uSpill: IUniform<number>;
  /** The colour of a scan: in the eyes, along the lines, and where it falls on the shell. */
  uScanEye: IUniform<Vector3>;
  uScanLine: IUniform<Vector3>;
  uScanSpill: IUniform<Vector3>;
  /** How far the back is curled, and how far the coat's hem is thrown out. */
  uBend: IUniform<number>;
  uFlare: IUniform<number>;
  /** 1 while the hat is off: nothing shades the top of the head. */
  uBare: IUniform<number>;
};

export const faceUniforms = (): FaceUniforms => ({
  uLids: { value: new Vector2(1, 1) },
  uBrows: { value: new Vector2() },
  uGaze: { value: new Vector2() },
  uPupil: { value: 0.03 },
  uSmirk: { value: 0.6 },
  uGrin: { value: 0 },
  uScan: { value: 0 },
  uTime: { value: 0 },
  uCharge: { value: 0 },
  uGlowing: { value: 0 },
  uDisplay: { value: 0.4 },
  uDial: { value: 0 },
  uSpillAt: { value: new Vector3() },
  uSpill: { value: 0 },
  uScanEye: { value: new Vector3(0.035, 0.3, 1) },
  uScanLine: { value: new Vector3(0.16, 0.5, 1) },
  uScanSpill: { value: new Vector3(0.1, 0.36, 1) },
  uBend: { value: 0 },
  uFlare: { value: 0 },
  uBare: { value: 0 },
});

/** How far below the glass the eyes sit. */
export const EYE_DEPTH = 0.03;

/** Half the width and height of the smart lens. */
export const LENS = { a: 0.37, b: 0.235 };

type Part = "head" | "jaw" | "body" | "hips" | "thigh" | "shin" | "paw" | "ear" | "hat" | "coat" | "collar" | "sleeve" | "plate";

/** How bright a light line is at `s` along its run: a slow breath, a pulse that travels now and then, and the charge. */
export const LINE_POWER = /* glsl */ `
uniform float uCharge, uGlowing;
uniform vec3 uLine, uScanLine;
float linePower(float s) {
  float breath = 0.58 + 0.16 * sin(uTime * 1.15 - s * 4.0);
  float trip = (mod(uTime, 6.5) / 1.9 - 0.15 - s) / 0.075;
  float pulse = 0.75 * exp(-trip * trip);
  float front = smoothstep(s - 0.03, s + 0.03, uCharge);
  float ahead = (uCharge - s) / 0.05;
  float spark = exp(-ahead * ahead) * step(0.001, uCharge) * step(uCharge, 1.08);
  return mix((breath + pulse) * uGlowing, 1.25, front) + spark * 0.8;
}
vec3 lineColor(float s) {
  float front = smoothstep(s - 0.03, s + 0.03, uCharge);
  return mix(uLine, uScanLine, front * 0.8);
}
`;

// Seams, inlays, light lines and the face are drawn from formulas in the part's own space, not from textures or
// extra geometry, so their edges stay sharp however close the fox gets.
const COMMON = /* glsl */ `
varying vec3 vPart;
varying float vAo;
uniform vec3 uPale, uDark, uInner, uGlass, uBounce, uIris, uMetal, uLining, uBand;
uniform vec2 uLids, uBrows, uGaze;
uniform vec3 uSpillAt, uScanSpill, uScanEye;
uniform float uSpill, uBare;
uniform float uPupil, uSmirk, uGrin, uScan, uTime;
${LINE_POWER}

float gGroove = 0.0;
float gGlass = 0.0;
float gMetal = 0.0;
float gSoft = 0.0;
float gChannel = 0.0;
vec3 gLight = vec3(0.0);

/* atan(0, 0) has no answer. */
float angle(vec2 v) { return dot(v, v) > 0.0 ? atan(v.y, v.x) : 0.0; }
float aa(float d, float w) { float f = fwidth(d) + 1e-5; return 1.0 - smoothstep(w - f, w + f, d); }
float segment(vec2 p, vec2 a, vec2 b) { vec2 q = p - a, r = b - a; return length(q - r * clamp(dot(q, r) / dot(r, r), 0.0, 1.0)); }
void groove(float d, float w, float on) { gGroove = max(gGroove, on * aa(abs(d), w)); }
/* A dark cut or slot. */
void carve(float on) { gChannel = max(gChannel, on); }
/* A thin light set in a dark channel, so it reads on any colour. */
void line(float d, float w, float s, float on) {
  d = abs(d);
  carve(on * aa(d, w * 2.1));
  gLight += lineColor(s) * linePower(s) * on * aa(d, w);
}

/* A narrow almond, pointed at both ends. a: half its length. */
float almond(vec2 q, float a, float up, float down) {
  float b = q.y > 0.0 ? up : down;
  float r = (a * a + b * b) / (2.0 * b);
  return length(vec2(q.x, abs(q.y) + r - b)) - r;
}
/* The eyes slant up and out. */
vec2 slanted(vec2 p, float side) {
  float o = p.x * side;
  return vec2(o * 0.927 + p.y * 0.375, p.y * 0.927 - o * 0.375);
}
/* The dark surround of one eye: drawn out behind it, and to a point beside the nose. */
float socket(vec2 q) {
  float d = almond(q - vec2(0.02, 0.0), 0.35, 0.158, 0.17);
  float tail = segment(q, vec2(0.2, 0.03), vec2(0.36, 0.05)) - 0.05 * (1.0 - smoothstep(0.2, 0.40, q.x));
  return min(d, tail);
}

/* One eye, on the inside of the glass. p is centred on the eye, side is -1 or 1. */
vec3 eye(vec2 p, float open, float brow, float side) {
  vec2 q = slanted(p, side);
  float rim = almond(q, 0.285, 0.112, 0.138);
  float px = fwidth(rim) + 0.002;
  float shape = 1.0 - smoothstep(-px, px, rim);

  /* The upper lid is a shutter set across the slant of the eye; a raised brow lifts its inner end. */
  float top = mix(-0.15, 0.125, open) + q.x * mix(0.17, 0.0, brow) * min(open * 1.6, 1.0) + 0.02 * brow;
  float cut = q.y - top;
  float cw = fwidth(cut) + 0.002;
  float lid = smoothstep(-cw, cw, cut);

  vec3 hue = mix(uIris, ${SCAN_EYE}, uScan);
  vec2 at = p - uGaze * 0.75;
  float r = length(at * vec2(0.9, 1.0)) / 0.23;
  vec3 pale = mix(hue, vec3(1.0), 0.42);
  vec3 iris = mix(pale, hue, smoothstep(0.12, 0.62, r));
  iris = mix(iris, hue * hue * 0.42, smoothstep(0.62, 1.2, r));
  /* A machine's iris: fine blades, and one bright ring. */
  float a = angle(at);
  iris *= 0.93 + 0.07 * sin(a * 36.0);
  iris += pale * 0.35 * aa(abs(r - 0.74), 0.028);
  iris = mix(iris, pale, uScan * 0.15);

  /* A slit: two arcs meeting in a point above and below. */
  float slit = length(vec2(abs(at.x) + 0.12, at.y * 0.72)) - (0.12 + uPupil * 0.5);
  float sw = fwidth(slit) + 0.002;
  vec3 c = mix(iris, vec3(0.004, 0.006, 0.016), 1.0 - smoothstep(-sw, sw, slit));
  /* The lid shades the top of the eye. */
  c *= 0.42 + 0.58 * smoothstep(0.0, 0.06, -cut);
  float lit = smoothstep(0.2, 0.5, open);
  c = mix(c, vec3(1.0), lit * (1.0 - smoothstep(0.020, 0.025, length(at - vec2(-0.062, 0.030)))));
  float sweep = abs(p.y - (0.5 - fract(uTime * 1.6)) * 0.3);
  c += uScan * vec3(0.7, 0.85, 1.0) * 0.7 * (1.0 - smoothstep(0.0, 0.016, sweep));

  /* The shutter itself: dark metal with a bright lower edge. */
  vec3 plate = mix(vec3(0.030, 0.036, 0.048), vec3(0.075, 0.086, 0.110), smoothstep(0.12, 0.0, cut));
  plate += (hue * 0.4 + 0.06) * aa(abs(cut - 0.008), 0.006);
  c = mix(c, plate, lid);
  /* Shut: the two lids meet in one glowing curve, so a blink or a wink never looks like a dead screen. */
  float shut = 1.0 - smoothstep(0.04, 0.2, open);
  float seam = abs(q.y + 0.055 - 0.75 * q.x * q.x);
  c = mix(c, plate, shut);
  c += shut * (hue * 1.3 + 0.12) * aa(max(seam, abs(q.x) - 0.2), 0.011);
  return c * shape;
}
`;

const PARTS: Record<Part, string> = {
  head: /* glsl */ `
    float front = step(0.05, vPart.z);
    float ax = abs(vPart.x), y = vPart.y, z = vPart.z;
    float sideOf = vPart.x < 0.0 ? -1.0 : 1.0;
    vec2 q = slanted(vPart.xy - vec2(sideOf * ${EYE.x}, ${EYE.y}), sideOf);
    float v = socket(q);
    float onFace = front * step(z, 1.05);
    gGlass = onFace * aa(v, 0.0);
    groove(v - 0.006, 0.0075, onFace);

    /* The pale mask: under the eyes, along the lower muzzle, out over the cheeks. */
    float muzzle = -0.13 - 0.155 * (z - 0.5);
    float cheek = -0.13 + 0.17 * smoothstep(0.38, 0.72, ax) - 0.30 * smoothstep(0.74, 1.16, ax);
    float edge = y - mix(cheek, muzzle, smoothstep(0.5, 0.86, z));
    edge = max(edge, (-0.10 - 0.4 * smoothstep(-0.25, -0.5, y) - z) * 0.8);
    diffuseColor.rgb = mix(diffuseColor.rgb, uPale, aa(edge, 0.0));
    groove(edge, 0.0075, 1.0);
    /* The end of the muzzle is its own part. */
    float cap = z - 1.30 - 0.25 * (y + 0.3);
    groove(cap, 0.0075, 1.0);
    /* One clean seam up the bridge, splitting round the brow. */
    groove(ax - 0.10 - 0.10 * smoothstep(0.95, 0.35, z), 0.0065, front * step(0.0, edge) * step(z, 1.26));
    /* The top of the head, under the hat: a dark band where the hat sits, a pale blaze, and one line of light round it. */
    float dome = length(vec2(vPart.x, (z + 0.02) * 0.9)) - 0.47, above = step(0.5, y);
    diffuseColor.rgb = mix(diffuseColor.rgb, uPale, above * aa(dome, 0.0));
    groove(dome, 0.0075, above);
    line(dome + 0.055, 0.0085, 0.72, above);
    groove(ax - 0.13 - 0.1 * smoothstep(0.3, -0.5, z), 0.0065, above * step(dome, -0.1));
    /* Behind the cheek: the shell's back half. */
    groove(z + 0.34, 0.0075, 1.0);

    /* The line between the lips, seen from the side. On one side it runs up into the cheek. */
    float run = 1.05 - z + 1.15 * max(ax - 0.2, 0.0), stop_ = vPart.x > 0.0 ? 0.56 : 0.34 + 0.24 * uGrin;
    float along = clamp(run / 0.56, 0.0, 1.0);
    float rise = 0.03 + 0.20 * (vPart.x > 0.0 ? uSmirk : uGrin);
    float lipY = -0.315 - 0.05 * (max(z, 0.5) - 0.5) + rise * along * along;
    float slope = 2.0 * rise * along / 0.56;
    float lip = length(vec2((y - lipY) / sqrt(1.0 + slope * slope), max(run - stop_, 0.0)));
    /* The corner presses into the cheek. */
    float ends = min(stop_ / 0.56, 1.0), corner = -0.315 + rise * ends * ends;
    if (vPart.x > 0.0 || uGrin > 0.3) lip = min(lip, segment(vec2(run, y), vec2(stop_ - 0.03, corner + 0.035), vec2(stop_ + 0.03, corner - 0.035)));
    carve(step(0.1, z) * aa(lip, 0.0155));
    /* Under the nose. */
    carve(aa(max(ax - 0.007, y + 0.24), 0.0) * step(1.4, z));
    diffuseColor.rgb = mix(diffuseColor.rgb, uGlass, gGlass);
  `,
  jaw: /* glsl */ `
    diffuseColor.rgb = uPale;
    groove(vPart.z - 1.18, 0.0065, 1.0);
    carve(aa(-0.335 - 0.05 * (vPart.z - 0.5) - vPart.y, 0.0));
  `,
  body: /* glsl */ `
    float ax = abs(vPart.x), y = vPart.y, z = vPart.z;
    /* Pale chest, in three plates. */
    float bib = max(ax - 0.10 - 0.24 * smoothstep(0.8, 1.7, y), 0.06 - z);
    diffuseColor.rgb = mix(diffuseColor.rgb, uPale, aa(bib, 0.0));
    groove(y - 1.24 - 0.5 * ax, 0.0075, step(0.1, z));
    groove(y - 1.52 - 0.5 * ax, 0.0075, step(0.1, z));
    /* Hip: one large joint, one seam along the thigh. */
    vec2 h = vec2(z, y) - vec2(-0.56, 0.62);
    float side = step(0.55, ax);
    float ring = length(h) - 0.155;
    gMetal = side * aa(abs(ring), 0.016);
    groove(length(h) - 0.185, 0.007, side);
    groove(length(h) - 0.07, 0.007, side);
    line(length(h) - 0.105, 0.0075, 0.36, side);
    groove(y - 0.40 + 0.30 * z, 0.0075, side * step(ring, 0.5) * step(0.05, ring));
    /* Dark feet. */
    float sock = max(y - 0.255 - 0.10 * z, -0.42 - z);
    diffuseColor.rgb = mix(diffuseColor.rgb, uDark, aa(sock, 0.0) * step(0.3, ax));
    groove(sock, 0.008, step(0.3, ax) * step(-0.40, z));
    /* A seam over the knuckles, like the front paws. */
    groove(z - 0.425 + 1.6 * (ax - 0.65) * (ax - 0.65), 0.0095, step(0.3, ax) * step(0.07, y) * step(y, 0.3));
  `,
  hips: /* glsl */ `
    float ax = abs(vPart.x), y = vPart.y, z = vPart.z;
    /* Pale chest, in three plates. */
    float bib = max(ax - 0.10 - 0.24 * smoothstep(0.8, 1.7, y), 0.06 - z);
    diffuseColor.rgb = mix(diffuseColor.rgb, uPale, aa(bib, 0.0));
    groove(y - 1.24 - 0.5 * ax, 0.0075, step(0.1, z));
    groove(y - 1.52 - 0.5 * ax, 0.0075, step(0.1, z));
    /* A belt line under the coat, and one seam down the middle. */
    groove(y - 0.70 + 0.55 * (z + 0.6), 0.0075, step(z, 0.05));
    groove(vPart.x, 0.007, step(y, 0.62));
  `,
  thigh: /* glsl */ `
    float y = vPart.y, z = vPart.z;
    /* The same joint as on the haunch it unfolds from. */
    vec2 h = vec2(z - 0.03, y + 0.05);
    float side = step(0.12, abs(vPart.x));
    float ring = length(h) - 0.135;
    gMetal = max(side * aa(abs(ring), 0.014), step(y, -0.525));
    groove(length(h) - 0.162, 0.007, side);
    groove(length(h) - 0.06, 0.007, side);
    line(length(h) - 0.092, 0.0075, 0.36, side);
    groove(y + 0.36 - 0.35 * z, 0.0075, 1.0);
    diffuseColor.rgb = mix(diffuseColor.rgb, uDark, aa(y + 0.36 - 0.35 * z, 0.0));
    groove(y + 0.515, 0.0065, 1.0);
  `,
  shin: /* glsl */ `
    diffuseColor.rgb = uDark;
    float ax = abs(vPart.x), y = vPart.y, z = vPart.z;
    /* The guard: a lighter plate let into the front, narrowing to the wrist with a pointed end. */
    float t = clamp((-0.09 - y) / 0.36, 0.0, 1.0);
    float guard = max(ax - mix(0.078, 0.050, t), max(y + 0.095 - 0.25 * ax, -0.445 + 0.45 * ax - y)) ;
    float front = step(0.10, z);
    diffuseColor.rgb = mix(diffuseColor.rgb, uMetal, 0.17 * front * aa(guard, 0.0));
    groove(guard, 0.0065, front);
    /* A strip of metal let into each side, and a rim at the wrist. */
    float strip = max(abs(z - 0.035) - 0.011, max(y + 0.15, -0.40 - y));
    float beside = step(0.06, ax) * (1.0 - step(0.10, z));
    gMetal = max(beside * aa(strip, 0.0), step(y, -0.474));
    groove(strip - 0.008, 0.005, beside);
    groove(y + 0.468, 0.0065, 1.0);
  `,
  paw: /* glsl */ `
    diffuseColor.rgb = uDark;
    /* A metal rim at the wrist, a plate over the back of the paw, and a seam over the knuckles. */
    gMetal = aa(-0.626 - vPart.y, 0.0);
    groove(vPart.y + 0.632, 0.007, 1.0);
    float above = step(-0.745, vPart.y);
    groove(vPart.z - 0.165 + 1.6 * vPart.x * vPart.x, 0.007, above * step(0.0, vPart.z));
    float back = max(abs(vPart.x) - 0.072, 0.0);
    diffuseColor.rgb = mix(diffuseColor.rgb, uMetal, 0.14 * above * aa(vPart.z - 0.165 + 1.6 * vPart.x * vPart.x, 0.0) * step(back, 0.0) * step(0.05, vPart.z) * step(vPart.y, -0.637));
    groove(abs(vPart.x) - 0.072, 0.0055, above * step(0.05, vPart.z) * step(vPart.z, 0.157) * step(vPart.y, -0.637));
    vec2 s = vec2(abs(vPart.x), vPart.z);
    float pad = min(length((s - vec2(0.0, 0.06)) / vec2(1.15, 0.85)) - 0.066, min(length(vPart.xz - vec2(0.0, 0.285)) - 0.040, length(s - vec2(0.093, 0.245)) - 0.036));
    diffuseColor.rgb = mix(diffuseColor.rgb, uInner, step(vPart.y, -0.77) * aa(pad, 0.0));
  `,
  ear: /* glsl */ `
    float hollow = length(vec3(abs(vPart.x) + 1.49, vPart.y - ${EAR_WIDEST}, abs(vPart.z - 0.24) * 1.8 + 0.9)) - 1.985;
    float inner = aa(hollow, 0.01);
    /* Dark tips, and a dark dish inside with a pale lining low down. */
    float tip = 1.26 + 0.35 * abs(vPart.x) - vPart.y;
    diffuseColor.rgb = mix(diffuseColor.rgb, uDark, aa(tip, 0.0));
    groove(tip, 0.0075, 1.0 - inner);
    diffuseColor.rgb = mix(diffuseColor.rgb, uInner, inner);
    float tuft = vPart.y - 1.26 + 2.0 * abs(vPart.x);
    diffuseColor.rgb = mix(diffuseColor.rgb, uPale, inner * aa(tuft, 0.0));
    groove(tuft, 0.007, inner);
    groove(tuft + 0.26, 0.006, inner);
    groove(hollow - 0.014, 0.009, 1.0);
    /* The antenna: one line of light up the middle of the dish. */
    float up = clamp((vPart.y - 0.65) / 1.0, 0.0, 1.0);
    line(max(abs(vPart.x), max(1.31 - vPart.y, vPart.y - 1.58)), 0.011, 0.82 + 0.18 * up, inner);
  `,
  hat: /* glsl */ `
    gSoft = 0.8;
    float r = length(vec2(vPart.x, vPart.z / 1.12));
    float rise = vPart.y - ${BRIM};
    float onCrown = step(r, 0.70);
    float ribbon = onCrown * step(rise, 0.19);
    diffuseColor.rgb = mix(diffuseColor.rgb, uBand, ribbon);
    gSoft = 0.8 - 0.5 * ribbon;
    float round_ = 0.5 + 0.5 * vPart.z / 0.8;
    line(rise - 0.20, 0.0095, 0.72 + 0.05 * round_, onCrown * step(rise, 0.5));
    /* Welded panel seams instead of stitching. */
    groove(vPart.x, 0.006, onCrown * step(0.21, rise));
    float edge = length(vec2(vPart.x / 1.18, (vPart.z - 0.02) / 1.17)) - 0.90;
    groove(edge * 1.25, 0.006, step(0.74, r));
  `,
  coat: /* glsl */ `
    gSoft = 0.5;
    float ax = abs(vPart.x), y = vPart.y, z = vPart.z;
    float opening = ax - 0.03 - 0.3 * smoothstep(0.92, 1.72, y);
    float hem = 0.56 + 0.34 * smoothstep(-0.75, 0.1, z) - 0.06 * smoothstep(0.1, 0.5, z);
    /* Up the front edge, and one long line from the hem over the hip to the shoulder. */
    float t = clamp((y - 0.5) / 1.4, 0.0, 1.0);
    line(opening - 0.045, 0.0085, 0.42 + 0.22 * t, step(0.12, z) * step(0.90, y));
    float flank = z + 0.10 + 0.55 * (y - 1.2) - 0.25 * (y - 1.2) * (y - 1.2);
    line(flank, 0.0085, 0.38 + 0.22 * t, step(0.15, ax));
    /* Darker technical panel behind it. */
    diffuseColor.rgb *= 1.0 - 0.22 * aa(flank, 0.0) * step(0.02, ax);
    groove(y - hem - 0.075, 0.0065, step(0.02, opening));
    groove(vPart.x, 0.007, step(z, 0.0));
    groove(y - 1.50 + 0.25 * z, 0.0065, step(flank, 0.0));
  `,
  collar: /* glsl */ `
    gSoft = 0.5;
    vec2 p = vec2(abs(vPart.x), vPart.z - ${COLLAR.z});
    float r = length(p), around = atan(p.x, p.y);
    float inside = aa(r - (${COLLAR.radius} + ${COLLAR.lean} * (vPart.y - ${COLLAR.y})) + 0.008, 0.0);
    diffuseColor.rgb = mix(diffuseColor.rgb, uLining, inside);
    float top = 2.26 + 0.26 * smoothstep(1.8, 0.8, around);
    line(top - vPart.y - 0.075, 0.0085, 0.68 - 0.06 * around / 3.14, 1.0 - inside);
    groove(top - vPart.y - 0.03, 0.006, inside);
  `,
  sleeve: /* glsl */ `
    gSoft = 0.5;
    groove(vPart.z + 0.03, 0.0065, step(-0.30, vPart.y));
    line(vPart.y + 0.40, 0.0085, 0.5, 1.0);
  `,
  plate: /* glsl */ `
    /* x runs across the plate, y from its root to its tip. */
    float y = vPart.y;
    diffuseColor.rgb *= vTone;
    groove(abs(vPart.x) - 0.36 * (1.0 - y * 0.55), 0.010, step(0.25, y) * step(y, 0.80));
    line(max(abs(vPart.x), max(0.50 - y, y - 0.86) * 1.2), 0.014, vFlow, vLit);
  `,
};

const SURFACE: Partial<Record<Part, [roughness: number, clearcoat: number]>> = {
  hat: [0.72, 0.06],
  coat: [0.55, 0.14],
  collar: [0.55, 0.14],
  sleeve: [0.55, 0.14],
  shin: [0.4, 0.35],
  paw: [0.4, 0.35],
};

/** Curls whatever spans the hips. The same turn as `Rig.bend` gives everything above them. */
function bendVertices(shader: { vertexShader: string }, hem = false) {
  const v = (p: readonly number[]) => `vec2(${p.map((n) => n.toFixed(3)).join(", ")})`;
  shader.vertexShader = shader.vertexShader
    .replace(
      "#include <common>",
      /* glsl */ `#include <common>
      uniform float uBend, uFlare;
      vec2 curled(vec2 p, vec2 at) {
        float a = uBend * smoothstep(${BEND.start.toFixed(2)}, ${BEND.end.toFixed(2)}, dot(at - ${v(BEND.from)}, ${v(BEND.along)}));
        float c = cos(a), s = sin(a);
        return vec2(p.x * c - p.y * s, p.x * s + p.y * c);
      }`,
    )
    .replace("#include <beginnormal_vertex>", "#include <beginnormal_vertex>\nobjectNormal.yz = curled(objectNormal.yz, position.yz);")
    .replace(
      "#include <begin_vertex>",
      `#include <begin_vertex>
      ${hem ? "transformed += normal * uFlare * (1.0 - smoothstep(0.55, 1.05, position.y)) * (0.75 + 0.25 * sin(position.x * 9.0 + position.z * 7.0));" : ""}
      transformed.yz = curled(transformed.yz - ${v(BEND.pivot)}, position.yz) + ${v(BEND.pivot)};`,
    );
}

/** Pulls one corner of the mouth up and out, and pushes the cheek above it into a bulge. The upper lip and the jaw move as one. */
function grinVertices(shader: { vertexShader: string }) {
  shader.vertexShader = shader.vertexShader
    .replace(
      "#include <common>",
      /* glsl */ `#include <common>
      uniform float uGrin;
      vec3 grinned(vec3 p) {
        float side = smoothstep(0.02, 0.17, -p.x), along = (1.0 - smoothstep(0.86, 1.42, p.z)) * smoothstep(0.3, 0.66, p.z);
        float lip = (p.y + 0.335) / 0.15, cheek = length(vec3(p.x + 0.36, p.y + 0.12, p.z - 0.72) / vec3(0.2, 0.13, 0.26));
        float pull = side * along * exp(-lip * lip), bulge = exp(-cheek * cheek * 1.6) * step(p.x, 0.0);
        return p + uGrin * (pull * vec3(-0.05, 0.125, -0.03) + bulge * vec3(-0.05, 0.03, 0.045));
      }`,
    )
    .replace(
      "#include <beginnormal_vertex>",
      /* glsl */ `#include <beginnormal_vertex>
      if (uGrin > 0.001) {
        vec3 t = normalize(abs(objectNormal.y) < 0.9 ? cross(objectNormal, vec3(0.0, 1.0, 0.0)) : cross(objectNormal, vec3(1.0, 0.0, 0.0))), b = cross(objectNormal, t);
        vec3 at = grinned(position);
        objectNormal = normalize(cross(grinned(position + t * 0.01) - at, grinned(position + b * 0.01) - at));
      }`,
    )
    .replace("#include <begin_vertex>", "#include <begin_vertex>\n      transformed = grinned(transformed);");
}

/** What the bending parts cast their shadow with. */
export function bentDepth(face: FaceUniforms) {
  const material = new MeshDepthMaterial();
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, { uBend: face.uBend, uFlare: face.uFlare });
    bendVertices(shader);
  };
  return material;
}

/** A satin shell with drawn seams. The face's uniforms are shared by every part, so its light runs through all of them. */
function shellMaterial(part: Part, face: FaceUniforms, tints: Tints) {
  const [roughness, clearcoat] = SURFACE[part] ?? [0.42, 0.42];
  const material = new MeshPhysicalMaterial({ roughness, clearcoat, clearcoatRoughness: 0.24 });
  const tail = part === "plate";
  material.customProgramCacheKey = () => `fox-${part}`;
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, face, {
      uPale: tints.pale,
      uDark: tints.dark,
      uInner: tints.inner,
      uGlass: { value: new Color(GLASS) },
      uBounce: tints.bounce,
      uIris: tints.iris,
      uMetal: tints.metal,
      uLining: tints.lining,
      uBand: tints.band,
      uLine: tints.line,
    });
    // For the tail: where along the power-up each plate is, whether it carries a light, and its shade.
    const extra = tail ? "varying float vFlow;\nvarying float vLit;\nvarying float vTone;\n" : "";
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", `#include <common>\nattribute float ao;\n${tail ? "attribute vec3 plate;\n" : ""}varying vec3 vPart;\nvarying float vAo;\n${extra}`)
      .replace(
        "#include <begin_vertex>",
        `#include <begin_vertex>\nvPart = position;\nvAo = ao;${tail ? "\nvFlow = plate.x;\nvLit = plate.y;\nvTone = plate.z;" : ""}`,
      );
    if (part === "head" || part === "jaw") grinVertices(shader);
    if (part === "body" || part === "hips" || part === "coat") bendVertices(shader, part === "coat");
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", `#include <common>\n${extra}${COMMON}`)
      .replace(
        "#include <color_fragment>",
        /* glsl */ `#include <color_fragment>
        ${PARTS[part]}
        diffuseColor.rgb = mix(diffuseColor.rgb, uMetal, gMetal);
        diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.012, 0.014, 0.020), gChannel * (1.0 - gGlass));
        diffuseColor.rgb *= mix(vec3(1.0), vec3(0.20, 0.22, 0.28), gGroove * (1.0 - gGlass));`,
      )
      .replace("#include <roughnessmap_fragment>", "float roughnessFactor = mix(mix(roughness, 0.34, gMetal), 0.08, gGlass);")
      .replace("#include <metalnessmap_fragment>", "float metalnessFactor = gMetal * 0.8;")
      .replace("#include <emissivemap_fragment>", "#include <emissivemap_fragment>\ntotalEmissiveRadiance += gLight * (1.0 - gGlass);")
      .replace(
        "#include <normal_fragment_maps>",
        /* glsl */ `#include <normal_fragment_maps>
        {
          /* Let the grooves catch light on their edges. */
          float h = -0.004 * (1.0 - gGlass) * max(gGroove, gChannel * 0.8) * clamp(0.006 / (length(fwidth(vPart)) + 1e-5), 0.0, 1.0);
          vec3 px = dFdx(-vViewPosition), py = dFdy(-vViewPosition);
          vec3 r1 = cross(py, normal), r2 = cross(normal, px);
          float det = dot(px, r1);
          vec3 bend = sign(det) * (dFdx(h) * r1 + dFdy(h) * r2);
          normal = normalize(abs(det) * normal - bend);
        }`,
      )
      .replace("#include <clearcoat_normal_fragment_begin>", "vec3 clearcoatNormal = nonPerturbedNormal;")
      .replace(
        "#include <aomap_fragment>",
        /* glsl */ `#include <aomap_fragment>
        {
          float clear = ${part === "head" ? "mix(vAo, max(vAo, 0.92), uBare * smoothstep(0.0, 0.36, vPart.y))" : "vAo"};
          float open = mix(0.30, 1.0, clear);
          vec3 bounce = mix(uBounce, vec3(1.0), clear);
          reflectedLight.indirectDiffuse *= open * bounce;
          reflectedLight.indirectSpecular *= mix(0.25, 1.0, clear);
          reflectedLight.directDiffuse *= mix(0.72, 1.0, clear);
          /* Keep reflections off the eyes. */
          reflectedLight.indirectSpecular = mix(reflectedLight.indirectSpecular, min(reflectedLight.indirectSpecular, vec3(0.05)), gGlass);
          clearcoatSpecularIndirect = mix(clearcoatSpecularIndirect, min(clearcoatSpecularIndirect, vec3(0.13)), gGlass);
          reflectedLight.directSpecular *= 1.0 - gGlass * uScan;
          clearcoatSpecularDirect *= 1.0 - gGlass * uScan;
          /* Cloth: a soft bright edge where it turns away from the eye. */
          float turned = pow(1.0 - clamp(dot(normal, normalize(vViewPosition)), 0.0, 1.0), 3.0);
          reflectedLight.indirectDiffuse += (diffuseColor.rgb + 0.02) * gSoft * turned * 1.1 * vAo;
          /* Spill from the scan. Diffuse only: a real light here would leave hard specks in the glaze. */
          vec3 toGlow = uSpillAt + vViewPosition;
          float far = max(length(toGlow), 0.001);
          reflectedLight.directDiffuse += diffuseColor.rgb * uScanSpill * uSpill
            * max(dot(normal, toGlow / far), 0.0) / (1.0 + far * far * 0.45);
        }`,
      );
    if (part === "head") {
      shader.fragmentShader = shader.fragmentShader.replace(
        "totalEmissiveRadiance += gLight * (1.0 - gGlass);",
        /* glsl */ `totalEmissiveRadiance += gLight * (1.0 - gGlass);
        if (gGlass > 0.0) {
          /* Step from the glass down to the eye layer along the line of sight, so the eyes have real depth. */
          vec3 look = normalize(vLook);
          vec2 p = vPart.xy + look.xy / max(-look.z, 0.45) * ${EYE_DEPTH};
          vec2 c = vec2(${EYE.x}, ${EYE.y});
          vec3 light = vPart.x < 0.0 ? eye(p - vec2(-c.x, c.y), uLids.x, uBrows.x, -1.0) : eye(p - c, uLids.y, uBrows.y, 1.0);
          totalEmissiveRadiance += light * gGlass;
        }`,
      );
      shader.vertexShader = shader.vertexShader
        .replace("varying vec3 vPart;", "varying vec3 vPart;\nvarying vec3 vLook;")
        .replace("vPart = position;", "vPart = position;\nvLook = position - (inverse(modelViewMatrix) * vec4(0.0, 0.0, 0.0, 1.0)).xyz;");
      shader.fragmentShader = shader.fragmentShader.replace("varying vec3 vPart;", "varying vec3 vPart;\nvarying vec3 vLook;");
    }
  };
  return material;
}

/** The smart lens: clear dark-edged glass with a fine moving display. Its plane is about 1 unit across. */
function lensMaterial(face: FaceUniforms, tints: Tints) {
  return new ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: 2,
    uniforms: { ...face, uLine: tints.line },
    vertexShader: "attribute float rim; varying vec2 p; varying float vRim; void main() { p = position.xy; vRim = rim; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
    fragmentShader: /* glsl */ `
      varying vec2 p; varying float vRim; uniform float uTime, uDisplay, uDial; uniform vec2 uGaze;
      const vec2 WIDE = vec2(${(0.31 / LENS.a).toFixed(4)}, ${(0.31 / LENS.b).toFixed(4)});
      ${LINE_POWER}
      /* atan(0, 0) has no answer. */
      float angle(vec2 v) { return dot(v, v) > 0.0 ? atan(v.y, v.x) : 0.0; }
      float ink(float d, float w) { float f = fwidth(d) + 1e-5; return 1.0 - smoothstep(w - f, w + f, d); }
      void main() {
        vec2 o = p * WIDE;
        float r = length(o), a = angle(o);
        /* A ring of ticks that turns with the focus, and an arc that travels round it. */
        float turn = a + uDial;
        float tick = ink(abs(fract(turn * 36.0 / 6.28318) - 0.5) / 36.0 * 6.28318 * r, 0.0036) * ink(abs(r - 0.262), 0.013);
        float major = ink(abs(fract(turn * 4.0 / 6.28318) - 0.5) / 4.0 * 6.28318 * r, 0.0055) * ink(abs(r - 0.254), 0.022);
        float sweep = mod(a - uTime * 0.7 - uDial * 2.0, 6.28318) / 6.28318;
        float arc = ink(abs(r - 0.286), 0.0055) * smoothstep(0.62, 0.98, sweep);
        /* Four corners that close in on whatever it is looking at. */
        vec2 g = abs(p - uGaze * 0.75) - mix(vec2(0.17, 0.125), vec2(0.115, 0.09), uDisplay);
        float corner = max(ink(abs(g.x), 0.0042) * step(-0.045, g.y) * step(g.y, 0.0042), ink(abs(g.y), 0.0042) * step(-0.045, g.x) * step(g.x, 0.0042));
        /* A row of bars at the edge, like a level meter. */
        float n = floor((p.y + 0.09) / 0.03);
        float bar = step(0.0, n) * step(n, 5.0) * ink(abs(fract((p.y + 0.09) / 0.03) - 0.5) * 0.03, 0.0052)
          * step(0.255, p.x) * step(p.x, 0.262 + 0.030 * (0.5 + 0.5 * sin(uTime * (1.7 + n * 0.6) + n * 2.0)));
        float hud = clamp(tick * 0.55 + major + arc + corner + bar, 0.0, 1.0) * (0.35 + 0.75 * uDisplay);
        /* No frame: the cut edge of the glass carries the light. */
        float e = 1.0 - vRim, ew = fwidth(e) + 1e-5;
        float cut = 1.0 - smoothstep(0.022 - ew, 0.022 + ew, e);
        hud = max(hud, cut * (0.7 + 0.35 * linePower(0.96)));
        float edge = 0.10 + 0.26 * smoothstep(0.55, 1.0, vRim);
        /* One soft reflection across the top, so it reads as glass. */
        float shine = smoothstep(0.012, 0.0, abs(p.x * 0.7 + p.y - 0.12) - 0.03) * 0.10 * smoothstep(1.0, 0.9, vRim);
        vec3 light = mix(lineColor(0.96), vec3(0.75, 0.88, 1.0), 0.35);
        float alpha = max(max(hud, edge), shine);
        gl_FragColor = vec4(mix(mix(vec3(0.01, 0.02, 0.05), vec3(1.0), step(edge, shine)), light, hud), alpha);
        #include <colorspace_fragment>
      }`,
  });
}

type Tints = Record<"pale" | "dark" | "inner" | "bounce" | "iris" | "metal" | "lining" | "band" | "line", IUniform<Color>>;

/** Everything the fox is made of. `paint` changes its colours at any time without rebuilding anything. */
export function foxMaterials(face: FaceUniforms) {
  const tint = () => ({ value: new Color() });
  const tints: Tints = { pale: tint(), dark: tint(), inner: tint(), bounce: tint(), iris: tint(), metal: tint(), lining: tint(), band: tint(), line: tint() };
  const shell = (part: Part) => shellMaterial(part, face, tints);
  const shells = { head: shell("head"), jaw: shell("jaw"), body: shell("body"), hips: shell("hips"), thigh: shell("thigh"), shin: shell("shin"), paw: shell("paw"), ear: shell("ear"), plate: shell("plate") };
  const cloth = { coat: shell("coat"), collar: shell("collar"), sleeve: shell("sleeve") };
  const hat = shell("hat");
  const joint = new MeshPhysicalMaterial({ roughness: 0.55, clearcoat: 0.2, clearcoatRoughness: 0.4 });
  const nose = new MeshPhysicalMaterial({ roughness: 0.3, clearcoat: 0.8, clearcoatRoughness: 0.12 });
  /** Brushed metal, and the dark glass of the gadgets. */
  const metal = new MeshPhysicalMaterial({ roughness: 0.36, metalness: 0.85 });
  const module = new MeshPhysicalMaterial({ color: "#12151d", roughness: 0.24, clearcoat: 1, clearcoatRoughness: 0.08 });
  const light = new MeshBasicMaterial({ toneMapped: false });
  const tuft = new MeshPhysicalMaterial({ roughness: 0.42, clearcoat: 0.42, clearcoatRoughness: 0.24 });
  const flap = new MeshPhysicalMaterial({ roughness: 0.72, clearcoat: 0.06 });
  const lens = lensMaterial(face, tints);
  return {
    materials: { ...shells, ...cloth, hat, joint, nose, metal, module, light, lens, tuft, flap },
    paint(look: FoxLook) {
      Object.values(shells).forEach((m) => m.color.set(look.shell));
      // The tail's plates carry their own colours.
      shells.plate.color.set("#ffffff");
      Object.values(cloth).forEach((m) => m.color.set(look.coat));
      hat.color.set(look.hat);
      flap.color.set(look.hat).multiplyScalar(0.8);
      tuft.color.set(look.pale);
      joint.color.set(look.joint);
      nose.color.set(look.nose);
      metal.color.set(look.metal);
      tints.pale.value.set(look.pale);
      tints.dark.value.set(look.dark);
      tints.inner.value.set(look.innerEar);
      tints.iris.value.set(look.iris);
      tints.metal.value.set(look.metal);
      tints.lining.value.set(look.lining);
      tints.band.value.set(look.band);
      tints.line.value.set(look.line);
      tints.bounce.value.setRGB(...look.bounce);
    },
  };
}
