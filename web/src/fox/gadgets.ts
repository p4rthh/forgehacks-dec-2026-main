import {
  BoxGeometry,
  BufferAttribute,
  BufferGeometry,
  Color,
  CylinderGeometry,
  Group,
  InstancedMesh,
  type Material,
  Matrix4,
  Mesh,
  type Object3D,
  PlaneGeometry,
  Quaternion,
  ShaderMaterial,
  Vector3,
} from "three";

const UP = new Vector3(0, 1, 0);

/** Pistons that stay pinned between two moving parts: a barrel at one end, a rod sliding out of it. */
export class Pistons {
  readonly barrels: InstancedMesh;
  readonly rods: InstancedMesh;
  private a = new Vector3();
  private b = new Vector3();
  private along = new Vector3();
  private turn = new Quaternion();
  private size = new Vector3();
  private matrix = new Matrix4();
  private home = new Matrix4();

  constructor(
    private root: Object3D,
    private links: { from: Object3D; to: Object3D; barrel: number }[],
    barrel: Material,
    rod: Material,
  ) {
    const unit = (r: number) => new CylinderGeometry(r, r, 1, 14).translate(0, 0.5, 0);
    this.barrels = new InstancedMesh(unit(0.03), barrel, links.length);
    this.rods = new InstancedMesh(unit(0.0165), rod, links.length);
    for (const m of [this.barrels, this.rods]) {
      m.frustumCulled = false;
      m.castShadow = m.receiveShadow = true;
      root.add(m);
    }
  }

  /** Needs world matrices to be up to date. */
  update() {
    this.home.copy(this.root.matrixWorld).invert();
    this.links.forEach(({ from, to, barrel }, i) => {
      this.a.setFromMatrixPosition(from.matrixWorld).applyMatrix4(this.home);
      this.b.setFromMatrixPosition(to.matrixWorld).applyMatrix4(this.home);
      const length = this.along.copy(this.b).sub(this.a).length();
      this.turn.setFromUnitVectors(UP, this.along.divideScalar(length || 1));
      this.barrels.setMatrixAt(i, this.matrix.compose(this.a, this.turn, this.size.set(1, Math.min(barrel, length), 1)));
      this.rods.setMatrixAt(i, this.matrix.compose(this.a, this.turn, this.size.set(1, length, 1)));
    });
    this.barrels.instanceMatrix.needsUpdate = this.rods.instanceMatrix.needsUpdate = true;
  }

  dispose() {
    for (const m of [this.barrels, this.rods]) {
      m.geometry.dispose();
      m.dispose();
    }
  }
}

const PAGE = { width: 0.86, height: 1.08 };

/** Two small pages of light held over the wrist. Abstract rows only: never words, numbers or claims. */
export class Hologram {
  readonly group = new Group();
  private page: Mesh<PlaneGeometry, ShaderMaterial>;
  private cone: Mesh<BufferGeometry, ShaderMaterial>;
  private corner = new Vector3();
  private home = new Matrix4();

  constructor() {
    const uniforms = { uColor: { value: new Color() }, uOpen: { value: 0 }, uRead: { value: 0 }, uTime: { value: 0 } };
    this.page = new Mesh(new PlaneGeometry(PAGE.width * 1.3, PAGE.height * 1.2), pageMaterial(uniforms));
    const wedge = new BufferGeometry();
    wedge.setAttribute("position", new BufferAttribute(new Float32Array(9), 3));
    wedge.setAttribute("along", new BufferAttribute(new Float32Array([0, 0.5, 1, 0, 1, 1]), 2));
    this.cone = new Mesh(wedge, coneMaterial(uniforms));
    this.cone.frustumCulled = false;
    this.page.renderOrder = 5;
    this.cone.renderOrder = 4;
    this.group.add(this.page, this.cone);
    this.group.visible = false;
  }

  /** `open` unfolds it, `read` 0..1 moves the row being compared down the page. `source` is the projector, in the group's parent. */
  set(open: number, read: number, time: number, source: Vector3, at: Vector3, facing: number) {
    this.group.visible = open > 0.01;
    if (!this.group.visible) return;
    const { uniforms } = this.page.material;
    uniforms.uOpen.value = open;
    uniforms.uRead.value = read;
    uniforms.uTime.value = time;
    this.page.position.copy(at);
    this.page.position.y += 0.014 * Math.sin(time * 1.6) - (1 - open) * 0.14;
    this.page.rotation.set(-0.08, facing, 0);
    this.page.updateMatrix();
    this.home.copy(this.page.matrix);
    const position = this.cone.geometry.getAttribute("position") as BufferAttribute;
    position.setXYZ(0, source.x, source.y, source.z);
    [-1, 1].forEach((side, i) => {
      this.corner.set((side * PAGE.width * open) / 2, -PAGE.height / 2, 0).applyMatrix4(this.home);
      position.setXYZ(i + 1, this.corner.x, this.corner.y, this.corner.z);
    });
    position.needsUpdate = true;
  }

  paint(color: string) {
    this.page.material.uniforms.uColor.value.set(color);
  }

  /** The page's four corners in world space, to check what it could cover. */
  corners() {
    return [-1, 1].flatMap((x) => [-1, 1].map((y) => this.page.localToWorld(new Vector3((x * PAGE.width) / 2, (y * PAGE.height) / 2, 0))));
  }

  dispose() {
    for (const m of [this.page, this.cone]) {
      m.geometry.dispose();
      m.material.dispose();
    }
  }
}

type Uniforms = ShaderMaterial["uniforms"];

const pageMaterial = (uniforms: Uniforms) =>
  new ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: 2,
    uniforms,
    vertexShader: "varying vec2 p; void main() { p = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
    fragmentShader: /* glsl */ `
      varying vec2 p; uniform vec3 uColor; uniform float uOpen, uRead, uTime;
      const vec2 HALF = vec2(${PAGE.width / 2}, ${PAGE.height / 2});
      float ink(float d, float w) { float f = fwidth(d) + 1e-5; return 1.0 - smoothstep(w - f, w + f, d); }
      float box(vec2 q, vec2 b, float r) { vec2 d = abs(q) - b + r; return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0) - r; }
      /* Rows of different lengths. The two pages match, except in one row. */
      float rows(vec2 q, float other, float wide) {
        float n = floor((HALF.y - 0.20 - q.y) / 0.105);
        if (n < 0.0 || n > 6.0) return 0.0;
        float y = fract((HALF.y - 0.20 - q.y) / 0.105) - 0.5;
        float len = 0.55 + 0.40 * fract(sin(n * 12.7 + 3.0) * 43.7);
        if (n == 4.0) len = other > 0.5 ? 0.42 : 0.92;
        float left = -wide / 2.0 + 0.05;
        float d = max(abs(y) * 0.105 - 0.0125, max(left - q.x, q.x - left - (wide - 0.10) * len));
        float at = n / 6.0;
        float seen = 0.55 + 0.45 * smoothstep(at + 0.02, at - 0.02, uRead * 1.1 - 0.05);
        float near = (uRead * 1.1 - 0.05 - at) / 0.07;
        float lit = exp(-near * near);
        return ink(d, 0.0) * (mix(0.5, 0.85, 1.0 - seen) + 0.5 * lit);
      }
      void main() {
        /* Opens sideways from a line, then the rows arrive. */
        float open = smoothstep(0.0, 0.8, uOpen), wide = HALF.x * open;
        float in_ = smoothstep(0.6, 1.0, uOpen);
        float w = HALF.x - 0.012;
        vec2 a = p + vec2(HALF.x / 2.0 * open, 0.0), b = p - vec2(HALF.x / 2.0 * open, 0.0);
        float half_ = wide / 2.0 - 0.012;
        float da = box(a, vec2(half_, HALF.y), 0.028), db = box(b, vec2(half_, HALF.y - 0.0), 0.028);
        float fill = max(ink(da, 0.0), ink(db, 0.0));
        float outline = max(ink(abs(da), 0.0045), ink(abs(db), 0.0045));
        float text = max(rows(a, 0.0, w), rows(b, 1.0, w)) * in_;
        /* The row that differs is bracketed once it has been read. */
        float y4 = HALF.y - 0.20 - 4.5 * 0.105;
        float found = smoothstep(0.68, 0.76, uRead) * in_;
        float bracket = ink(abs(box(b - vec2(0.0, y4), vec2(half_ - 0.025, 0.043), 0.012)), 0.0042) * found;
        float sweepY = HALF.y - 0.15 - uRead * 0.86;
        float sweep = ink(abs(p.y - sweepY), 0.0035) * step(abs(p.x), wide) * in_ * step(0.01, uRead) * step(uRead, 0.99);
        float scan = 0.94 + 0.06 * sin(p.y * 220.0 - uTime * 6.0);
        float alpha = fill * 0.13 + (outline * 0.75 + text * 0.8 + bracket + sweep * 0.9) * scan;
        gl_FragColor = vec4(uColor, clamp(alpha, 0.0, 1.0) * smoothstep(0.0, 0.15, uOpen));
        #include <colorspace_fragment>
      }`,
  });

const coneMaterial = (uniforms: Uniforms) =>
  new ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: 2,
    uniforms,
    vertexShader: "attribute vec2 along; varying vec2 v; void main() { v = along; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
    fragmentShader: /* glsl */ `
      varying vec2 v; uniform vec3 uColor; uniform float uOpen, uTime;
      void main() {
        gl_FragColor = vec4(uColor, (0.34 - 0.27 * v.x) * smoothstep(0.0, 0.3, uOpen) * (0.95 + 0.05 * sin(uTime * 9.0)));
        #include <colorspace_fragment>
      }`,
  });

/** A closed box with its edges cut off, for small machined parts. */
export function bevelBox(x: number, y: number, z: number, bevel: number) {
  const g = new BoxGeometry(x, y, z, 5, 5, 5);
  const p = g.getAttribute("position"), n = g.getAttribute("normal");
  const v = new Vector3(), inner = new Vector3(x / 2 - bevel, y / 2 - bevel, z / 2 - bevel), c = new Vector3();
  for (let i = 0; i < p.count; i++) {
    v.fromBufferAttribute(p, i);
    // Pull the outer rows of the grid in to where the rounding happens.
    for (const k of ["x", "y", "z"] as const) {
      const half = inner[k] + bevel, t = Math.abs(v[k]) / half;
      const at = t > 0.99 ? half : t > 0.5 ? inner[k] + bevel * 0.45 : t * half;
      v[k] = Math.sign(v[k]) * at;
    }
    c.copy(v).clamp(inner.clone().negate(), inner);
    v.sub(c).normalize();
    n.setXYZ(i, v.x, v.y, v.z);
    v.multiplyScalar(bevel).add(c);
    p.setXYZ(i, v.x, v.y, v.z);
  }
  return g;
}
