import { BufferAttribute, BufferGeometry, Mesh, ShaderMaterial } from "three";
import { PURPLE } from "./blade";
import { SLIDE } from "./beats";
import type { Trace } from "./flight";

const EACH = 13, LIFE = 0.26;

/** The burning line of each cut, and a few tiny sparks that the blade throws along it. Worked out from the clock, like everything else that flies. */
export class Sparks {
  readonly mesh: Mesh<BufferGeometry, ShaderMaterial>;
  /** The cuts themselves, burning in the air between the letters too. */
  readonly lines: Mesh<BufferGeometry, ShaderMaterial>;
  constructor() {
    this.mesh = new Mesh(
      new BufferGeometry(),
      new ShaderMaterial({
        transparent: true,
        depthTest: false,
        depthWrite: false,
        uniforms: { uT: { value: 0 }, uFall: { value: 2000 }, uEm: { value: 100 } },
        vertexShader: /* glsl */ `
          attribute vec3 from; attribute vec2 corner; uniform float uT, uFall, uEm; varying float vOld; varying vec2 vCorner;
          void main() {
            float age = uT - position.z, old = age / ${LIFE.toFixed(2)};
            /* Quick at first, held back by the air, and then falling. */
            float gone = (1.0 - exp(-age * 9.0)) / 9.0;
            vec2 fast = from.xy * uEm, now = fast * exp(-age * 9.0) - vec2(0.0, uFall * age), dir = normalize(now);
            vec2 p = vec2(position.x, -position.y) + fast * gone - vec2(0.0, 0.5 * uFall * age * age);
            float far = uEm * from.z * (0.4 + 0.6 * exp(-age * 9.0)), thin = max(0.9, uEm * 0.009);
            p += dir * corner.x * far + vec2(-dir.y, dir.x) * corner.y * thin;
            vOld = old; vCorner = corner;
            gl_Position = age < 0.0 || old > 1.0 ? vec4(2.0, 2.0, 2.0, 1.0) : projectionMatrix * modelViewMatrix * vec4(p, 0.0, 1.0);
          }`,
        fragmentShader: /* glsl */ `
          varying float vOld; varying vec2 vCorner;
          void main() { float a = (1.0 - vOld * vOld) * (0.5 + 0.5 * vCorner.x); gl_FragColor = vec4(mix(vec3(1.0), vec3(${PURPLE.map((n) => n.toFixed(3)).join(", ")}), 0.2 + 0.6 * vOld), a); }`,
      }),
    );
    this.lines = new Mesh(
      new BufferGeometry(),
      new ShaderMaterial({
        transparent: true,
        side: 2,
        depthTest: false,
        depthWrite: false,
        uniforms: this.mesh.material.uniforms,
        vertexShader: /* glsl */ `
          attribute vec4 line; uniform float uEm; varying float vAt, vSide, vAlong;
          void main() { vAt = position.z; vSide = line.z * uEm * 0.09; vAlong = line.w; gl_Position = projectionMatrix * modelViewMatrix * vec4(position.x + line.x * uEm * 0.09, -position.y + line.y * uEm * 0.09, 0.0, 1.0); }`,
        fragmentShader: /* glsl */ `
          uniform float uT, uEm; varying float vAt, vSide, vAlong;
          void main() {
            float age = uT - vAt; if (age < 0.0) discard;
            /* Razor thin and white hot, a tight glow round it, and pointed at both ends. */
            float ends = smoothstep(0.0, 0.05, vAlong) * (1.0 - smoothstep(0.95, 1.0, vAlong)), fresh = exp(-age * 12.0), d = abs(vSide);
            float half_ = max(0.75, uEm * 0.0095 * (1.0 + 0.9 * fresh)) * ends, core = 1.0 - smoothstep(half_ - 0.5, half_ + 0.5, d);
            float glow = exp(-d / (uEm * (0.018 + 0.01 * fresh))) * ends;
            float burns = 1.0 - smoothstep(${SLIDE.toFixed(3)}, ${(SLIDE + 0.16).toFixed(3)}, uT);
            gl_FragColor = vec4(mix(vec3(${PURPLE.map((n) => n.toFixed(3)).join(", ")}), vec3(1.0), core), max(core, min(1.0, glow * 1.4)) * burns);
          }`,
      }),
    );
    this.mesh.frustumCulled = this.lines.frustumCulled = false;
    this.mesh.renderOrder = 5;
    this.lines.renderOrder = 4;
  }

  /** `left` and `top` are the picture's corner in the window; the words go from `from` to `right`. */
  lay(traces: readonly [Trace, Trace], left: number, top: number, from: number, right: number, em: number) {
    const position: number[] = [], start: number[] = [], corner: number[] = [];
    traces.forEach((trace, k) => {
      const over = trace.filter((p) => p.x > from && p.x < right);
      if (over.length < 2) return;
      const [a, b] = [over[0], over[over.length - 1]], length = Math.hypot(b.x - a.x, b.y - a.y), dx = (b.x - a.x) / length, dy = (a.y - b.y) / length;
      for (let i = 0; i < EACH; i++) {
        // Scattered, but always the same way.
        const roll = (n: number) => Math.abs(Math.sin((i + 1) * 12.9898 + (k + 1) * 78.233 + n * 37.719) * 43758.5453) % 1;
        const p = over[Math.min(over.length - 1, Math.floor(((i + roll(1)) / EACH) * over.length))];
        const fast = 7 + 13 * roll(2), side = (roll(3) - 0.42) * 6;
        for (const [x, y] of [[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]]) {
          position.push(p.x - left, p.y - top, p.at);
          start.push(dx * fast - dy * side, dy * fast + dx * side, 0.05 + 0.08 * roll(4));
          corner.push(x, y);
        }
      }
    });
    this.burn(traces, left, top, from - em * 0.22, right + em * 0.22);
    this.lines.material.uniforms.uEm.value = em;
    const { mesh } = this;
    mesh.geometry.dispose();
    mesh.geometry = new BufferGeometry();
    for (const [name, values, size] of [["position", position, 3], ["from", start, 3], ["corner", corner, 2]] as const) mesh.geometry.setAttribute(name, new BufferAttribute(new Float32Array(values), size));
    mesh.material.uniforms.uEm.value = em;
  }

  /** One long quad for each cut, a little longer than the words. */
  private burn(traces: readonly [Trace, Trace], left: number, top: number, from: number, to: number) {
    const position: number[] = [], line: number[] = [];
    for (const trace of traces) {
      const over = trace.filter((p) => p.x > from && p.x < to), length = over.length > 1 ? Math.hypot(over[0].x - over[over.length - 1].x, over[0].y - over[over.length - 1].y) : 0;
      if (!length) continue;
      const [a, b] = [over[0], over[over.length - 1]], nx = (a.y - b.y) / length, ny = (b.x - a.x) / length;
      const put = (p: Trace[0], side: number) => {
        position.push(p.x - left, p.y - top, p.at);
        line.push(nx * side, -ny * side, side, Math.hypot(p.x - a.x, p.y - a.y) / length);
      };
      for (let i = 1; i < over.length; i++) for (const [p, side] of [[over[i - 1], -1], [over[i], -1], [over[i], 1], [over[i - 1], -1], [over[i], 1], [over[i - 1], 1]] as const) put(p, side);
    }
    this.lines.geometry.dispose();
    this.lines.geometry = new BufferGeometry();
    this.lines.geometry.setAttribute("position", new BufferAttribute(new Float32Array(position), 3));
    this.lines.geometry.setAttribute("line", new BufferAttribute(new Float32Array(line), 4));
  }

  dispose() {
    for (const m of [this.mesh, this.lines]) {
      m.geometry.dispose();
      m.material.dispose();
    }
  }
}
