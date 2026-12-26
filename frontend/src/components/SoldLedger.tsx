// Sold-lot ledger (Row 29) — realized gains / the disposal counterpart to the
// vault. A permanent, append-only record of cards you've *sold*. Each lot
// carries its sale price, optional fee, and the cost basis *snapshotted at
// sale time*, so realized P/L is fixed and never recomputed against a holding
// you may have since edited or deleted.
//
// Honest: `proceeds` is always known (a sale has a price); `cost_basis` /
// `realized` are null when no cost basis was recorded at sale time — never a
// fabricated $0. The summary's `total_realized` is over the cost-known subset
// only; lots without a cost basis are counted in `lots_without_cost` and
// excluded from realized, never $0. Mounted unconditionally (you can sell your
// last card), and a holding row's "Log sale" button pre-fills the form via the
// `prefill` prop.
import { useCallback, useEffect, useId, useRef, useState } from "react";

import { addSoldLot, getSoldLots, getSoldSummary, removeSoldLot, restoreToCollection } from "../api/client";
import type { PortfolioItem, SoldLot, SoldSummary } from "../api/types";
import { finishLabel, formatMoney } from "../lib/format";
import CardSearch from "./CardSearch";
import { useToast } from "./Toast";

const VARIANTS = ["normal", "holofoil", "reverseHolofoil", "1stEditionHolofoil", "1stEditionNormal", "unlimitedHolofoil"];

interface Props {
  /** The holding a sale is logged for. */
  prefill?: PortfolioItem | null;
  onPrefillConsumed?: () => void;
  onCollectionChange?: () => void;
}

const EMPTY_FORM = {
  card_id: "",
  variant: "normal",
  quantity: "1",
  sale_price: "",
  sale_fee: "",
  acquired_price: "",
  source: "",
  notes: "",
  sold_at: "",
};

function toIsoDate(value: string): string | null {
  // The date input yields YYYY-MM-DD; send an aware UTC midnight so the
  // backend's UtcDateTime decorator (which rejects naive datetimes) accepts it.
  if (!value) return null;
  return `${value}T00:00:00Z`;
}

function parseNum(value: string): number | null {
  if (value.trim() === "") return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

export default function SoldLedger({ prefill, onPrefillConsumed, onCollectionChange }: Props) {
  const { toast } = useToast();
  // The holding being sold, when the form was opened from one.
  const [holding, setHolding] = useState<PortfolioItem | null>(null);
  const [takeOut, setTakeOut] = useState(true);
  const [cardName, setCardName] = useState("");
  const [lots, setLots] = useState<SoldLot[] | null>(null);
  const [summary, setSummary] = useState<SoldSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState({ ...EMPTY_FORM });
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const formRef = useRef<HTMLElement | null>(null);
  const priceInputId = useId();

  const load = useCallback(async () => {
    setError(null);
    try {
      const [items, summ] = await Promise.all([getSoldLots(), getSoldSummary()]);
      setLots(items);
      setSummary(summ);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the sold-lots ledger.");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  // When a holding row hands us a prefill, populate the form and focus it.
  useEffect(() => {
    if (!prefill) return;
    setHolding(prefill);
    setTakeOut(true);
    setCardName(prefill.card_name);
    setForm({
      ...EMPTY_FORM,
      card_id: prefill.card_id,
      variant: prefill.variant,
      quantity: "1",
      acquired_price:
        prefill.acquired_price !== null ? String(prefill.acquired_price) : "",
    });
    setFormOpen(true);
    setFormError(null);
    // Focus after render.
    const t = window.setTimeout(() => {
      const el = formRef.current;
      // jsdom lacks scrollIntoView; guard so tests don't throw.
      if (el && typeof el.scrollIntoView === "function") {
        el.scrollIntoView({ behavior: "smooth", block: "center" });
      }
      document.getElementById(priceInputId)?.focus();
    }, 0);
    onPrefillConsumed?.();
    return () => window.clearTimeout(t);
  }, [prefill, priceInputId, onPrefillConsumed]);

  const setField = (key: keyof typeof form, value: string) => {
    setForm((f) => ({ ...f, [key]: value }));
  };

  function closeForm() {
    setForm({ ...EMPTY_FORM });
    setFormOpen(false);
    setFormError(null);
    setHolding(null);
    setCardName("");
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const salePrice = parseNum(form.sale_price);
    if (salePrice === null || salePrice < 0) {
      setFormError("Enter a sale price (0 or more).");
      return;
    }
    const qty = parseNum(form.quantity);
    if (qty === null || qty < 1) {
      setFormError("Quantity must be 1 or more.");
      return;
    }
    if (form.card_id.trim() === "") {
      setFormError("Choose the card first.");
      return;
    }
    const from = takeOut ? holding : null;
    if (from && qty > from.quantity) {
      setFormError(`You have ${from.quantity} of this card.`);
      return;
    }
    setSubmitting(true);
    setFormError(null);
    try {
      const lot = await addSoldLot({
        card_id: form.card_id.trim(),
        variant: form.variant.trim() || "normal",
        quantity: qty,
        sale_price: salePrice,
        sale_fee: parseNum(form.sale_fee),
        acquired_price: parseNum(form.acquired_price),
        sold_at: toIsoDate(form.sold_at),
        source: form.source.trim() || null,
        notes: form.notes.trim() || null,
        ...(from ? { item_id: from.id } : {}),
      });
      toast(`Sold ${cardName}`, "success", {
        label: "Undo",
        run: () =>
          void removeSoldLot(lot.id)
            .then(() => (from ? restoreToCollection(from, qty) : null))
            .catch(() => setError(`Not fully undone. Check your sales, and that ${cardName} is in your collection.`))
            .then(() => {
              void load();
              onCollectionChange?.();
            }),
      });
      closeForm();
      if (from) onCollectionChange?.();
      await load();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Could not record the sale.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRemove(lot: SoldLot) {
    try {
      await removeSoldLot(lot.id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete the sold lot.");
    }
  }

  const loading = lots === null;

  return (
    <section className="sold-ledger" aria-label="Sold-lot ledger">
      <h3>Sales</h3>
      <p className="muted small">
        What you sold and what you made on it. A sale with no price paid counts as sold, but not as
        profit.
      </p>

      {error && <p className="error">{error}</p>}

      {summary && summary.lot_count > 0 && (
        <div className="sold-summary">
          <div>
            <span className="label">Proceeds</span>
            <strong>{formatMoney(summary.total_proceeds)}</strong>
          </div>
          <div>
            <span className="label">Realized</span>
            {summary.lots_with_cost === 0 ? (
              <strong className="unknown">—</strong>
            ) : (
              <strong className={summary.total_realized >= 0 ? "up" : "down"}>
                {summary.total_realized >= 0 ? "+" : "−"}
                {formatMoney(Math.abs(summary.total_realized))}
              </strong>
            )}
          </div>
          <div>
            <span className="label">Winners / losers</span>
            <strong>
              {summary.winners} / {summary.losers}
            </strong>
          </div>
          <div>
            <span className="label">Lots</span>
            <strong>
              {summary.lot_count}
              {summary.lots_without_cost > 0 && (
                <span className="muted small"> ({summary.lots_without_cost} no cost)</span>
              )}
            </strong>
          </div>
        </div>
      )}

      <div className="sold-form-toggle">
        {!formOpen ? (
          <button type="button" className="btn btn-secondary" onClick={() => setFormOpen(true)}>
            Log a sale
          </button>
        ) : (
          <form ref={formRef as unknown as React.RefObject<HTMLFormElement>} className="sold-form" onSubmit={handleSubmit}>
            <h4>{cardName ? `Sell ${cardName}` : "Log a sale"}</h4>
            {holding ? (
              <label className="sort-check sold-form-notes">
                <input type="checkbox" checked={takeOut} onChange={(e) => setTakeOut(e.target.checked)} />
                Take it out of my collection
              </label>
            ) : (
              <>
                {form.card_id === "" ? (
                  <div className="sold-form-notes">
                    <CardSearch
                      disabled={submitting}
                      placeholder="Which card? Type its name"
                      onPick={(id, card) => {
                        setField("card_id", id);
                        setCardName(card.name);
                      }}
                    />
                  </div>
                ) : (
                  <button
                    type="button"
                    className="link sold-form-notes"
                    onClick={() => {
                      setField("card_id", "");
                      setCardName("");
                    }}
                  >
                    Another card
                  </button>
                )}
                <label>
                  Printing
                  <select value={form.variant} onChange={(e) => setField("variant", e.target.value)}>
                    {VARIANTS.map((v) => <option key={v} value={v}>{finishLabel(v)}</option>)}
                  </select>
                </label>
              </>
            )}
            <label>
              Quantity
              <input
                type="number"
                min="1"
                step="1"
                value={form.quantity}
                onChange={(e) => setField("quantity", e.target.value)}
              />
            </label>
            <label>
              Sold for, each
              <input
                id={priceInputId}
                type="number"
                min="0"
                step="0.01"
                value={form.sale_price}
                onChange={(e) => setField("sale_price", e.target.value)}
                placeholder="0.00"
              />
            </label>
            <label>
              Fees, each (optional)
              <input
                type="number"
                min="0"
                step="0.01"
                value={form.sale_fee}
                onChange={(e) => setField("sale_fee", e.target.value)}
                placeholder="0.00"
              />
            </label>
            <label>
              You paid, each (optional)
              <input
                type="number"
                min="0"
                step="0.01"
                value={form.acquired_price}
                onChange={(e) => setField("acquired_price", e.target.value)}
                placeholder="what you paid"
              />
            </label>
            <label>
              Sold on (optional)
              <input
                type="date"
                value={form.sold_at}
                onChange={(e) => setField("sold_at", e.target.value)}
              />
            </label>
            <label>
              Source (optional)
              <input
                value={form.source}
                onChange={(e) => setField("source", e.target.value)}
                placeholder="eBay, TCGplayer…"
              />
            </label>
            <label className="sold-form-notes">
              Notes (optional)
              <textarea
                value={form.notes}
                onChange={(e) => setField("notes", e.target.value)}
                rows={2}
              />
            </label>
            {formError && <p className="error small">{formError}</p>}
            <div className="sold-form-actions">
              <button type="submit" className="btn" disabled={submitting}>
                {submitting ? "Saving…" : "Save sale"}
              </button>
              <button
                type="button"
                className="link"
                onClick={closeForm}
              >
                Cancel
              </button>
            </div>
          </form>
        )}
      </div>

      {loading && !error && <div className="skeleton skeleton-block" aria-label="Loading sold lots" />}

      {lots !== null && lots.length === 0 && (
        <p className="muted">No sales recorded yet. Tap “Log a sale” to record one.</p>
      )}

      {lots !== null && lots.length > 0 && (
        <div className="portfolio-table-wrap">
          <table className="portfolio-table sold-table">
            <thead>
              <tr>
                <th>Qty</th>
                <th>Card</th>
                <th className="col-variant">Variant</th>
                <th className="col-set">Set</th>
                <th>Sale</th>
                <th>Proceeds</th>
                <th>Realized</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {lots.map((lot) => (
                <tr key={lot.id} className="holding-row">
                  <td data-label="Qty">×{lot.quantity}</td>
                  <td data-label="Card" className="name">
                    {lot.card_name}
                    {lot.source && <span className="muted small"> · {lot.source}</span>}
                  </td>
                  <td data-label="Variant" className="col-variant">
                    {finishLabel(lot.variant)}
                  </td>
                  <td data-label="Set" className="muted col-set">
                    {lot.set_name}
                  </td>
                  <td data-label="Sale">{formatMoney(lot.sale_price)}</td>
                  <td data-label="Proceeds">{formatMoney(lot.proceeds)}</td>
                  <td data-label="Realized">
                    {lot.realized === null ? (
                      <span className="unknown">—</span>
                    ) : (
                      <strong className={lot.realized >= 0 ? "up" : "down"}>
                        {lot.realized >= 0 ? "+" : "−"}
                        {formatMoney(Math.abs(lot.realized))}
                      </strong>
                    )}
                  </td>
                  <td data-label="Actions" className="actions">
                    <button className="link" onClick={() => handleRemove(lot)}>
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}