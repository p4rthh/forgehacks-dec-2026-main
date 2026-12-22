import { Group, InstancedBufferAttribute, InstancedBufferGeometry, Mesh, PlaneGeometry, ShaderMaterial, Vector2 } from "three";
import { FIRE, FLIGHT, gunOf, ROUNDS, SHOTS } from "./beats";
import type { Point } from "./shards";

const SPARKS = 5;
const f = (n: number) => n.toFixed(3);

/**
 * The bullets, the flames at the barrels, the empty cases and the sparks. Every one of them is made once and lives on
 * the graphics card; the clock alone says which can be seen, so none can be missed and firing costs nothing extra.
 * Units are window pixels, y up.
 */
export class Shots {
  readonly group = new Group();
  private meshes: Mesh<InstancedBufferGeometry, ShaderMaterial>[] = [];
  private uniforms = {
    uT: { value: 0 },
    uSize: { value: 100 },
    uFall: { value: 2000 },
    uAt: { value: new Vector2() },
    /** For each gun: the end of the barrel, which way it points, and where the empty cases come out. */
    uMuzzle: { value: [new Vector2(), new Vector2()] },
    uWay: { value: [new Vector2(-1, 0), new Vector2(-1, 0)] },
    uPort: { value: [new Vector2(), new Vector2()] },
  };

  constructor() {
    const make = (count: number, info: (i: number) => number[], vertex: string, fragment: string) => {
      const plane = new PlaneGeometry(1, 1), g = new InstancedBufferGeometry();
      g.setAttribute("position", plane.getAttribute("position"));
      g.setIndex(plane.getIndex());
      g.instanceCount = count;
      const set = (name: string, values: number[], size: number) => g.setAttribute(name, new InstancedBufferAttribute(new Float32Array(values), size));
      const rows = Array.from({ length: count }, (_, i) => info(i));
      // When, which gun, which bullet; and three dice.
      set("info", rows.flatMap(([shot]) => [SHOTS[shot] ?? 0, gunOf(shot), shot]), 3);
      set("dice", rows.flatMap(() => [Math.random(), Math.random(), Math.random()]), 3);
      set("spot", rows.flatMap(() => [0, 0]), 2);
      const material = new ShaderMaterial({
        transparent: true,
        depthTest: false,
        depthWrite: false,
        side: 2,
        uniforms: this.uniforms,
        vertexShader: /* glsl */ `
          attribute vec3 info, dice; attribute vec2 spot;
          uniform float uT, uSize, uFall; uniform vec2 uAt, uMuzzle[2], uWay[2], uPort[2];
          varying vec2 q; varying float vK, vS;
          vec4 put(vec2 p, float on) { return projectionMatrix * viewMatrix * vec4(p, 0.0, 1.0) * on; }
          void main() {
            int gun = int(info.y + 0.5);
            vec2 from = uMuzzle[gun], to = uAt + vec2(spot.x, -spot.y);
            q = position.xy * 2.0; vS = 0.0;
            ${vertex}
          }`,
        fragmentShader: `varying vec2 q; varying float vK, vS; ${fragment}`,
      });
      const mesh = new Mesh(g, material);
      mesh.frustumCulled = false;
      mesh.renderOrder = this.meshes.length;
      this.group.add(mesh);
      this.meshes.push(mesh);
    };

    // Empty cases: thrown back from the side of each gun, tumbling out of the window.
    make(
      ROUNDS,
      (i) => [i],
      /* glsl */ `
        float since = uT - info.x, on = step(0.0, since) * step(since, 1.1);
        vec2 v = vec2(2.2 + 3.4 * dice.x, 0.5 + 1.7 * dice.y) * uSize;
        vec2 p = uPort[gun] + v * since - vec2(0.0, 0.5 * uFall * since * since);
        float a = dice.z * 6.28 + since * (16.0 + 14.0 * dice.x), c = cos(a), s = sin(a);
        /* Seen from the end it is short. */
        float long_ = 0.2 * (0.45 + 0.55 * abs(sin(a * 0.7 + dice.y * 5.0)));
        vec2 o = vec2(position.x * long_, position.y * 0.075) * uSize;
        vK = on; vS = c;
        gl_Position = put(p + vec2(o.x * c - o.y * s, o.x * s + o.y * c), on);`,
      /* glsl */ `void main() {
        float round_ = sqrt(max(0.0, 1.0 - q.y * q.y));
        vec3 brass = mix(vec3(0.42, 0.20, 0.03), vec3(1.0, 0.72, 0.26), round_ * (0.7 + 0.3 * vS));
        brass += vec3(1.0, 0.9, 0.7) * pow(max(0.0, 1.0 - abs(q.y - 0.35) * 3.0), 2.0) * 0.5;
        brass *= q.x < -0.72 && q.x > -0.84 ? 0.5 : 1.0;
        gl_FragColor = vec4(brass, vK);
      }`,
    );
    // A hot dart with a streak of light behind it.
    make(
      ROUNDS,
      (i) => [i],
      /* glsl */ `
        float k = (uT - info.x) / ${f(FLIGHT)}, on = step(0.0, k) * step(k, 1.0);
        vec2 d = to - from; float far = length(d); vec2 way = d / max(far, 1.0), side = vec2(-way.y, way.x);
        /* The tail has left the barrel by a third of the way and lands with the nose. */
        float head = far * min(1.0, 0.16 + 0.84 * k), tail = max(0.0, head - uSize * 2.4);
        float at = mix(tail, head, position.x + 0.5);
        q = vec2((head - at) / max(head - tail, 1.0), position.y * 2.0);
        vK = on;
        gl_Position = put(from + way * at + side * position.y * uSize * 0.2, on);`,
      /* glsl */ `void main() {
        float core = exp(-q.y * q.y * 26.0) * exp(-q.x * 2.2), nose = smoothstep(0.0, 0.03, q.x);
        float halo = exp(-q.y * q.y * 5.0) * exp(-q.x * 3.4) * 0.6;
        vec3 color = mix(vec3(1.0, 0.52, 0.08), vec3(1.0, 0.96, 0.82), clamp(core * 1.5, 0.0, 1.0));
        gl_FragColor = vec4(color, clamp(core * 1.5 + halo, 0.0, 1.0) * nose * vK);
      }`,
    );
    // One flame at each barrel for as long as it fires. Its light is steady; only its points move.
    make(
      2,
      (i) => [i],
      /* glsl */ `
        float on = smoothstep(${f(FIRE.from - 0.01)}, ${f(FIRE.from + 0.03)}, uT) * (1.0 - smoothstep(${f(FIRE.to + 0.01)}, ${f(FIRE.to + 0.09)}, uT));
        float grown = 0.62 + 0.38 * smoothstep(${f(FIRE.from)}, ${f(FIRE.to)}, uT);
        vec2 way = uWay[gun], side = vec2(-way.y, way.x);
        vK = on; vS = uT * 3.0 + info.y * 2.7;
        vec2 size = vec2(1.15, 0.8) * uSize * grown * (0.6 + 0.4 * on);
        gl_Position = put(from + way * (position.x + 0.36) * size.x + side * position.y * size.y, step(0.001, on));`,
      /* glsl */ `void main() {
        vec2 p = vec2(q.x + 0.72, q.y);
        float r = length(p), a = atan(p.y, p.x);
        float spikes = pow(abs(cos(a * 2.5 + 0.35 * sin(vS * 2.0))), 5.0) * (0.55 + 0.45 * cos(a));
        float edge = (0.26 + 0.95 * spikes * (0.86 + 0.14 * sin(vS * 3.0 + a * 4.0))) * (0.55 + 0.45 * vK);
        float star = 1.0 - smoothstep(edge * 0.7, edge, r), core = 1.0 - smoothstep(edge * 0.15, edge * 0.7, r);
        gl_FragColor = vec4(mix(vec3(1.0, 0.50, 0.03), vec3(1.0, 0.95, 0.76), core), star * vK);
      }`,
    );
    // Most of the sparks bounce back the way the bullet came.
    make(
      ROUNDS * SPARKS,
      (i) => [Math.floor(i / SPARKS)],
      /* glsl */ `
        float since = uT - info.x - ${f(FLIGHT)}, life = 0.16 + 0.24 * dice.z, on = step(0.0, since) * step(since, life);
        float a = 6.28318 * dice.x;
        vec2 v = (vec2(cos(a), sin(a)) + normalize(from - to) * 0.7) * uSize * (1.8 + 4.2 * dice.y);
        float slow = (1.0 - exp(-5.0 * since)) / 5.0;
        vec2 at = to + v * slow - vec2(0.0, uSize * 6.0 * since * since);
        vec2 along = normalize(v * exp(-5.0 * since) - vec2(0.0, uSize * 12.0 * since) + 1e-3);
        vK = on * (1.0 - since / life);
        gl_Position = put(at + along * position.x * uSize * (0.08 + 0.18 * dice.z) * vK + vec2(-along.y, along.x) * position.y * uSize * 0.026, on);`,
      /* glsl */ `void main() { gl_FragColor = vec4(mix(vec3(1.0, 0.62, 0.16), vec3(1.0, 0.95, 0.8), vK), (1.0 - q.y * q.y) * min(1.0, vK * 1.6)); }`,
    );
  }

  /** Where each bullet lands, in pixels from the picture's corner, y down. Once for each headline. */
  aim(hits: readonly Point[]) {
    for (const { geometry } of this.meshes) {
      const info = geometry.getAttribute("info"), spot = geometry.getAttribute("spot");
      for (let i = 0; i < spot.count; i++) {
        const hit = hits[info.getZ(i)];
        if (hit) spot.setXY(i, hit.x, hit.y);
      }
      spot.needsUpdate = true;
    }
  }

  /** Where a gun is now, in window pixels, y up. */
  hold(gun: number, muzzle: Point, back: Point, port: Point) {
    const { uMuzzle, uWay, uPort } = this.uniforms;
    uMuzzle.value[gun].set(muzzle.x, muzzle.y);
    uWay.value[gun].set(muzzle.x - back.x, muzzle.y - back.y).normalize();
    uPort.value[gun].set(port.x, port.y);
  }

  /** `size` is the height of the letters, `x` and `y` the corner of their picture. Nothing is drawn while time runs backward. */
  set(time: number, x: number, y: number, size: number, fall: number, forward: boolean) {
    this.group.visible = forward && time > FIRE.from && time < FIRE.to + 1.1;
    this.uniforms.uT.value = time;
    this.uniforms.uAt.value.set(x, y);
    this.uniforms.uSize.value = size;
    this.uniforms.uFall.value = fall;
  }

  dispose() {
    for (const { geometry, material } of this.meshes) {
      geometry.dispose();
      material.dispose();
    }
  }
}
