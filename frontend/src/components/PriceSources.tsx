import { useEffect, useState } from "react";

import { getCardPrices } from "../api/client";
import type { Price } from "../api/types";
import { finishLabel, formatPrice } from "../lib/format";

interface Props {
  cardId: string;
  /** The price the app uses for this card, or null when it has none. */
  used: Price | null;
}

const NAMES: Record<string, string> = { tcgplayer: "TCGplayer", cardmarket: "Cardmarket" };

/** Dollars and euros are never converted, so a gap only counts when it is too big for
 *  any exchange rate between them (a euro has stayed under $1.50 for over a decade). */
const FAR_APART = 1.5;

export function farApart(a: Price | null, b: Price | undefined): boolean {
  if (!a?.market || !b?.market) return false;
  const [low, high] = a.market < b.market ? [a.market, b.market] : [b.market, a.market];
  return high >= 1 && high / low >= FAR_APART;
}

function day(stamp: string | null): string {
  if (!stamp) return "date unknown";
  const date = new Date(stamp.replace(/\//g, "-") + "T12:00:00");
  return Number.isNaN(date.getTime())
    ? stamp
    : date.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
}

/** Every price we hold for a card, each with its own currency and date, never blended. */
export default function PriceSources({ cardId, used }: Props) {
  const [prices, setPrices] = useState<Price[]>([]);

  useEffect(() => {
    let live = true;
    getCardPrices(cardId)
      .then((p) => live && setPrices(p.filter((x) => x.market !== null)))
      // The headline price is still on the page; there is only nothing to compare.
      .catch(() => live && setPrices([]));
    return () => {
      live = false;
    };
  }, [cardId, used]);

  const isUsed = (p: Price) => p.source === used?.source && p.variant === used?.variant;
  if (!prices.some((p) => !isUsed(p))) return null;

  const cardmarket = prices.find((p) => p.source === "cardmarket");
  const rows = [...prices].sort((a, b) => Number(isUsed(b)) - Number(isUsed(a)));

  return (
    <section className="price-sources">
      <h3>Compare prices</h3>
      <ul>
        {rows.map((p) => (
          <li key={`${p.source}-${p.variant}`}>
            <span>
              {NAMES[p.source] ?? p.source}
              {p.source !== "cardmarket" && `, ${finishLabel(p.variant).toLowerCase()}`}
              <small>
                {day(p.source_updated_at)}
                {isUsed(p) && ", the price this app uses"}
              </small>
            </span>
            <strong>{formatPrice(p.market, p.currency)}</strong>
          </li>
        ))}
      </ul>
      {cardmarket && farApart(used, cardmarket) && (
        <p className="price-gap" role="note">
          These sites are far apart, more than dollars and euros explain. Check recent sales before
          you buy or sell.
        </p>
      )}
      {cardmarket && (
        <p className="muted small">
          Cardmarket is a European site. Its price is in euros and covers every printing of the card,
          so it is never added to your total.
        </p>
      )}
    </section>
  );
}
