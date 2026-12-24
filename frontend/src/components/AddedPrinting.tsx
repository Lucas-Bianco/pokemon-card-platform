import { useEffect, useState } from "react";

import { changePrinting, getCardPrices, refreshPrice } from "../api/client";
import type { Price } from "../api/types";
import { finishLabel, formatPrice } from "../lib/format";
import type { AddedCard } from "./ScanResult";

async function printingsOf(cardId: string): Promise<Price[]> {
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

/** Asked while the card is still in hand, and only when it comes in more than one
 *  printing. Answering is optional: the card is already saved, and "Check printings"
 *  asks again later. */
export default function AddedPrinting({
  added,
  onAnswer,
}: {
  added: AddedCard;
  onAnswer: (added: AddedCard) => void;
}) {
  const { cardId, itemId, quantity, restChecked } = added;
  const [prices, setPrices] = useState<Price[]>([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(false);

  useEffect(() => {
    if (!cardId) return;
    let live = true;
    printingsOf(cardId)
      .then((p) => live && setPrices(p))
      .catch(() => {
        /* Nothing to choose from now; it is asked again later. */
      });
    return () => {
      live = false;
    };
  }, [cardId]);

  if (prices.length < 2) return null;

  const listed = prices.map((p) => p.variant);
  const plain = listed.filter((v) => !v.toLowerCase().includes("reverse"));
  // A card that only comes as a holo is saved as "normal"; keep it that way.
  const standard = !listed.includes("normal") && plain.length === 1 ? plain[0] : "normal";

  async function answer(printing: string) {
    setSaving(true);
    setError(false);
    try {
      const variant = printing === standard ? "normal" : printing;
      const item = await changePrinting(itemId, variant, quantity, restChecked);
      onAnswer({ ...added, itemId: item.id, printing });
    } catch {
      setError(true);
      setSaving(false);
    }
  }

  return (
    <div className="added-printing">
      <h3>{quantity > 1 ? "Which printing are they?" : "Which printing is it?"}</h3>
      <div className="printing-options">
        {prices.map((p) => (
          <button key={p.variant} disabled={saving} onClick={() => void answer(p.variant)}>
            <strong>{finishLabel(p.variant)}</strong>
            <span>{p.market != null ? formatPrice(p.market, "USD") : "No price yet"}</span>
          </button>
        ))}
      </div>
      {listed.some((v) => v.toLowerCase().includes("reverse")) && (
        <p className="muted">On a reverse holo, the card around the picture shines.</p>
      )}
      {error && <p className="error" role="alert">That was not saved. Try again.</p>}
    </div>
  );
}
