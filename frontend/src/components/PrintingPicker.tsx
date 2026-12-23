import { useEffect, useState } from "react";

import { changePrinting, getCardPrices } from "../api/client";
import type { PortfolioItem, Price } from "../api/types";
import { finishLabel, formatPrice } from "../lib/format";

const USUAL = ["normal", "holofoil", "reverseHolofoil"];

/** Which printing you own. A reverse holo can be worth several times the regular card,
 *  and a photo cannot tell them apart, so only you can say. */
export default function PrintingPicker({
  item,
  onChanged,
}: {
  item: PortfolioItem;
  onChanged: () => Promise<void>;
}) {
  const current = item.printing ?? item.variant;
  const [prices, setPrices] = useState<Price[] | null>(null);
  const [choice, setChoice] = useState(current);
  const [count, setCount] = useState(item.quantity);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    getCardPrices(item.card_id)
      .then((p) => live && setPrices(p.filter((x) => x.source === "tcgplayer")))
      .catch(() => live && setPrices([]));
    return () => {
      live = false;
    };
  }, [item.card_id]);

  useEffect(() => {
    setChoice(current);
    setCount(item.quantity);
  }, [current, item.quantity]);

  if (prices === null) return null;
  const listed = prices.map((p) => p.variant);
  const options = [...new Set([current, ...(listed.length > 0 ? listed : USUAL)])];
  if (options.length < 2) return null;

  async function save() {
    setSaving(true);
    setError(null);
    try {
      await changePrinting(item.id, choice, count);
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "That was not saved. Try again.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="printing">
      <label>
        <span>Printing</span>
        <select value={choice} onChange={(e) => setChoice(e.target.value)} disabled={saving}>
          {options.map((v) => {
            const price = prices.find((p) => p.variant === v)?.market;
            return (
              <option key={v} value={v}>
                {finishLabel(v)}
                {price != null ? `, ${formatPrice(price, "USD")}` : ""}
              </option>
            );
          })}
        </select>
      </label>
      {choice !== current && item.quantity > 1 && (
        <label>
          <span>How many</span>
          <select value={count} onChange={(e) => setCount(Number(e.target.value))} disabled={saving}>
            {Array.from({ length: item.quantity }, (_, i) => item.quantity - i).map((n) => (
              <option key={n} value={n}>
                {n === item.quantity ? `All ${n}` : n}
              </option>
            ))}
          </select>
        </label>
      )}
      {choice !== current && (
        <button className="primary" onClick={() => void save()} disabled={saving}>
          {saving ? "Saving…" : "Save printing"}
        </button>
      )}
      {error && <p className="error">{error}</p>}
    </div>
  );
}
