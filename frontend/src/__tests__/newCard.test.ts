import { expect, it } from "vitest";

import { LOOK_HEIGHT, LOOK_WIDTH, glance, newCardWatch } from "../lib/newCard";

/** A made-up card: `seed` decides its picture, `shake` how far each cell is off. */
function view(seed: number, shake = 0, light = 0): Float32Array {
  const rgba = new Uint8ClampedArray(LOOK_WIDTH * LOOK_HEIGHT * 4);
  for (let i = 0; i < rgba.length; i += 4) {
    const cell = 60 + ((i * 7919 * seed) % 120) + (i % 8 ? shake : -shake) + light;
    rgba.fill(cell, i, i + 4);
  }
  return glance(rgba);
}

function shots(looks: Float32Array[]): number[] {
  const watch = newCardWatch();
  return looks.flatMap((look, i) => {
    if (!watch.look(look)) return [];
    watch.took();
    return [i];
  });
}

it("waits until the card is still", () => {
  expect(shots([view(1), view(2), view(3), view(3), view(3), view(3)])).toEqual([4]);
});

it("takes one photo of a card, however long it lies there or the light changes", () => {
  expect(shots(Array.from({ length: 40 }, (_, i) => view(3, i % 3, i)))).toEqual([2]);
});

it("takes a second copy of the same card, because a hand went over it", () => {
  expect(shots([view(3), view(3), view(3), view(9), view(3), view(3), view(3)])).toEqual([2, 6]);
});

it("keeps asking until the photo is really taken", () => {
  const watch = newCardWatch();
  expect([1, 2, 3, 4].map(() => watch.look(view(3)))).toEqual([false, false, true, true]);
});
