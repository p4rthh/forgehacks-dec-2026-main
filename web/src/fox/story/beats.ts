/** When everything in the attack happens, in seconds of its own clock. It runs on time, never on the scroll. */
export const ROUNDS = 44;
const FIRST = 0.52, LAST = 1.86;
/** One gun, then the other, faster and faster. */
export const SHOTS: readonly number[] = Array.from({ length: ROUNDS }, (_, i) => FIRST + (LAST - FIRST) * (i / (ROUNDS - 1)) ** 0.72);
/** 0 is the far gun, 1 the near one. */
export const gunOf = (shot: number) => shot % 2;
/** Seconds a bullet is in the air. */
export const FLIGHT = 0.1;
/** Both guns click on nothing. */
export const EMPTY = LAST + 0.12;
export const RUPTURE = LAST + FLIGHT + 0.2;
/** The guns are back in the coat, and the page is let go. */
export const RELEASE = RUPTURE + 0.52;
/** Every piece is out of sight by now. */
export const CLEAR = RUPTURE + 1.55;
export const FIRE = { from: FIRST, to: LAST } as const;
