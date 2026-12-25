import { Vector3 } from "three";
import type { Rig } from "@/fox/rig";
import { Spring } from "@/fox/spring";

/** The ornament of the hat may be out flying when a field is clicked. This lets it fly home instead of jumping. */
export class FlyHome {
  /** How far out it is on the way home, 0 on the hat. */
  private way = new Spring(0, 1.1, 1);
  /** Where the fox last put it. */
  private last = { away: 0, at: new Vector3(), yaw: 0, roll: 0 };
  /** Where it was when the way home began. */
  private from = { at: new Vector3(), yaw: 0, roll: 0 };
  private put: Rig["drone"];

  /** Make it before the fox: it takes note of where the fox sends the ornament. */
  constructor(rig: Rig) {
    const { last } = this, put = (this.put = rig.drone.bind(rig));
    rig.drone = (away, at, yaw, roll) => {
      last.away = away;
      last.at.copy(at);
      last.yaw = yaw;
      last.roll = roll;
      put(away, at, yaw, roll);
    };
  }

  /** Call it before the fox stops what it is doing. Already on its way home, it just goes on. */
  start() {
    const { way, last, from } = this;
    if (way.value > 0 || last.away <= 0) return;
    way.value = last.away;
    way.velocity = 0;
    from.at.copy(last.at);
    from.yaw = last.yaw;
    from.roll = last.roll;
  }

  /** Runs after the fox has posed itself. */
  update(dt: number) {
    const { way, from } = this;
    if (way.value <= 0) return;
    way.step(dt);
    if (way.value < 0.002) way.value = way.velocity = 0;
    this.put(way.value, from.at, from.yaw, from.roll);
  }
}
