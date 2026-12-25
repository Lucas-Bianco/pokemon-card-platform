import { useEffect, useRef, useState } from "react";

import type { CardSearchResult, Price } from "../api/types";
import { finishLabel, formatMoney } from "../lib/format";
import { printingsOf } from "../lib/printings";
import CardArt from "./CardArt";
import CardSearch from "./CardSearch";

type Side = "give" | "get";

interface Line {
  key: number;
  side: Side;
  card: Pick<CardSearchResult, "id" | "name" | "number" | "set_name" | "image_small">;
  copies: number;
  /** Null until a printing is chosen or there is only one sensible one. */
  variant: string | null;
}

type Prices = Record<string, Price[] | "loading" | "failed">;

const SAVED_KEY = "cardplatform_trade";
const TITLES: Record<Side, string> = { give: "You give", get: "You get" };

function readSaved(): Line[] {
  try {
    const lines: unknown = JSON.parse(localStorage.getItem(SAVED_KEY) ?? "[]");
    return Array.isArray(lines) ? lines.filter((l) => l?.card?.id && l.copies > 0) : [];
  } catch {
    return [];
  }
}

/** The printing to start from: the regular one, or the only thing like it. */
function standard(prices: Price[]): string | null {
  const plain = prices.find((p) => p.variant === "normal")
    ?? prices.find((p) => !p.variant.toLowerCase().includes("reverse"))
    ?? prices[0];
  return plain?.variant ?? null;
}

const chosen = (line: Line, prices: Prices): Price | null => {
  const known = prices[line.card.id];
  if (!Array.isArray(known)) return null;
  const variant = line.variant ?? standard(known);
  return known.find((p) => p.variant === variant) ?? null;
};

// Added in whole cents, so that many small prices cannot drift.
const cents = (line: Line, prices: Prices): number | null => {
  const market = chosen(line, prices)?.market;
  return market == null ? null : Math.round(market * 100) * line.copies;
};

/** Two sides of a trade, what each sells for, and the difference. It changes nothing in
 *  the collection, and a card without a price is named, never counted as nothing. */
export default function TradeCheck() {
  const [lines, setLines] = useState<Line[]>(readSaved);
  const [prices, setPrices] = useState<Prices>({});
  const [adding, setAdding] = useState<Side | null>(null);
  const asked = useRef(new Set<string>());

  useEffect(() => {
    try {
      localStorage.setItem(SAVED_KEY, JSON.stringify(lines));
    } catch {
      /* Only means the trade is gone after closing the app. */
    }
  }, [lines]);

  function load(id: string) {
    asked.current.add(id);
    setPrices((prev) => ({ ...prev, [id]: "loading" }));
    printingsOf(id)
      .then((found) => setPrices((prev) => ({ ...prev, [id]: found })))
      .catch(() => setPrices((prev) => ({ ...prev, [id]: "failed" })));
  }

  useEffect(() => {
    lines.forEach(({ card }) => {
      if (!asked.current.has(card.id)) load(card.id);
    });
  }, [lines]);

  function add(side: Side, card: CardSearchResult) {
    setLines((prev) => {
      const key = Math.max(0, ...prev.map((l) => l.key)) + 1;
      const { id, name, number, set_name, image_small } = card;
      return [...prev, { key, side, card: { id, name, number, set_name, image_small }, copies: 1, variant: null }];
    });
    setAdding(null);
  }

  const change = (key: number, values: Partial<Line>) =>
    setLines((prev) => prev.map((l) => (l.key === key ? { ...l, ...values } : l)));

  const sum = (side: Side) =>
    lines.filter((l) => l.side === side).reduce((total, l) => total + (cents(l, prices) ?? 0), 0);
  const waiting = lines.some((l) => prices[l.card.id] === undefined || prices[l.card.id] === "loading");
  const unpriced = lines.filter((l) => cents(l, prices) === null).map((l) => l.card.name);
  const dates = lines.flatMap((l) => chosen(l, prices)?.source_updated_at ?? []).sort();
  const gap = sum("get") - sum("give");
  const both = lines.some((l) => l.side === "give") && lines.some((l) => l.side === "get");

  let verdict = "Add the cards on each side";
  if (both && waiting) verdict = "Looking up prices…";
  else if (both && unpriced.length === lines.length) verdict = "None of these cards has a price";
  else if (both && gap === 0) verdict = "Both sides are worth the same";
  else if (both) verdict = `${gap > 0 ? "You get" : "You give"} ${formatMoney(Math.abs(gap) / 100)} more`;

  return (
    <section className="trade">
      <div className="trade-verdict" role="status">
        <h2>{verdict}</h2>
        {!waiting && unpriced.length > 0 && (
          <p className="tray-warning">Not counted, because there is no price: {unpriced.join(", ")}.</p>
        )}
        {dates.length > 0 && (
          <p className="muted small">
            TCGplayer market prices for ungraded cards, the oldest from {dates[0]}. Wear and grades change what a card is worth.
          </p>
        )}
      </div>

      <div className="trade-sides">
        {(["give", "get"] as const).map((side) => (
          <section className="trade-side" key={side} aria-label={TITLES[side]}>
            <header>
              <h3>{TITLES[side]}</h3>
              {lines.some((l) => l.side === side && cents(l, prices) !== null) && (
                <strong>{formatMoney(sum(side) / 100)}</strong>
              )}
            </header>
            <ul>
              {lines.filter((l) => l.side === side).map((line) => (
                <TradeLine
                  key={line.key}
                  line={line}
                  prices={prices}
                  onChange={(values) => change(line.key, values)}
                  onRemove={() => setLines((prev) => prev.filter((l) => l.key !== line.key))}
                  onRetry={() => load(line.card.id)}
                />
              ))}
            </ul>
            {adding === side ? (
              <div className="trade-search">
                <CardSearch disabled={false} placeholder="Type the card's name" onPick={(_id, card) => add(side, card)} />
                <button className="link" onClick={() => setAdding(null)}>Cancel</button>
              </div>
            ) : (
              <button onClick={() => setAdding(side)}>
                {side === "give" ? "Add a card you give" : "Add a card you get"}
              </button>
            )}
          </section>
        ))}
      </div>
      {lines.length > 0 && (
        <button className="link" onClick={() => setLines([])}>Start over</button>
      )}
    </section>
  );
}

function TradeLine({
  line, prices, onChange, onRemove, onRetry,
}: {
  line: Line;
  prices: Prices;
  onChange: (values: Partial<Line>) => void;
  onRemove: () => void;
  onRetry: () => void;
}) {
  const { card, copies } = line;
  const known = prices[card.id];
  const value = cents(line, prices);
  return (
    <li className="trade-line">
      <CardArt src={card.image_small} name={card.name} />
      <div>
        <p><strong>{card.name}</strong></p>
        <p className="muted small">{card.set_name}, number {card.number}</p>
      </div>
      <p className="trade-price">
        {value !== null ? formatMoney(value / 100) : known === "failed" ? "Not loaded" : Array.isArray(known) ? "No price" : "…"}
      </p>
      <div className="trade-options">
        {Array.isArray(known) && known.length > 1 && (
          <select
            aria-label={`Printing of ${card.name}`}
            value={line.variant ?? standard(known) ?? ""}
            onChange={(e) => onChange({ variant: e.target.value })}
          >
            {known.map((p) => <option key={p.variant} value={p.variant}>{finishLabel(p.variant)}</option>)}
          </select>
        )}
        <select
          aria-label={`Copies of ${card.name}`}
          value={copies}
          onChange={(e) => onChange({ copies: Number(e.target.value) })}
        >
          {Array.from({ length: Math.max(10, copies) }, (_, i) => i + 1).map((n) => (
            <option key={n} value={n}>{n === 1 ? "1 copy" : `${n} copies`}</option>
          ))}
        </select>
        {known === "failed" && <button className="link" onClick={onRetry}>Try again</button>}
        <button className="link" aria-label={`Remove ${card.name}`} onClick={onRemove}>Remove</button>
      </div>
    </li>
  );
}
