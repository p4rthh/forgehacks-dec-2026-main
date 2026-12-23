/** When everything in the hat throw happens, in seconds of its own clock. It runs on time, never on the scroll. */

/** The flight, from the first letter to the paw, takes this much longer than its curve is written for, in seconds. */
export const FLIGHT_EXTRA = 0.5;
/** A paw closes on the brim, and the blade runs round it. */
export const GRAB = 0.16;
export const LIT = { from: 0.15, to: 0.34 } as const;
/** Off the head, drawn back, held for a blink, and out of the paw. */
export const LIFT = 0.24;
export const WIND = 0.42;
export const COIL = 0.45;
export const THROW = 0.66;
/** At the first letter everything stands still for this long. */
export const HIT = 0.042;
/** In the other paw, and back on the head. The blade goes out with that. */
export const CATCH = 1.63 + FLIGHT_EXTRA;
export const ON = CATCH + 0.22;
/** Stillness, only the cuts burn. Then the blocks slide. */
export const SLIDE = ON + 0.28;
/** The page is let go. */
export const RELEASE = SLIDE + 0.5;
/** Every piece is out of sight by now. */
export const CLEAR = SLIDE + 1.36;
