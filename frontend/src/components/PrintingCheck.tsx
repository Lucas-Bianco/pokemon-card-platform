import { useCallback, useEffect, useState } from "react";

import { changePrinting, getCardPrices, getPortfolio } from "../api/client";
import type { PortfolioItem, Price } from "../api/types";
import { finishLabel, formatPrice } from "../lib/format";
import CardArt from "./CardArt";

interface Move {
  itemId: number;
  quantity: number;
}

interface Answered {
  item: PortfolioItem;
  label: string;
  /** Copies that changed printing, and the holding they went to. */
  moves: Move[];
}

/** Cards that exist in more than one printing, one at a time. A photo cannot tell a
 *  reverse holo from the regular card, so nothing is assumed: you say, or you skip. */
export default function PrintingCheck({ onDone }: { onDone: () => void }) {
  const [queue, setQueue] = useState<PortfolioItem[] | null>(null);
  const [skipped, setSkipped] = useState(0);
  const [last, setLast] = useState<Answered | null>(null);
  const [undoing, setUndoing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    setQueue(null);
    setSkipped(0);
    setLast(null);
    try {
      setQueue((await getPortfolio()).items.filter((i) => i.printing_unsure));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load your cards.");
    }
  }, []);

  useEffect(() => void load(), [load]);

  async function undo() {
    if (!last) return;
    setUndoing(true);
    try {
      let id = last.item.id;
      for (const move of last.moves) {
        id = (await changePrinting(move.itemId, last.item.variant, move.quantity)).id;
      }
      setQueue((q) => [{ ...last.item, id }, ...(q ?? [])]);
      setLast(null);
    } catch {
      setError("That was not undone. You can change it from the card in your collection.");
    } finally {
      setUndoing(false);
    }
  }

  if (error) {
    return (
      <section className="review">
        <p className="error" role="alert">{error}</p>
        <button className="link" onClick={() => void load()}>Try again</button>
      </section>
    );
  }
  if (queue === null) return <div className="skeleton skeleton-block" aria-label="Loading your cards" />;

  const item = queue[0];
  return (
    <section className="review">
      {item && <p className="muted">{queue.length === 1 ? "Last one" : `${queue.length} to go`}</p>}
      {item ? (
        <Question
          key={item.id}
          item={item}
          onAnswer={(answered) => {
            setLast(answered);
            setQueue(queue.slice(1));
          }}
          onSkip={() => {
            setLast(null);
            setSkipped(skipped + 1);
            setQueue(queue.slice(1));
          }}
        />
      ) : (
        <div className="review-done">
          <h2>{skipped > 0 ? "That is all of them for now" : "Every printing is checked"}</h2>
          <p className="muted">
            {skipped > 0
              ? `You skipped ${skipped}. They will be here when you have the cards in front of you.`
              : "New cards that come in more than one printing will show up here."}
          </p>
          <div className="actions">
            <button className="primary" onClick={onDone}>Go to my cards</button>
            {skipped > 0 && <button onClick={() => void load()}>Check the skipped ones</button>}
          </div>
        </div>
      )}
      {last && (
        <p className="printing-last" role="status">
          <span>{last.item.card_name}: {last.label}</span>
          <button className="link" disabled={undoing} onClick={() => void undo()}>
            {undoing ? "Undoing…" : "Undo"}
          </button>
        </p>
      )}
    </section>
  );
}

function Question({
  item,
  onAnswer,
  onSkip,
}: {
  item: PortfolioItem;
  onAnswer: (answered: Answered) => void;
  onSkip: () => void;
}) {
  const standard = item.printing ?? item.variant;
  const [prices, setPrices] = useState<Price[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [saving, setSaving] = useState(false);
  const [mixed, setMixed] = useState(false);
  // Copies of each printing other than the standard one, which is whatever is left.
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    getCardPrices(item.card_id)
      .then((p) => live && setPrices(p.filter((x) => x.source === "tcgplayer")))
      .catch(() => live && setFailed(true));
    return () => {
      live = false;
    };
  }, [item.card_id]);

  const options = [...new Set([standard, ...(prices ?? []).map((p) => p.variant)])];
  const others = options.filter((v) => v !== standard);
  const counted = others.reduce((n, v) => n + (counts[v] ?? 0), 0);
  const rest = item.quantity - counted;
  const market = (v: string) => prices?.find((p) => p.variant === v)?.market;

  async function save(wanted: Record<string, number>, label: string) {
    setSaving(true);
    setError(null);
    const moves: Move[] = [];
    try {
      let left = item.quantity;
      for (const [variant, quantity] of Object.entries(wanted)) {
        if (variant === standard || quantity < 1) continue;
        const now = await changePrinting(item.id, variant, quantity);
        moves.push({ itemId: now.id, quantity });
        left -= quantity;
      }
      // What stays is confirmed too, so it is not asked about again.
      if (left > 0) await changePrinting(item.id, item.variant, left);
      onAnswer({ item, label, moves });
    } catch {
      setError(
        moves.length > 0
          ? "Only some copies were saved. Check this card in your collection."
          : "That was not saved. Try again.",
      );
      setSaving(false);
    }
  }

  return (
    <>
      <div className="printing-card">
        <CardArt src={item.image_small ?? null} name={item.card_name} />
      </div>
      <div>
        <h2>Which {item.card_name} do you have?</h2>
        <p className="muted">
          {item.set_name}, number {item.card_id.slice(item.card_id.lastIndexOf("-") + 1)}
          {item.quantity > 1 && `, ${item.quantity} copies`}
        </p>
      </div>
      <p>Tilt it under a light. On a reverse holo, the card around the picture shines.</p>
      {error && <p className="error" role="alert">{error}</p>}
      {failed && <p className="error" role="alert">Could not load the printings. Skip this one for now.</p>}
      {prices === null && !failed && <p className="muted" role="status">Loading the printings…</p>}

      {prices !== null && !mixed && (
        <div className="printing-options">
          {options.map((v) => (
            <button
              key={v}
              disabled={saving}
              onClick={() => void save({ [v]: item.quantity }, finishLabel(v))}
            >
              <strong>{finishLabel(v)}</strong>
              <span>{market(v) != null ? formatPrice(market(v)!, "USD") : "No price yet"}</span>
            </button>
          ))}
        </div>
      )}
      {prices !== null && mixed && (
        <div className="printing-counts">
          {others.map((v) => (
            <label key={v}>
              <span>How many are {finishLabel(v).toLowerCase()}?</span>
              <select
                value={counts[v] ?? 0}
                disabled={saving}
                onChange={(e) => setCounts({ ...counts, [v]: Number(e.target.value) })}
              >
                {Array.from({ length: rest + (counts[v] ?? 0) + 1 }, (_, n) => (
                  <option key={n} value={n}>{n}</option>
                ))}
              </select>
            </label>
          ))}
          <p className="muted">
            The other {rest} {rest === 1 ? "is" : "are"} {finishLabel(standard).toLowerCase()}.
          </p>
          <button
            className="primary"
            disabled={saving}
            onClick={() =>
              void save(
                counts,
                [...others, standard]
                  .map((v) => [v === standard ? rest : counts[v] ?? 0, finishLabel(v).toLowerCase()] as const)
                  .filter(([n]) => n > 0)
                  .map(([n, name]) => `${n} ${name}`)
                  .join(", "),
              )
            }
          >
            {saving ? "Saving…" : "Save"}
          </button>
        </div>
      )}
      <div className="actions">
        {prices !== null && item.quantity > 1 && (
          <button className="link" disabled={saving} onClick={() => setMixed(!mixed)}>
            {mixed ? "They are all the same" : "They are not all the same"}
          </button>
        )}
        <button className="link" disabled={saving} onClick={onSkip}>
          Not sure, skip
        </button>
      </div>
    </>
  );
}
