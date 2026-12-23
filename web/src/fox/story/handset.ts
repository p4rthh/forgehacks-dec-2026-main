import { type BufferGeometry, CylinderGeometry, Group, type Material, Mesh, MeshBasicMaterial, MeshStandardMaterial, type Object3D, Vector3 } from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { bevelBox } from "../gadgets";
import type { Rig } from "../rig";
import { mix, smooth } from "./ease";
import { GLOW } from "./script";

/** Where the fox holds it, in the space of the chest, and how far its top leans away: the screen faces its eyes. */
export const HELD = { at: new Vector3(0, 0.94, 1.88), lean: 0.78 };

/** The fox's own phone: a pale back, so that it is seen against the paws, and a lit screen. */
export class Handset {
  readonly group = new Group();
  readonly color: [number, number, number] = [0, 0, 0];
  private screen = new MeshBasicMaterial({ toneMapped: false });
  private shell = new MeshStandardMaterial({ color: "#dfe7fb", metalness: 0.25, roughness: 0.32 });
  private geometries: BufferGeometry[] = [];

  constructor(rig: Rig, parent: Object3D) {
    const { metal, module, light, joint } = rig.materials;
    const add = (shapes: BufferGeometry[], material: Material, shadow = true) => {
      const one = mergeGeometries(shapes.map((s) => (s.index ? s.toNonIndexed() : s)));
      shapes.forEach((s) => s.dispose());
      this.geometries.push(one);
      const mesh = new Mesh(one, material);
      mesh.castShadow = mesh.receiveShadow = shadow;
      this.group.add(mesh);
    };
    // Its back is to the reader. The screen looks at the fox.
    add([bevelBox(0.66, 1.24, 0.07, 0.03)], metal);
    add([bevelBox(0.61, 1.19, 0.03, 0.014).translate(0, 0, 0.032)], this.shell);
    add([bevelBox(0.25, 0.25, 0.04, 0.016).translate(-0.12, 0.38, 0.05)], module);
    add([[-0.17, 0.43], [-0.07, 0.33]].map(([x, y]) => new CylinderGeometry(0.043, 0.043, 0.03, 20).rotateX(Math.PI / 2).translate(x, y, 0.078)), joint);
    add([bevelBox(0.018, 0.34, 0.008, 0.003).translate(0.2, 0.3, 0.05)], light, false);
    add([bevelBox(0.58, 1.14, 0.01, 0.003).translate(0, 0, -0.036)], this.screen, false);
    this.group.position.copy(HELD.at);
    this.group.rotation.x = HELD.lean;
    parent.add(this.group);
    this.group.visible = false;
  }

  /** The colour of the screen at a moment of the film. */
  glow(t: number) {
    let last: readonly number[] = GLOW[0].color;
    this.color.splice(0, 3, ...(last as [number, number, number]));
    for (const { at, color } of GLOW) {
      const k = smooth(at, at + 0.35, t);
      if (k <= 0) break;
      for (let i = 0; i < 3; i++) this.color[i] = mix(last[i], color[i], k);
      last = color;
    }
    this.screen.color.setRGB(...this.color).multiplyScalar(1.5);
  }

  dispose() {
    this.group.removeFromParent();
    this.geometries.forEach((g) => g.dispose());
    this.screen.dispose();
    this.shell.dispose();
  }
}
