import { getCardPrices, refreshPrice } from "../api/client";
import type { Price } from "../api/types";

/** Every printing TCGplayer lists for a card, with its price in dollars. */
export async function printingsOf(cardId: string): Promise<Price[]> {
  const listed = async () => {
    const prices = await getCardPrices(cardId);
    return Array.isArray(prices) ? prices.filter((p) => p.source === "tcgplayer") : [];
  };
  const known = await listed();
  if (known.length > 0) return known;
  // Most cards have no price on file until someone looks, and the printings come with it.
  await refreshPrice(cardId, "normal");
  return listed();
}
