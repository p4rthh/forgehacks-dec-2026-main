import { type BufferGeometry, CatmullRomCurve3, CylinderGeometry, ExtrudeGeometry, Group, type Material, Mesh, Shape, TorusGeometry, TubeGeometry, Vector2, Vector3 } from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { bevelBox } from "../gadgets";
import type { Rig } from "../rig";

/** From the grip: the end of the barrel, a point further back along it, and where the empty cases come out. */
const MUZZLE = new Vector3(0, 0.16, 1.12), BREECH = new Vector3(0, 0.16, 0), PORT = new Vector3(0.12, 0.24, 0.12);

/** Two compact machine guns from the same workshop as the projector: dark glass, brushed metal, one line of light. */
export class Guns {
  /** The far one, then the near one. */
  readonly pair = [new Group(), new Group()] as const;
  private geometries: BufferGeometry[] = [];

  constructor(rig: Rig) {
    const { metal, module, light, joint } = rig.materials;
    const add = (shapes: BufferGeometry[], material: Material, shadow = true) => {
      const one = mergeGeometries(shapes.map((s) => (s.index ? s.toNonIndexed() : s)));
      shapes.forEach((s) => s.dispose());
      this.geometries.push(one);
      for (const gun of this.pair) {
        const mesh = new Mesh(one, material);
        mesh.castShadow = mesh.receiveShadow = shadow;
        gun.add(mesh);
      }
    };
    /** A side view, as [forward, up], given a thickness. */
    const plate = (points: [number, number][], thick: number, bevel: number) =>
      new ExtrudeGeometry(new Shape(points.map(([z, y]) => new Vector2(z, y))), { depth: thick - bevel * 2, bevelEnabled: true, bevelThickness: bevel, bevelSize: bevel, bevelSegments: 2, steps: 1 })
        .translate(0, 0, bevel - thick / 2)
        .rotateY(-Math.PI / 2);
    const tube = (r0: number, r1: number, from: number, to: number, sides: number) => new CylinderGeometry(r1, r0, to - from, sides).rotateX(Math.PI / 2).translate(0, 0.16, (from + to) / 2);

    // The receiver over a raked grip, and the long curved magazine in front of it.
    add(
      [
        plate([[-0.34, 0.06], [-0.36, 0.2], [-0.26, 0.28], [0.36, 0.28], [0.46, 0.2], [0.46, 0.05], [0.08, 0.01], [-0.02, -0.34], [-0.19, -0.31], [-0.13, 0.02]], 0.17, 0.022),
        plate([[0.13, 0.04], [0.3, 0.04], [0.33, -0.2], [0.42, -0.46], [0.25, -0.52], [0.16, -0.24]], 0.11, 0.016),
      ],
      module,
    );
    // Rail, sights, the band across the magazine, the cage round the barrel, and the brake at its end.
    add(
      [
        plate([[-0.28, 0.28], [-0.24, 0.325], [0.4, 0.325], [0.44, 0.28]], 0.07, 0.01),
        bevelBox(0.03, 0.07, 0.05, 0.008).translate(0, 0.35, -0.18),
        bevelBox(0.125, 0.035, 0.2, 0.01).rotateX(-0.12).translate(0, -0.15, 0.24),
        ...[0, 1, 2, 3].map((i) => bevelBox(0.028, 0.028, 0.44, 0.008).translate(0, 0.085, 0).rotateZ((i * Math.PI) / 2 + Math.PI / 4).translate(0, 0.16, 0.66)),
        ...[0.5, 0.66, 0.86].map((z) => new TorusGeometry(0.09, 0.016, 8, 20).translate(0, 0.16, z)),
        tube(0.055, 0.08, 0.95, 1.1, 6),
      ],
      metal,
    );
    // The barrel, and the belt that runs from the magazine up into the side.
    const belt = new CatmullRomCurve3([new Vector3(0.06, -0.12, 0.26), new Vector3(0.17, 0.0, 0.24), new Vector3(0.16, 0.13, 0.2), new Vector3(0.07, 0.2, 0.18)]);
    add([tube(0.05, 0.045, 0.4, 1.0, 16), new TubeGeometry(belt, 14, 0.032, 6)], joint);
    add([-1, 1].flatMap((s) => [bevelBox(0.008, 0.018, 0.5, 0.003).translate(s * 0.087, 0.2, 0.04), bevelBox(0.008, 0.014, 0.1, 0.003).rotateX(1.35).translate(s * 0.058, -0.32, 0.29)]), light, false);
  }

  set shown(on: boolean) {
    this.pair.forEach((gun) => (gun.visible = on));
  }
  get shown() {
    return this.pair[0].visible;
  }

  muzzle = (gun: number, out: Vector3) => this.pair[gun].localToWorld(out.copy(MUZZLE));
  breech = (gun: number, out: Vector3) => this.pair[gun].localToWorld(out.copy(BREECH));
  port = (gun: number, out: Vector3) => this.pair[gun].localToWorld(out.copy(PORT));

  dispose() {
    this.geometries.forEach((g) => g.dispose());
  }
}
