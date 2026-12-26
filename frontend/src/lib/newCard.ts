// Notices when a new card lies still in front of the camera, so nobody has to tap.
// The limits were measured on 60 of the saved scans, shrunk to this size (2026-12-26).
// Average change of a cell between two looks: a steady hand 1 to 3, a hand that drifts 1%
// of the card 3 to 9, a card on the move 7 to 37. Between two different cards: 16 or more
// for 95 of 100 pairs. Not tried on many real stacks yet.
export const LOOK_WIDTH = 24;
export const LOOK_HEIGHT = 34;
export const LOOK_EVERY_MS = 150;
const STILL = 8;
const CHANGED = 16;
/** Looks in a row that must hardly differ. */
const STILL_LOOKS = 2;

/** A tiny grey picture without its overall brightness, so a cloud is not a new card. */
export function glance(rgba: ArrayLike<number>): Float32Array {
  const cells = new Float32Array(rgba.length / 4);
  let sum = 0;
  for (let i = 0, p = 0; i < cells.length; i++, p += 4) {
    cells[i] = 0.299 * rgba[p] + 0.587 * rgba[p + 1] + 0.114 * rgba[p + 2];
    sum += cells[i];
  }
  const mean = sum / cells.length;
  return cells.map((cell) => cell - mean);
}

function change(a: Float32Array, b: Float32Array): number {
  let sum = 0;
  for (let i = 0; i < a.length; i++) sum += Math.abs(a[i] - b[i]);
  return sum / a.length;
}

/** `look` is given each glance and says whether to take the photo now; `took` tells it
 *  that the photo was taken. The view must change a lot after a photo before the next
 *  one: a hand laying down a second copy of the same card counts, resting does not. */
export function newCardWatch() {
  let before: Float32Array | null = null;
  let taken: Float32Array | null = null;
  let changed = true;
  let still = 0;
  return {
    look(now: Float32Array): boolean {
      still = before && change(before, now) < STILL ? still + 1 : 0;
      before = now;
      if (taken && change(taken, now) > CHANGED) changed = true;
      return changed && still >= STILL_LOOKS;
    },
    took(): void {
      taken = before;
      changed = false;
    },
  };
}
