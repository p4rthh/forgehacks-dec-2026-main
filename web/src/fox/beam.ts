import { BufferAttribute, BufferGeometry, Color, Group, Mesh, ShaderMaterial, Vector3 } from "three";

const STEPS = 24;
/** Half the width of the light where it leaves the eye. */
const ROOT = 0.014;

const color = () => ({ value: new Color() });

/** A strip whose two sides are set each frame. `w` carries its width so the pattern does not bend as it opens. */
class Strip {
  readonly mesh: Mesh<BufferGeometry, ShaderMaterial>;
  private position: BufferAttribute;
  private across: BufferAttribute;

  constructor(
    private steps: number,
    material: ShaderMaterial,
    order: number,
  ) {
    const geometry = new BufferGeometry();
    this.position = new BufferAttribute(new Float32Array((steps + 1) * 6), 3);
    this.across = new BufferAttribute(new Float32Array((steps + 1) * 6), 3);
    const index: number[] = [];
    for (let i = 0; i < steps; i++) index.push(i * 2, i * 2 + 1, i * 2 + 2, i * 2 + 1, i * 2 + 3, i * 2 + 2);
    geometry.setAttribute("position", this.position);
    geometry.setAttribute("across", this.across);
    geometry.setIndex(index);
    this.mesh = new Mesh(geometry, material);
    this.mesh.frustumCulled = false;
    this.mesh.renderOrder = order;
  }

  /** From the segment a0–b0 to the segment a1–b1. */
  set(a0: Vector3, b0: Vector3, a1: Vector3, b1: Vector3) {
    const w0 = a0.distanceTo(b0), w1 = a1.distanceTo(b1);
    for (let i = 0; i <= this.steps; i++) {
      const t = i / this.steps;
      const w = w0 + (w1 - w0) * t;
      this.position.setXYZ(i * 2, a0.x + (a1.x - a0.x) * t, a0.y + (a1.y - a0.y) * t, a0.z + (a1.z - a0.z) * t);
      this.position.setXYZ(i * 2 + 1, b0.x + (b1.x - b0.x) * t, b0.y + (b1.y - b0.y) * t, b0.z + (b1.z - b0.z) * t);
      this.across.setXYZ(i * 2, t, 0, w);
      this.across.setXYZ(i * 2 + 1, t, w, w);
    }
    this.position.needsUpdate = this.across.needsUpdate = true;
  }

  dispose() {
    this.mesh.geometry.dispose();
    this.mesh.material.dispose();
  }
}

const VERTEX = /* glsl */ `attribute vec3 across; varying vec3 vAcross;
void main() { vAcross = across; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;

const fanMaterial = (seed: number) =>
  new ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: 2,
    uniforms: { uColor: color(), uPower: { value: 0 }, uTime: { value: 0 }, uClear: { value: 0 }, uHot: { value: 0 }, uSeed: { value: seed } },
    vertexShader: VERTEX,
    fragmentShader: /* glsl */ `
      uniform vec3 uColor; uniform float uPower, uTime, uSeed, uClear, uHot; varying vec3 vAcross;
      void main() {
        float u = vAcross.x, v = vAcross.y / vAcross.z;
        float px = fwidth(v) + 1e-5;
        /* Separate rays that drift against each other inside a faint sheet of light. */
        float rays = 0.0;
        for (int i = 0; i < 9; i++) {
          float n = float(i);
          float at = 0.5 + (n - 4.0) / 9.0 + 0.045 * sin(uTime * (1.1 + n * 0.31) + n * 2.1 + uSeed);
          float w = max(0.010 + 0.006 * sin(n * 4.0 + uSeed), px * 0.75);
          float pulse = 0.5 + 0.5 * sin(uTime * (2.3 + n * 0.5) - u * 5.0 + n * 1.7 + uSeed * 2.0);
          rays += (1.0 - smoothstep(0.0, w, abs(v - at))) * (0.35 + 0.65 * pulse);
        }
        float edge = smoothstep(0.0, 0.16, v) * (1.0 - smoothstep(0.84, 1.0, v));
        float source = 1.0 - smoothstep(0.0, 0.30, u);
        float land = smoothstep(0.62, 1.0, u);
        /* Where the light has to cross other words it thins out in the middle, so they stay easy to read. */
        float middle = 1.0 - 0.72 * uClear * smoothstep(0.06, 0.25, u) * (1.0 - smoothstep(0.72, 0.95, u));
        float a = (0.18 + 0.42 * source + 0.10 * land) * edge + rays * (0.34 + 0.2 * land + 0.2 * source);
        /* A laser: a denser sheet, with rays that are white-hot in the middle. */
        a += uHot * (0.20 * edge + rays * 0.35);
        vec3 color = mix(uColor, vec3(1.0, 0.55, 0.45), uHot * clamp(rays * 0.4 + source * 0.3, 0.0, 0.6));
        gl_FragColor = vec4(color, clamp(a * middle, 0.0, 0.95) * uPower * smoothstep(0.0, 0.03, u));
        #include <colorspace_fragment>
      }`,
  });

const barMaterial = () =>
  new ShaderMaterial({
    transparent: true,
    depthWrite: false,
    depthTest: false,
    side: 2,
    uniforms: { uColor: color(), uPower: { value: 0 }, uHot: { value: 0 } },
    vertexShader: VERTEX,
    fragmentShader: /* glsl */ `
      uniform vec3 uColor; uniform float uPower, uHot; varying vec3 vAcross;
      void main() {
        /* across.x runs along the bar, v from the lit side to just past the leading edge. */
        float v = vAcross.y / vAcross.z, u = vAcross.x;
        float ends = smoothstep(0.0, 0.10, u) * (1.0 - smoothstep(0.90, 1.0, u));
        float core = 1.0 - smoothstep(0.022, 0.034, abs(v - 0.93));
        float wake = pow(clamp(v / 0.93, 0.0, 1.0), 2.4) * step(v, 0.93) * (0.2 + 0.3 * uHot);
        float off = (v - 0.93) / 0.05;
        wake = max(wake, uHot * 0.5 * exp(-off * off));
        gl_FragColor = vec4(mix(uColor, vec3(1.0, 0.92, 0.88), core * uHot), max(core * 0.95, wake) * ends * uPower);
        #include <colorspace_fragment>
      }`,
  });

export type BeamShape = {
  eyes: readonly [Vector3, Vector3];
  /** The two ends of the fan where it lands. */
  a: Vector3;
  b: Vector3;
  /** Top and bottom of the line of light on the page. */
  barA: Vector3;
  barB: Vector3;
  power: number;
  /** 1 when the light crosses other text on its way (fox below the words), 0 when it does not. */
  clear: number;
  time: number;
  /** The line lies flat and moves down; its glow trails above it. */
  flat?: boolean;
};

/** The light from both eyes to the page, and the line it draws there. */
export class Beam {
  readonly group = new Group();
  private fans = [new Strip(STEPS, fanMaterial(0), 5), new Strip(STEPS, fanMaterial(4.2), 5)] as const;
  private bar = new Strip(1, barMaterial(), 6);
  private side = new Vector3();
  private p = [new Vector3(), new Vector3(), new Vector3(), new Vector3()] as const;

  constructor() {
    this.group.add(this.fans[0].mesh, this.fans[1].mesh, this.bar.mesh);
    this.group.visible = false;
  }

  set({ eyes, a, b, barA, barB, power, clear, time, flat }: BeamShape) {
    this.group.visible = power > 0.004;
    this.side.copy(a).sub(b).normalize().multiplyScalar(ROOT);
    this.fans.forEach((fan, i) => {
      fan.set(this.p[0].copy(eyes[i]).add(this.side), this.p[1].copy(eyes[i]).sub(this.side), a, b);
      const { uniforms } = fan.mesh.material;
      uniforms.uPower.value = power;
      uniforms.uTime.value = time;
      uniforms.uClear.value = clear;
    });
    this.bar.mesh.material.uniforms.uPower.value = power;
    const [topLeft, topRight, lowLeft, lowRight] = this.p;
    if (flat) {
      const depth = barA.distanceTo(barB) * 0.2;
      topLeft.copy(barA).setY(barA.y + depth * 0.93);
      topRight.copy(barA).setY(barA.y - depth * 0.07);
      lowLeft.copy(barB).setY(barB.y + depth * 0.93);
      lowRight.copy(barB).setY(barB.y - depth * 0.07);
      this.bar.set(topLeft, topRight, lowLeft, lowRight);
      return;
    }
    // The bar trails its glow over what it has just read, to the left.
    const width = barA.distanceTo(barB) * 0.62;
    topLeft.copy(barA).setX(barA.x - width * 0.93);
    topRight.copy(barA).setX(barA.x + width * 0.07);
    lowLeft.copy(barB).setX(barB.x - width * 0.93);
    lowRight.copy(barB).setX(barB.x + width * 0.07);
    this.bar.set(topLeft, topRight, lowLeft, lowRight);
  }

  /** `hot` 1 makes it a laser. */
  paint(color: string, hot = 0) {
    for (const strip of [...this.fans, this.bar]) {
      strip.mesh.material.uniforms.uColor.value.set(color);
      strip.mesh.material.uniforms.uHot.value = hot;
    }
  }

  dispose() {
    this.fans.forEach((fan) => fan.dispose());
    this.bar.dispose();
  }
}
