import {
  BackSide,
  Color,
  DirectionalLight,
  Group,
  Mesh,
  MeshBasicMaterial,
  PCFShadowMap,
  PlaneGeometry,
  PMREMGenerator,
  Scene,
  ShaderMaterial,
  ShadowMaterial,
  SphereGeometry,
  type WebGLRenderer,
} from "three";
import type { FoxLook } from "./look";

/** Softboxes and cards around the fox, baked into the reflections. No image files. */
export function studioEnvironment(renderer: WebGLRenderer, { room: walls }: FoxLook) {
  const scene = new Scene();
  const things: { geometry: { dispose(): void }; material: { dispose(): void } }[] = [];
  const room = new Mesh(
    new SphereGeometry(20, 32, 16),
    new ShaderMaterial({
      side: BackSide,
      uniforms: { floorC: { value: walls.floor }, wall: { value: walls.wall }, top: { value: walls.top } },
      vertexShader: "varying vec3 p; void main() { p = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
      fragmentShader: /* glsl */ `varying vec3 p; uniform vec3 floorC, wall, top; void main() {
        vec3 c = mix(wall, top, smoothstep(0.0, 0.9, p.y)); c = mix(c, floorC, smoothstep(0.05, -0.3, p.y));
        gl_FragColor = vec4(c, 1.0); }`,
    }),
  );
  scene.add(room);
  things.push(room);
  const card = (w: number, h: number, x: number, y: number, z: number, power: number, tint = "#ffffff") => {
    const m = new Mesh(new PlaneGeometry(w, h), new MeshBasicMaterial({ color: new Color(tint).multiplyScalar(power), side: 2 }));
    m.position.set(x, y, z);
    m.lookAt(0, 1.5, 0);
    scene.add(m);
    things.push(m);
  };
  card(7, 7, -7, 9, 6, 7, "#fff8f0"); // main softbox, upper left
  card(2, 9, 10, 4, 2, 5, "#eaf3ff"); // tall strip, right
  card(9, 2.5, 0, 9, -8, 6); // rim, behind
  card(1.6, 5, -9, 2.5, 3, 2.2, "#e6f0ff");
  const generator = new PMREMGenerator(renderer);
  const target = generator.fromScene(scene, 0.02);
  generator.dispose();
  things.forEach((t) => (t.geometry.dispose(), t.material.dispose()));
  return target;
}

/** The key light, the floor shadow it casts, and the darker contact right under the fox. */
export function studioFloor(renderer: WebGLRenderer, shadowSize: number) {
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = PCFShadowMap;
  const group = new Group();

  const key = new DirectionalLight();
  key.position.set(-3.4, 8.6, 5);
  key.target.position.set(0, 1.6, 0);
  key.castShadow = true;
  key.shadow.mapSize.set(shadowSize, shadowSize);
  Object.assign(key.shadow.camera, { left: -3.1, right: 3.1, top: 3.3, bottom: -3.3, near: 2, far: 18 });
  key.shadow.radius = 4;
  key.shadow.bias = -0.0004;
  key.shadow.normalBias = 0.06;
  const rim = new DirectionalLight();
  rim.position.set(5, 5, -5);
  group.add(key, key.target, rim, rim.target);

  const cast = new Mesh(new PlaneGeometry(16, 16), new ShadowMaterial());
  // Let the shadow run out softly instead of ending in an outline.
  cast.material.onBeforeCompile = (shader) => {
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nvarying vec2 vFloor;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvFloor = position.xy;");
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", "#include <common>\nvarying vec2 vFloor;")
      .replace("#include <tonemapping_fragment>", "gl_FragColor.a *= 1.0 - smoothstep(1.4, 4.2, length(vFloor));\n#include <tonemapping_fragment>");
  };
  cast.rotation.x = -Math.PI / 2;
  cast.receiveShadow = true;
  const contact = new Mesh(
    new PlaneGeometry(9, 9),
    new ShaderMaterial({
      transparent: true,
      depthWrite: false,
      uniforms: { uColor: { value: new Color() }, uStrength: { value: 0 } },
      vertexShader: "varying vec2 p; void main() { p = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
      fragmentShader: /* glsl */ `varying vec2 p; uniform vec3 uColor; uniform float uStrength;
        float blob(vec2 c, vec2 r, float soft) { return smoothstep(1.0 + soft, 1.0 - soft, length((p - c) / r)); }
        void main() {
          vec2 q = p;
          float wide = exp(-pow(length((q - vec2(0.1, 0.5)) / vec2(1.4, 1.9)), 2.0) * 1.3) * 0.34;
          float under = blob(vec2(0.0, 0.6), vec2(0.72, 0.85), 0.45) * 0.34;
          /* Back feet, near front paw, far front paw. */
          float paws = max(max(blob(vec2(0.62, -0.12), vec2(0.2, 0.48), 0.6), blob(vec2(-0.62, -0.12), vec2(0.2, 0.48), 0.6)),
            max(blob(vec2(0.33, -0.42), vec2(0.18, 0.26), 0.6), blob(vec2(-0.33, -0.51), vec2(0.18, 0.26), 0.6))) * 0.5;
          float a = 1.0 - (1.0 - wide) * (1.0 - under) * (1.0 - paws);
          /* A little noise so the long soft falloff does not show steps. */
          float n = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453) - 0.5;
          gl_FragColor = vec4(uColor, a <= 0.002 ? 0.0 : a * uStrength + n / 90.0 * smoothstep(0.0, 0.05, a));
        }`,
    }),
  );
  contact.rotation.x = -Math.PI / 2;
  contact.position.y = 0.002;
  contact.renderOrder = 1;
  group.add(cast, contact);
  return {
    group,
    contact,
    paint(look: FoxLook) {
      key.color.set(look.key.color);
      key.intensity = look.key.power;
      rim.color.set(look.rim.color);
      rim.intensity = look.rim.power;
      cast.material.color.set(look.shadow.color);
      cast.material.opacity = look.shadow.cast;
      contact.material.uniforms.uColor.value.set(look.shadow.color).convertLinearToSRGB().multiplyScalar(0.55);
      contact.material.uniforms.uStrength.value = look.shadow.contact;
    },
    dispose() {
      key.dispose();
      rim.dispose();
      for (const { geometry, material } of [cast, contact]) {
        geometry.dispose();
        material.dispose();
      }
    },
  };
}
