import { type BufferGeometry, CatmullRomCurve3, ExtrudeGeometry, Group, type Material, Matrix4, Mesh, MeshPhysicalMaterial, type Object3D, Path, Quaternion, Shape, TubeGeometry, Vector2, Vector3 } from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { bevelBox } from "../gadgets";
import type { Rig } from "../rig";
import { EYE, head } from "../shapes";

/** Half the width and height of one glass, and how far each is turned outward round the face. */
const GLASS = { a: 0.4, b: 0.262, wrap: 0.5, slant: 0.17 };
/** How thick the frame is round the glass, and how deep. */
const FRAME = { rim: 0.034, deep: 0.05 };
/** The glass, from its inner lower corner round. The same swept cut as the lens it wears otherwise, but heavier on top. */
const CUT = [[-0.98, -0.12], [-0.86, 0.74], [0.9, 1], [1.05, 0.62], [0.74, -0.7], [-0.3, -1]] as const;

const outline = (side: -1 | 1, more: number) => {
  const all = CUT.map(([x, y]) => new Vector2(side * (x * GLASS.a + Math.sign(x) * more), y * GLASS.b + Math.sign(y) * more));
  return side < 0 ? all.reverse() : all;
};
/** Draws the corners, each rounded off. */
function round<T extends Path>(path: T, corners: Vector2[], radius: number) {
  corners.forEach((c, i) => {
    const toward = (o: Vector2) => c.clone().lerp(o, Math.min(0.45, radius / c.distanceTo(o)));
    const from = toward(corners.at(i - 1)!), to = toward(corners[(i + 1) % corners.length]);
    if (i) path.lineTo(from.x, from.y);
    else path.moveTo(from.x, from.y);
    path.quadraticCurveTo(c.x, c.y, to.x, to.y);
  });
  path.closePath();
  return path;
}

/** Dark sunglasses, cut for its muzzle and ears. They fold. Where they are is decided by whoever holds them. */
export class Shades {
  /** In the space of the skull; the middle of the bridge is its origin. */
  readonly group = new Group();
  /** Where the bridge is when they are worn, and where the paw takes them: the hinge on the side of the free paw. */
  readonly worn = new Vector3();
  readonly hinge = new Vector3();
  private arms: Group[] = [];
  private shine = { value: -9 };
  private glass: MeshPhysicalMaterial;
  private geometries: BufferGeometry[] = [];

  constructor({ materials }: Rig, skull: Object3D) {
    const { module, metal } = materials;
    const add = (shapes: BufferGeometry[], material: Material, parent: Object3D, shadow = true) => {
      const one = mergeGeometries(shapes.map((s) => (s.index ? s.toNonIndexed() : s)));
      shapes.forEach((s) => s.dispose());
      this.geometries.push(one);
      const mesh = new Mesh(one, material);
      mesh.castShadow = mesh.receiveShadow = shadow;
      parent.add(mesh);
      return mesh;
    };
    const turns = [-1, 1].map((side) => new Quaternion().setFromAxisAngle(new Vector3(0, 1, 0), side * GLASS.wrap).multiply(new Quaternion().setFromAxisAngle(new Vector3(0, 0, 1), side * GLASS.slant)));
    const at = new Vector3(EYE.x + 0.03, EYE.y - 0.035, 0.45), m = new Matrix4(), one = new Vector3(1, 1, 1), p = new Vector3();
    // Forward until nothing of the frame is in the face.
    const clear = () => {
      m.compose(at, turns[1], one);
      return Math.min(...round(new Shape(), outline(1, FRAME.rim), 0.09).getSpacedPoints(60).map((o) => head(...p.set(o.x, o.y, -0.02).applyMatrix4(m).toArray())));
    };
    for (let i = 0; i < 60 && clear() < 0.004; i++) at.z += 0.01;
    this.worn.set(0, at.y, at.z);

    const frames: BufferGeometry[] = [], glasses: BufferGeometry[] = [], hinges: BufferGeometry[] = [];
    ([-1, 1] as const).forEach((side, i) => {
      m.compose(p.set(side * at.x, 0, 0), turns[i], one);
      const rim = round(new Shape(), outline(side, FRAME.rim), 0.09);
      rim.holes.push(round(new Path(), outline(side, -0.004).reverse(), 0.07));
      frames.push(new ExtrudeGeometry(rim, { depth: FRAME.deep - 0.028, bevelThickness: 0.014, bevelSize: 0.012, bevelOffset: -0.012, bevelSegments: 3, curveSegments: 8 }).translate(0, 0, 0.004).applyMatrix4(m));
      const pane = new ExtrudeGeometry(round(new Shape(), outline(side, 0.004), 0.07), { depth: 0.012, bevelEnabled: false, curveSegments: 8 }).translate(0, 0, 0.018);
      // It bulges, for the light: a flat one would mirror one lamp all over, or none.
      const places = pane.getAttribute("position"), normals = pane.getAttribute("normal");
      for (let n = 0; n < places.count; n++) {
        if (normals.getZ(n) < 0.5) continue;
        p.set(places.getX(n) * 0.95, places.getY(n) * 1.25, 1).normalize();
        normals.setXYZ(n, p.x, p.y, p.z);
      }
      glasses.push(pane.applyMatrix4(m));
      // From the upper outer corner straight back, past the skull and under the brim.
      const corner = p.set(side * (GLASS.a * 1.02 + FRAME.rim * 0.6), GLASS.b * 0.62, 0.012).applyMatrix4(m).clone();
      const back = new Vector3(side * 0.93, 0.1, -0.22 - at.z), arm = new Group();
      arm.position.copy(corner);
      this.group.add(arm);
      this.arms.push(arm);
      const way = back.sub(corner), long = way.length();
      const bar = bevelBox(0.03, 0.078, long, 0.013).translate(0, 0, long / 2);
      bar.applyQuaternion(new Quaternion().setFromUnitVectors(new Vector3(0, 0, 1), way.normalize()));
      add([bar], module, arm);
      hinges.push(...[0.018, -0.018].map((y) => bevelBox(0.05, 0.012, 0.03, 0.005).translate(corner.x - side * 0.012, corner.y + y, corner.z + 0.004)));
      if (side > 0) this.hinge.copy(corner);
    });
    // Two bars over the bridge of the muzzle: the equals sign of the name, once more.
    const inner = (y: number) => new Vector3(-GLASS.a * 0.93 - FRAME.rim, GLASS.b * y, 0.02).applyMatrix4(m.compose(p.set(at.x, 0, 0), turns[1], one));
    for (const [y, r] of [[0.66, 0.021], [0.2, 0.017]] as const) {
      const end = inner(y);
      frames.push(new TubeGeometry(new CatmullRomCurve3([end.clone().setX(-end.x), new Vector3(0, end.y + 0.022, end.z + 0.035), end]), 16, r, 8));
    }
    add(frames, module, this.group);
    add(hinges, metal, this.group, false);

    this.glass = new MeshPhysicalMaterial({ color: "#04060c", roughness: 0.09, clearcoat: 1, clearcoatRoughness: 0.03, transparent: true, opacity: 0.93, envMapIntensity: 0.8 });
    this.glass.onBeforeCompile = (shader) => {
      shader.uniforms.uShine = this.shine;
      shader.vertexShader = shader.vertexShader.replace("#include <common>", "#include <common>\nvarying vec3 vAt;").replace("#include <begin_vertex>", "#include <begin_vertex>\nvAt = position;");
      shader.fragmentShader = shader.fragmentShader.replace("#include <common>", "#include <common>\nvarying vec3 vAt;\nuniform float uShine;").replace(
        "#include <emissivemap_fragment>",
        /* glsl */ `#include <emissivemap_fragment>
        {
          /* The page's blue comes in from below. */
          totalEmissiveRadiance += vec3(0.012, 0.05, 0.2) * (1.0 - smoothstep(-0.26, 0.1, vAt.y));
          /* A clean cut of light that runs across both glasses: one broad band and a thin one after it. */
          float d = vAt.x + vAt.y * 0.75 - uShine, f = fwidth(d) + 1e-4;
          float band = 1.0 - smoothstep(0.075 - f, 0.075 + f, abs(d)) + 0.7 * (1.0 - smoothstep(0.016 - f, 0.016 + f, abs(d + 0.135)));
          totalEmissiveRadiance += vec3(0.72, 0.86, 1.0) * 0.85 * min(band, 1.0);
        }`,
      );
    };
    add(glasses, this.glass, this.group, false).renderOrder = 3;
    this.group.visible = false;
    skull.add(this.group);
  }

  /** 1 open, 0 folded flat behind the glasses. The arm by the paw lags: it is the one that is flicked. */
  open(far: number, near: number) {
    this.arms[0].rotation.y = -1.5 * (1 - far);
    this.arms[1].rotation.y = 1.62 * (1 - near);
  }
  /** Where the light is on its way across: 0 before it, 1 past it. */
  glint(k: number) {
    this.shine.value = -1.25 + 2.6 * k;
  }

  dispose() {
    this.group.removeFromParent();
    this.geometries.forEach((g) => g.dispose());
    this.glass.dispose();
  }
}
