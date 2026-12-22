type Rgb = readonly [number, number, number];

/** The colours and light of the fox and its studio. Its shape and movement never depend on these. */
export type FoxLook = {
  shell: string;
  /** Mask, chest and the end of the tail. */
  pale: string;
  /** Legs, feet and ear tips. */
  dark: string;
  innerEar: string;
  nose: string;
  /** Rubber joints. */
  joint: string;
  coat: string;
  /** Inside of the turned-up collar. */
  lining: string;
  hat: string;
  /** The band round the hat. */
  band: string;
  /** Brushed metal: the eyepiece, the ear mounts, the pistons. */
  metal: string;
  /** The one light colour. Every line and lamp uses it, until a scan turns them blue. */
  line: string;
  /** The eyes at rest. They turn the colour of the scan while it reads. */
  iris: string;
  /** The rays, the line they draw, and the hologram: has to show against the page. */
  beam: string;
  /** What the shell reflects around the lamps, as linear light. */
  room: { floor: Rgb; wall: Rgb; top: Rgb };
  /** How much of the room's light reaches the fox. */
  ambient: number;
  key: { color: string; power: number };
  rim: { color: string; power: number };
  /** Colour picked up where parts shade each other. */
  bounce: Rgb;
  shadow: { color: string; cast: number; contact: number };
};

/** A white fox in an amber coat, made for the cobalt page. The page's own colours are at the top of home.module.css. */
export const ARCTIC: FoxLook = {
  shell: "#dfe6f2",
  pale: "#ffffff",
  dark: "#232a3d",
  innerEar: "#1c2233",
  nose: "#161a26",
  joint: "#1a2031",
  coat: "#f2a51f",
  lining: "#1a2340",
  hat: "#f2a51f",
  band: "#1a2340",
  metal: "#aab4c8",
  line: "#d6f1ff",
  iris: "#ffb32e",
  beam: "#a5cdff",
  room: { floor: [0.2, 0.25, 0.42], wall: [0.36, 0.42, 0.6], top: [0.66, 0.72, 0.9] },
  ambient: 0.92,
  bounce: [0.62, 0.76, 1],
  key: { color: "#fff6e8", power: 2.3 },
  rim: { color: "#bcd4ff", power: 2.6 },
  shadow: { color: "#04103a", cast: 0.3, contact: 0.8 },
};
