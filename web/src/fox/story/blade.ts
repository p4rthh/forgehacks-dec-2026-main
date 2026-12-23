import { BufferAttribute, BufferGeometry, CatmullRomCurve3, CustomBlending, Group, Mesh, OneFactor, OneMinusSrcAlphaFactor, PlaneGeometry, Quaternion, ShaderMaterial, TubeGeometry, Vector3 } from "three";
import type { Rig } from "../rig";
import { BRIM, brimPoint } from "../shapes";
import { smooth } from "./ease";
import { type Flight, RADIUS } from "./flight";

/** Purple belongs to the blade and to nothing else. On cobalt it has to lean to magenta to stand out. */
export const PURPLE = [0.72, 0.1, 1] as const;
const VIOLET = `vec3(${PURPLE.map((n) => n.toFixed(3)).join(", ")})`;
const STEPS = 26, TRAIL = 0.055;

/** Light that covers what is behind it a little, so it shows on white letters as well as on the dark ground. */
const glowing = { transparent: true, depthWrite: false, blending: CustomBlending, blendSrc: OneFactor, blendDst: OneMinusSrcAlphaFactor, premultipliedAlpha: true } as const;

/** The edge of light round the brim, the short trail it leaves, and its light on the floor. */
export class Blade {
  /** Goes into the fox's scene. */
  readonly loose = new Group();
  private ring = new Group();
  private uniforms = { uLit: { value: 0 }, uPower: { value: 0 }, uFrom: { value: 0 } };
  private trail: Mesh<BufferGeometry, ShaderMaterial>;
  private floor: Mesh<PlaneGeometry, ShaderMaterial>;
  private p = new Vector3();
  private q = new Quaternion();
  private side = new Vector3();
  private up = new Vector3();

  constructor(rig: Rig) {
    const edge = new CatmullRomCurve3(Array.from({ length: 72 }, (_, i) => new Vector3(...brimPoint(i / 72, 0.5)).setY(brimPoint(i / 72, 0.5)[1] - BRIM)), true);
    // White hot in the middle, then the colour, then a soft glow round it.
    [
      { r: 0.46, body: `float a = pow(1.0 - x * x, 2.2) * 0.62; vec3 c = ${VIOLET};` },
      { r: 0.17, body: `float a = pow(1.0 - x * x, 1.2); vec3 c = mix(${VIOLET}, vec3(0.95, 0.5, 1.0), pow(1.0 - x * x, 2.0));` },
      { r: 0.07, body: `float a = 1.0 - smoothstep(0.86, 1.0, x); vec3 c = mix(vec3(0.93, 0.62, 1.0), vec3(1.0), 1.0 - smoothstep(0.45, 0.95, x));` },
    ].forEach(({ r, body }, i) => {
      const mesh = new Mesh(
        new TubeGeometry(edge, 144, r, 10, true),
        new ShaderMaterial({
          ...glowing,
          uniforms: this.uniforms,
          vertexShader: "varying vec3 n, e; varying float s; void main() { s = uv.x; vec4 p = modelViewMatrix * vec4(position, 1.0); n = normalMatrix * normal; e = -p.xyz; gl_Position = projectionMatrix * p; }",
          fragmentShader: /* glsl */ `varying vec3 n, e; varying float s; uniform float uLit, uPower, uFrom;
            void main() {
              float d = abs(dot(normalize(n), normalize(e))), x = sqrt(clamp(1.0 - d * d, 0.0, 0.9999));
              ${body}
              /* Lit, it runs once round the brim from the paw. */
              float at = fract(s - uFrom), on = 1.0 - smoothstep(uLit - 0.02, uLit, at);
              a *= max(on, step(1.0, uLit)) * uPower;
              gl_FragColor = vec4(c * a, a * 0.92);
            }`,
        }),
      );
      mesh.renderOrder = 13 + i;
      this.ring.add(mesh);
    });
    this.ring.visible = false;
    rig.hat.add(this.ring);

    const strip = new BufferGeometry();
    strip.setAttribute("position", new BufferAttribute(new Float32Array(STEPS * 6), 3));
    strip.setAttribute("at", new BufferAttribute(new Float32Array(Array.from({ length: STEPS }, (_, i) => [i / (STEPS - 1), -1, i / (STEPS - 1), 1]).flat()), 2));
    strip.setIndex(Array.from({ length: STEPS - 1 }, (_, i) => [i * 2, i * 2 + 1, i * 2 + 2, i * 2 + 2, i * 2 + 1, i * 2 + 3]).flat());
    this.trail = new Mesh(
      strip,
      new ShaderMaterial({
        ...glowing,
        side: 2,
        uniforms: { uPower: { value: 0 } },
        vertexShader: "attribute vec2 at; varying vec2 q; void main() { q = at; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
        fragmentShader: /* glsl */ `varying vec2 q; uniform float uPower;
          void main() {
            float old = 1.0 - q.x, e = abs(q.y), rim = smoothstep(0.7, 0.97, e) * (1.0 - smoothstep(0.985, 1.0, e));
            float a = old * (0.3 + 0.7 * rim) * uPower;
            gl_FragColor = vec4(mix(${VIOLET}, vec3(1.0, 0.7, 1.0), rim * old) * a, a * 0.85);
          }`,
      }),
    );
    this.trail.frustumCulled = false;
    this.trail.renderOrder = 12;
    this.floor = new Mesh(
      new PlaneGeometry(9, 9).rotateX(-Math.PI / 2),
      new ShaderMaterial({
        ...glowing,
        uniforms: { uPower: { value: 0 } },
        vertexShader: "varying vec2 q; void main() { q = uv * 2.0 - 1.0; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
        fragmentShader: `varying vec2 q; uniform float uPower; void main() { float d = 1.0 - min(1.0, dot(q, q)), a = d * d * d * uPower; gl_FragColor = vec4(${VIOLET} * a, a * 0.6); }`,
      }),
    );
    this.floor.position.y = 0.004;
    this.floor.renderOrder = 2;
    this.loose.add(this.trail, this.floor);
    this.set(0, 0, 0, null);
  }

  /** `lit` 0..1 is how far round it has caught, `power` how bright it is. A trail only while it `flies`. */
  set(lit: number, power: number, t: number, flight: Flight | null, grip = 0, flies = 0) {
    this.ring.visible = lit > 0 && power > 0;
    this.uniforms.uLit.value = lit * 1.02;
    this.uniforms.uPower.value = power;
    this.uniforms.uFrom.value = grip / (Math.PI * 2);
    this.trail.visible = !!flight && flies > 0 && this.ring.visible;
    this.trail.material.uniforms.uPower.value = flies * power;
    this.floor.visible = this.ring.visible;
    if (!flight || !this.floor.visible) return;
    const { p, q, side, up } = this;
    if (this.trail.visible) {
      const at = this.trail.geometry.getAttribute("position");
      for (let i = 0; i < STEPS; i++) {
        const then = flight.before(t, (i / (STEPS - 1)) * TRAIL);
        flight.pose(then, p, q);
        up.set(0, 1, 0).applyQuaternion(q);
        // A thin streak where it flies edge on. Climbing with its flat side up it leaves none.
        if (!i) this.trail.material.uniforms.uPower.value *= 1 - smooth(0.12, 0.4, Math.abs(up.dot(flight.heading)));
        side.crossVectors(up, flight.heading).normalize().multiplyScalar(RADIUS * flight.size(then) * 1.02 * (1 - 0.75 * (i / (STEPS - 1)) ** 2));
        // Just under the brim, so the hat itself is never behind it.
        p.addScaledVector(up, -0.06);
        at.setXYZ(i * 2, p.x - side.x, p.y - side.y, p.z - side.z);
        at.setXYZ(i * 2 + 1, p.x + side.x, p.y + side.y, p.z + side.z);
      }
      at.needsUpdate = true;
    }
    this.ring.parent!.getWorldPosition(p);
    this.floor.position.set(p.x, 0.004, p.z);
    this.floor.material.uniforms.uPower.value = (0.7 * lit * power) / (1 + 0.05 * p.y * p.y) * (p.z < -2.5 ? 0 : Math.min(1, (p.z + 2.5) / 2));
  }

  dispose() {
    for (const m of [...this.ring.children, this.trail, this.floor] as Mesh<BufferGeometry, ShaderMaterial>[]) {
      m.geometry.dispose();
      m.material.dispose();
    }
  }
}
