import { useEffect, useState } from "react";

import { getSetCompletion } from "../api/client";
import { formatMoney, sourceLabel } from "../lib/format";
import type { SetCompletion } from "../api/types";
import CardArt from "./CardArt";

interface Props {
  setId: string;
  onBack: () => void;
  onSelectCard: (cardId: string) => void;
}

export default function SetDetail({ setId, onBack, onSelectCard }: Props) {
  const [data, setData] = useState<SetCompletion | null>(null);
  const [error, setError] = useState(false);
  // "Show only missing" — collapses the checklist to just the gaps, the
  // thing a collector chasing completion actually wants to see. Default off
  // so the full ordered checklist (and its order-sensitive assertions) still
  // renders. Reset when the set changes so a stale filter never carries over.
  const [missingOnly, setMissingOnly] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setError(false);
    // A new set resets the filter so a stale "missing only" never carries
    // over from the set you just left.
    setMissingOnly(false);
    getSetCompletion(setId)
      .then((d) => {
        if (!cancelled) setData(d);
      })
      .catch(() => {
        if (!cancelled) setError(true);
      });
    return () => {
      cancelled = true;
    };
  }, [setId]);

  if (error) {
    return (
      <section className="set-detail">
        <button className="link card-back" onClick={onBack}>← Back</button>
        <p className="error">Couldn't load this set.</p>
      </section>
    );
  }
  if (!data) {
    return (
      <section className="set-detail">
        <button className="link card-back" onClick={onBack}>← Back</button>
        <div className="skeleton skeleton-block" aria-label="Loading set" />
      </section>
    );
  }

  const s = data.summary;
  const pct = Math.round(s.pct_complete * 100);
  const complete = s.missing === 0;

  // Said once for the page rather than under every small pocket.
  const priced = data.cards.filter((c) => !c.owned && c.market !== null);
  const sources = [...new Set(priced.map((c) => sourceLabel(c.source)))];
  const oldest = priced.map((c) => c.source_updated_at).filter(Boolean).sort()[0];
  const priceNote =
    priced.length > 0
      ? `Prices: ${sources.join(" and ")}. ${oldest ? `Oldest is from ${oldest}.` : "Date unknown."}`
      : null;

  return (
    <section className="set-detail">
      <button className="link card-back" onClick={onBack}>← Back</button>

      <div className="set-detail-head">
        {data.image_logo && <img className="set-detail-logo" src={data.image_logo} alt="" />}
        <div>
          <h2>{data.name}</h2>
          <p className="muted small">
            {[data.series, data.release_date?.slice(0, 4)].filter(Boolean).join(", ")}
          </p>
        </div>
      </div>

      <div className="set-detail-summary">
        <p>
          <strong>
            {s.owned} / {s.checklist_size} owned
          </strong>{" "}
          <span className="muted">{pct}%</span>
        </p>
        <p className="set-detail-cost">
          {complete ? (
            "Complete"
          ) : s.est_cost_to_complete === null ? (
            <span className="muted">No prices yet for the cards you need</span>
          ) : (
            <>
              <strong>{formatMoney(s.est_cost_to_complete)}</strong> <span className="muted">to finish, at today's prices</span>
            </>
          )}
        </p>
        <span className="sets-progress" aria-hidden="true">
          <span className="sets-progress-fill" style={{ width: `${pct}%` }} />
        </span>
      </div>

      {!complete && s.est_cost_to_complete !== null && s.unpriced_missing > 0 && (
        <p className="muted small set-detail-unpriced">
          {s.unpriced_missing} missing card{s.unpriced_missing === 1 ? " has" : "s have"} no price yet
          and {s.unpriced_missing === 1 ? "is" : "are"} not in that figure.
        </p>
      )}

      {priceNote && <p className="muted small">{priceNote}</p>}

      {/* The completion action loop: a collector opens a set to see what to
          chase next. "Show only missing" collapses the checklist to just the
          gaps instead of scrolling past every card already owned. Only shown
          when there's something to filter to (a complete set has no gaps). */}
      {!complete && (
        <label className="checklist-filter">
          <input
            type="checkbox"
            checked={missingOnly}
            onChange={(e) => setMissingOnly(e.target.checked)}
          />
          <span>Show only missing ({s.missing})</span>
        </label>
      )}

      <ul className="checklist binder-sheet">
        {(missingOnly ? data.cards.filter((c) => !c.owned) : data.cards).map((c) => (
          <li key={c.card_id}>
            <button
              className={`checklist-tile pocket${c.owned ? "" : " is-missing"}`}
              title={[c.name, c.rarity].filter(Boolean).join(", ")}
              onClick={() => onSelectCard(c.card_id)}
            >
              <span className="sleeve">
                <CardArt src={c.image_small} name={c.name} />
              </span>
              <span className="checklist-name">
                <span className="checklist-num">{c.number}</span> {c.name}
              </span>
              <span className="pocket-price">
                {c.owned ? (
                  <span className="checklist-owned">Owned</span>
                ) : c.market !== null ? (
                  formatMoney(c.market)
                ) : (
                  <span className="unpriced">No price</span>
                )}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}