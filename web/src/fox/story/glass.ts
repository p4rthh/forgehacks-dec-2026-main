import {
  type BufferGeometry, CylinderGeometry, Group, HalfFloatType, LatheGeometry, type Material, Mesh, type Object3D, PerspectiveCamera, RingGeometry, CircleGeometry, ShaderMaterial,
  type Scene, SphereGeometry, TorusGeometry, Vector2, Vector3, type WebGLRenderer, WebGLRenderTarget,
} from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import type { Rig } from "../rig";

/** The clear part of the lens, and from its middle to the middle of the paw on the handle. */
export const LENS = 0.45, HANDLE = 1.1;
/** What is seen through the lens is this much bigger at most. */
const POWER = 1.75;
/** The layer of what the lens can enlarge. */
const SEEN = 1;

function build(rig: Rig, parent: Object3D) {
  const kept: BufferGeometry[] = [];
  const add = (shapes: BufferGeometry[], material: Material, shadow = true) => {
    const one = mergeGeometries(shapes.map((s) => (s.index ? s.toNonIndexed() : s)));
    shapes.forEach((s) => s.dispose());
    kept.push(one);
    const mesh = new Mesh(one, material);
    mesh.castShadow = mesh.receiveShadow = shadow;
    parent.add(mesh);
    return mesh;
  };
  return { add, dispose: () => kept.forEach((g) => g.dispose()), materials: rig.materials };
}
const lathe = (points: [number, number][], round = 40) => new LatheGeometry(points.map(([r, y]) => new Vector2(r, y)), round);

/**
 * The fox's magnifying glass: a heavy bevelled ring with a line of light let into it, on a dark handle. The middle of the lens is the origin,
 * the handle runs down, and it is looked through along `z`. The lens is a real one: whatever part of the head is behind it is
 * drawn once more, larger.
 */
export class Glass {
  readonly group = new Group();
  /** 0 plain glass, 1 all it can do. */
  strength = 0;
  private parts: ReturnType<typeof build>;
  private target = new WebGLRenderTarget(4, 4, { type: HalfFloatType, samples: 4 });
  private near = new PerspectiveCamera();
  private lens: Mesh<BufferGeometry, ShaderMaterial>;
  private middle = new Vector3();
  private edge = new Vector3();
  private size = new Vector2();

  constructor(private rig: Rig, private scene: Scene) {
    this.parts = build(rig, this.group);
    const { add, materials } = this.parts, { metal, module, light, flap, joint } = materials;
    // A closed profile with its corners cut off, turned round the lens.
    const rim: [number, number][] = [[LENS, -0.05], [LENS + 0.03, -0.085], [LENS + 0.1, -0.085], [LENS + 0.135, -0.045], [LENS + 0.135, 0.045], [LENS + 0.1, 0.085], [LENS + 0.03, 0.085], [LENS, 0.05], [LENS, -0.05]];
    const sharp = lathe(rim, 72).toNonIndexed();
    sharp.computeVertexNormals();
    const down = -LENS - 0.13;
    add([sharp.rotateX(Math.PI / 2), lathe([[0, down + 0.05], [0.085, down + 0.05], [0.1, down - 0.02], [0.062, down - 0.06], [0.062, down - 0.17], [0.092, down - 0.19], [0.092, down - 0.25], [0, down - 0.25]]), lathe([[0, -1.52], [0.07, -1.52], [0.1, -1.49], [0.1, -1.44], [0, -1.44]])], metal);
    add([lathe([[0, -1.45], [0.094, -1.45], [0.102, -1.36], [0.084, -1.18], [0.08, -1.02], [0.09, -0.9], [0.08, down - 0.24], [0, down - 0.24]])], module);
    add([lathe([[0, -1.41], [0.109, -1.41], [0.113, -1.395], [0.111, -1.325], [0.105, -1.31], [0, -1.31]])], flap);
    add([new TorusGeometry(LENS + 0.002, 0.016, 10, 72)], joint);
    add([new RingGeometry(LENS + 0.056, LENS + 0.076, 72).translate(0, 0, 0.0865), new RingGeometry(LENS + 0.056, LENS + 0.076, 72).rotateY(Math.PI).translate(0, 0, -0.0865)], light, false);
    const material = lensMaterial();
    material.uniforms.uSeen.value = this.target.texture;
    this.lens = add([new CircleGeometry(LENS + 0.005, 64)], material, false) as unknown as typeof this.lens;
    this.lens.renderOrder = 13;
    // What it enlarges: the face and the hat above it. The lamps have to shine there too.
    const { head, jaw, nose, hat } = rig.materials, shown = new Set<unknown>([head, jaw, nose, hat]);
    rig.neck.traverse((o) => shown.has((o as Mesh).material) && o.layers.enable(SEEN));
    scene.traverse((o) => "isLight" in o && o.layers.enable(SEEN));
    this.near.layers.set(SEEN);
    this.group.visible = false;
  }

  /** Draws what is behind the lens, larger. Only while it is at the eye; it costs a handful of draw calls then. */
  refract(renderer: WebGLRenderer, camera: PerspectiveCamera, width: number, height: number) {
    const { uniforms } = this.lens.material, on = this.group.visible && this.strength > 0.01 && !!camera.view;
    uniforms.uStrength.value = on ? this.strength : 0;
    if (!on) return;
    this.group.updateWorldMatrix(true, false);
    const { middle, edge, near, target, size } = this;
    middle.setFromMatrixPosition(this.group.matrixWorld);
    // As far across as it can look, whichever way it is turned.
    edge.setFromMatrixColumn(camera.matrixWorld, 0).multiplyScalar(LENS * 1.04 * this.group.matrixWorld.getMaxScaleOnAxis()).add(middle).project(camera);
    middle.project(camera);
    const r = Math.abs(edge.x - middle.x) / 2, x = (middle.x + 1) / 2, y = (1 - middle.y) / 2, power = 1 + (POWER - 1) * this.strength;
    const half = r * width, view = camera.view!;
    // Seen from its edge there is nothing to look through.
    if (!(half > 1)) {
      uniforms.uStrength.value = 0;
      return;
    }
    uniforms.uMiddle.value.set(middle.x, middle.y);
    uniforms.uHalf.value.set(2 * r, (2 * half) / height);
    near.position.copy(camera.position);
    near.quaternion.copy(camera.quaternion);
    Object.assign(near, { fov: camera.fov, aspect: camera.aspect, near: camera.near, far: camera.far });
    const seen = half / power;
    near.setViewOffset(width, height, view.offsetX + x * width - seen, view.offsetY + y * height - seen, seen * 2, seen * 2);
    near.updateMatrixWorld();
    const pixels = Math.min(512, Math.ceil((half * 2 * renderer.getPixelRatio()) / 32) * 32);
    if (size.x !== pixels) target.setSize((size.x = pixels), pixels);
    const { autoUpdate } = renderer.shadowMap, clear = renderer.autoClear;
    renderer.shadowMap.autoUpdate = false;
    renderer.autoClear = true;
    renderer.setRenderTarget(target);
    renderer.render(this.scene, near);
    renderer.setRenderTarget(null);
    renderer.shadowMap.autoUpdate = autoUpdate;
    renderer.autoClear = clear;
  }

  dispose() {
    this.group.removeFromParent();
    this.parts.dispose();
    this.lens.material.dispose();
    this.target.dispose();
  }
}

const lensMaterial = () =>
  new ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: 2,
    uniforms: { uSeen: { value: null }, uStrength: { value: 0 }, uMiddle: { value: new Vector2() }, uHalf: { value: new Vector2(1, 1) } },
    vertexShader: "varying vec2 p; varying vec4 at; void main() { p = position.xy; at = projectionMatrix * modelViewMatrix * vec4(position, 1.0); gl_Position = at; }",
    fragmentShader: /* glsl */ `
      varying vec2 p; varying vec4 at; uniform sampler2D uSeen; uniform float uStrength; uniform vec2 uMiddle, uHalf;
      void main() {
        float r = length(p) / ${LENS.toFixed(3)};
        /* Pale glass, denser toward the rim. */
        float edge = smoothstep(0.55, 1.0, r);
        vec4 c = vec4(vec3(0.62, 0.82, 1.0), 0.10 + 0.24 * edge * edge);
        if (uStrength > 0.0) {
          vec2 q = (at.xy / at.w - uMiddle) / uHalf;
          /* Strongest in the middle, as in a thick lens; the colours part a little at the rim. */
          q *= 1.0 - 0.16 * uStrength * (1.0 - dot(q, q));
          vec2 part = q * 0.010 * edge * uStrength;
          vec4 a = texture2D(uSeen, 0.5 + 0.5 * q), b = texture2D(uSeen, 0.5 + 0.5 * (q - part)), d = texture2D(uSeen, 0.5 + 0.5 * (q + part));
          vec3 seen = vec3(b.r, a.g, d.b) / max(vec3(b.a, a.a, d.a), 0.001);
          seen = mix(seen, seen * vec3(0.62, 0.76, 1.0), 0.15 + 0.6 * edge * edge);
          float on = a.a * smoothstep(0.0, 0.06, uStrength);
          c = vec4(mix(c.rgb, seen, on), max(c.a, on));
        }
        /* One long reflection and a short one beside it. */
        float s = p.x * 0.62 + p.y * 0.78;
        float shine = smoothstep(0.045, 0.03, abs(s - 0.23)) + 0.6 * smoothstep(0.014, 0.006, abs(s - 0.155));
        shine *= smoothstep(0.98, 0.86, r) * (0.42 - 0.24 * uStrength);
        c = vec4(mix(c.rgb, vec3(1.0), shine), max(c.a, shine));
        gl_FragColor = c;
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });

/** The toes that hold the handle: out of the front of the paw, round under it, and closed behind. They only bend one way, along the handle's `x`. */
export class Toes {
  readonly group = new Group();
  private parts: ReturnType<typeof build>;

  constructor(rig: Rig) {
    this.parts = build(rig, this.group);
    const { add, materials } = this.parts, round = 3.5, ring = 0.148, thick = 0.056;
    const each = [-0.125, 0, 0.125].map((x, i) => {
      const from = 0.5 + 0.12 * (i === 1 ? 1 : 0), at = (a: number) => [x, ring * Math.sin(a), ring * Math.cos(a)] as const;
      return [
        // Turned so that it begins above the front and runs down and back.
        new TorusGeometry(ring, thick, 12, 28, round).rotateY(Math.PI / 2).rotateX(-Math.PI / 2 - from + Math.PI / 2 + round).translate(x, 0, 0),
        new SphereGeometry(thick, 16, 12).translate(...at(from)),
        new SphereGeometry(thick, 16, 12).translate(...at(from - round)),
      ];
    });
    add(each.flat(), materials.joint);
    this.group.visible = false;
    rig.legL.wrist.add(this.group);
  }

  dispose() {
    this.group.removeFromParent();
    this.parts.dispose();
  }
}

/** A finger to point with. It slides out of the middle toe of the near paw. */
export class Finger {
  /** From the wrist, the finger points this much lower than the toes. */
  static readonly slope = 0.5;
  readonly group = new Group();
  private parts: ReturnType<typeof build>;

  constructor(rig: Rig) {
    this.parts = build(rig, this.group);
    const { add, materials } = this.parts;
    const along = (g: BufferGeometry) => g.rotateX(Math.PI / 2);
    add([along(new CylinderGeometry(0.048, 0.054, 0.3, 24)).translate(0, 0, 0.0)], materials.joint);
    add([along(new CylinderGeometry(0.06, 0.06, 0.035, 28)).translate(0, 0, -0.02), along(new CylinderGeometry(0.057, 0.06, 0.03, 28)).translate(0, 0, 0.145)], materials.metal);
    add([along(lathe([[0, -0.002], [0.055, -0.002], [0.057, 0.05], [0.052, 0.1], [0.036, 0.138], [0.015, 0.154], [0, 0.156]], 28)).translate(0, 0, 0.158), new SphereGeometry(0.01, 6, 4)], materials.tuft);
    this.group.visible = false;
    this.group.rotation.x = Finger.slope;
    rig.legR.wrist.add(this.group);
  }

  /** 0 put away, 1 out. */
  set(out: number) {
    this.group.visible = out > 0.01;
    const far = 0.04 + 0.4 * out;
    this.group.position.set(0, -Math.sin(Finger.slope) * far, Math.cos(Finger.slope) * far);
  }

  dispose() {
    this.group.removeFromParent();
    this.parts.dispose();
  }
}
