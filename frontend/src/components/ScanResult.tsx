import { useCallback, useEffect, useState } from "react";

import { getCardPrices, getGradeLabel, getSoldComps, postGradeLabel } from "../api/client";
import type { Grader, GradingLabel, Price, RecognizeResponse } from "../api/types";
import { finishLabel, formatPrice, statusLabel } from "../lib/format";
import { scanReason } from "../lib/scanReason";
import AddedPrinting from "./AddedPrinting";
import AuthenticityPanel from "./AuthenticityPanel";
import CandidatePicker from "./CandidatePicker";
import CardArt from "./CardArt";
import CardSearch from "./CardSearch";
import CenteringPanel from "./CenteringPanel";
import GradingStudio from "./GradingStudio";
import GradingUpside from "./GradingUpside";
import PriceLine from "./PriceLine";
import ProofOfSales from "./ProofOfSales";
import { features } from "../lib/features";
import TradeUp from "./TradeUp";

/** What the last "Add" put in the collection, so it can be taken back out. */
export interface AddedCard {
  itemId: number;
  name: string;
  quantity: number;
  /** Where it was saved, when a place was given. */
  place?: string;
  movedFrom?: string | null;
  /** Already owned: only its place was saved, nothing was added. */
  owned?: boolean;
  cardId?: string;
  /** Nobody has said which printing it is, so ask if the card has more than one. */
  askPrinting?: boolean;
  /** Copies that were already there have a known printing. */
  restChecked?: boolean;
  /** The answer, once given. */
  printing?: string;
}

const PRINTINGS = ["normal", "holofoil", "reverseHolofoil"];

interface Props {
  result: RecognizeResponse;
  variant: string;
  // The logged scan's id, so a self-annotation can POST to /scans/{id}/grade-label.
  // Null when no scan was logged (e.g. a test render or a recognition failure that
  // never recorded) — the annotation affordance is hidden in that case, because a
  // label must describe a real scan, not a free-standing card id.
  scanId?: number | null;
  onConfirm: (acquiredPrice: number | null, quantity: number) => void | Promise<unknown>;
  onPick: (cardId: string, acquiredPrice: number | null, quantity: number) => void | Promise<unknown>;
  onReject: () => void;
  /** Left out on a page of cards, where one button starts the whole page again. */
  onRescan?: () => void;
  /** Lets the printing be chosen here; without it the caller shows its own control. */
  onVariantChange?: (variant: string) => void;
  added?: AddedCard | null;
  onUndo?: () => void;
  /** The printing was given after adding; the copies may now be in another row. */
  onPrinting?: (added: AddedCard) => void;
  /** The card is already in the collection: say which card it is, and add nothing. */
  owned?: boolean;
}

// A grade must be a real number 1–10 in half-steps (PSA/CGC/BGS all use 0.5
// increments above the integer floor). Returns the parsed number or null when
// the input is empty/invalid/out of range — the submit button stays disabled.
function parseGrade(raw: string): number | null {
  const trimmed = raw.trim();
  if (trimmed === "") return null;
  const n = Number(trimmed);
  if (!Number.isFinite(n) || n < 1 || n > 10) return null;
  // Half-steps only: 9.5 is valid, 9.25 is not. Round to the nearest half and
  // check it didn't move — this rejects 9.7 without inventing a rounding.
  if (Math.abs(n - Math.round(n * 2) / 2) > 1e-9) return null;
  return n;
}

export default function ScanResult({
  result,
  variant,
  scanId = null,
  onConfirm,
  onPick,
  onReject,
  onRescan,
  onVariantChange,
  added = null,
  onUndo,
  onPrinting,
  owned = false,
}: Props) {
  const { card, status } = result;
  const reason = scanReason(result);
  // Optional. Without a cost basis there is no profit/loss to compute later, but
  // guessing one would be worse than leaving it unknown.
  const [paid, setPaid] = useState("");
  const acquiredPrice = paid.trim() === "" ? null : Math.max(0, Number(paid));
  const [quantity, setQuantity] = useState(1);
  const [saving, setSaving] = useState(false);
  // The scanner was wrong or found nothing: look the card up by name instead.
  const [searching, setSearching] = useState(status === "not_found");
  const [prices, setPrices] = useState<Price[]>([]);
  const cardId = card?.id;

  const loadPrintings = useCallback(() => {
    if (!cardId || !onVariantChange) return;
    getCardPrices(cardId)
      .then((p) => Array.isArray(p) && setPrices(p.filter((x) => x.source === "tcgplayer")))
      .catch(() => {
        /* The usual printings are offered instead. */
      });
  }, [cardId, onVariantChange]);

  // One tap, one card: the button is off until the save has an answer.
  async function save(action: () => void | Promise<unknown>) {
    setSaving(true);
    try {
      await action();
    } finally {
      setSaving(false);
    }
  }
  const pick = (id: string) => void save(() => onPick(id, acquiredPrice, quantity));
  function reject() {
    setSearching(true);
    onReject();
  }

  const listed = searching ? [] : prices.map((p) => p.variant);
  const printings = listed.length > 0 ? listed : PRINTINGS;
  // "normal" on a card that only comes as a holo means the holo, as on the server.
  const standard = printings.filter((v) => !v.toLowerCase().includes("reverse"));
  const printing = printings.includes(variant) || standard.length !== 1 ? variant : standard[0];

  // --- Self-annotation state ------------------------------------------------
  // A label already attached to this scan (fetched on mount so a re-scan of the
  // same card shows the recorded grade read-only instead of a blank form).
  const [existing, setExisting] = useState<GradingLabel | null>(null);
  const [labelLoading, setLabelLoading] = useState(false);
  const [labelError, setLabelError] = useState<string | null>(null);

  // Form fields for recording a new grade. grade/grader are required; cert and
  // notes are optional and sent as null when blank (not empty strings).
  const [grader, setGrader] = useState<Grader>("PSA");
  const [grade, setGrade] = useState("");
  const [cert, setCert] = useState("");
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [recorded, setRecorded] = useState<GradingLabel | null>(null);

  // Fetch any existing label for this scan when we have one. "No label yet" is
  // the common case (404 → null), not an error.
  useEffect(() => {
    if (scanId === null) return;
    let cancelled = false;
    setLabelLoading(true);
    setLabelError(null);
    getGradeLabel(scanId)
      .then((label) => {
        if (!cancelled) setExisting(label);
      })
      .catch((err) => {
        if (!cancelled) {
          setLabelError(err instanceof Error ? err.message : "Could not load the existing label.");
        }
      })
      .finally(() => {
        if (!cancelled) setLabelLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [scanId]);

  const gradeValue = parseGrade(grade);
  const canSubmit = scanId !== null && gradeValue !== null && !submitting;

  // Stable fetcher for the proven-sales block under the price. Card sold-comps
  // share the exact {sold_comps, sold_comps_unavailable, sold_comps_empty} shape
  // ProofOfSales expects, so the block is reuse-as-is. Memoized on card+variant so
  // the effect inside ProofOfSales doesn't refetch on every parent re-render.
  const fetchProofOfSales = useCallback(
    () => getSoldComps(card?.id ?? "", variant, 6),
    [card?.id, variant],
  );

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (scanId === null || gradeValue === null) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      const label = await postGradeLabel(scanId, {
        grade: gradeValue,
        grader,
        cert_number: cert.trim() === "" ? null : cert.trim(),
        notes: notes.trim() === "" ? null : notes.trim(),
      });
      setRecorded(label);
      setExisting(label);
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : "Could not record the grade.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="result">
      {!card && (
        <p className={`result-status ${status}`} role="status">
          {statusLabel(status)}
        </p>
      )}

      {card && (
        <div className="found">
          <CardArt src={card.image_large ?? card.image_small} name={card.name} />
          <div className="found-text">
            <p className={`result-status ${status}`} role="status">
              {statusLabel(status)}
              <span className="confidence"> {(result.confidence * 100).toFixed(0)}% match</span>
            </p>
            <h2>{card.name}</h2>
            <p className="card-meta">
              {card.set_name}, number {card.number}
            </p>
            {/* The scan is always priced as "normal", so another printing looks up its own. */}
            <PriceLine
              key={variant}
              cardId={card.id}
              variant={variant}
              initial={variant === "normal" ? result.price : null}
              onSettled={loadPrintings}
            />
          </div>
        </div>
      )}

      {/* The core collector loop surfaces first: confirm this is the right card
          (and what you paid) right under the identity + value, so a scan-to-add
          isn't buried under the grading analysis below. The paid input pairs
          with the confirm/pick action — onPick/onConfirm both receive
          acquiredPrice. */}
      {added ? (
        <div className="added" role="status">
          <p>
            <strong>
              {added.owned ? "Saved the place of " : "Added "}
              {added.quantity > 1 ? `${added.quantity} × ` : ""}
              {added.name}
              {added.printing ? `, ${finishLabel(added.printing).toLowerCase()}` : ""}
            </strong>
          </p>
          {added.place && (
            <p className="added-place">
              {added.place}
              {added.movedFrom ? `, moved from ${added.movedFrom}` : ""}
            </p>
          )}
          <div className="actions">
            {onRescan && (
              <button className="primary" onClick={onRescan}>
                Scan next card
              </button>
            )}
            {onUndo && !added.owned && (
              <button className="link" onClick={onUndo}>
                Undo
              </button>
            )}
          </div>
          {/* Below the buttons, so nothing moves under a finger when it appears. */}
          {onPrinting && added.askPrinting && !added.printing && (
            <AddedPrinting key={added.itemId} added={added} onAnswer={onPrinting} />
          )}
        </div>
      ) : (
        <>
          {status === "not_found" && (
            <p className="muted">
              {reason ?? "Try again on a darker background, with a little space around the card."} Or
              type its name below.
            </p>
          )}
          {status === "ambiguous" && !searching && reason && <p className="scan-reason">{reason}</p>}

          <div className="add-form" hidden={owned}>
            {onVariantChange && (
              <label>
                <span>Printing</span>
                <select value={printing} onChange={(e) => onVariantChange(e.target.value)} disabled={saving}>
                  {[...new Set([printing, ...printings])].map((v) => {
                    const market = searching ? null : prices.find((p) => p.variant === v)?.market;
                    return (
                      <option key={v} value={v}>
                        {finishLabel(v)}
                        {market != null ? `, ${formatPrice(market, "USD")}` : ""}
                      </option>
                    );
                  })}
                </select>
              </label>
            )}
            <label>
              <span>Copies</span>
              <select value={quantity} onChange={(e) => setQuantity(Number(e.target.value))} disabled={saving}>
                {Array.from({ length: 20 }, (_, i) => (
                  <option key={i} value={i + 1}>
                    {i + 1}
                  </option>
                ))}
              </select>
            </label>
            <label className="paid">
              <span>{quantity > 1 ? "What you paid for each (optional)" : "What you paid (optional)"}</span>
              <input
                type="number"
                inputMode="decimal"
                min="0"
                step="0.01"
                placeholder="—"
                value={paid}
                onChange={(event) => setPaid(event.target.value)}
              />
            </label>
          </div>

          {searching ? (
            <div className="find-card">
              <CardSearch disabled={saving} onPick={pick} placeholder="Type the card's name" />
              {status !== "not_found" && (
                <button className="link" onClick={() => setSearching(false)}>
                  Back to the scan
                </button>
              )}
            </div>
          ) : status === "confident" ? (
            <div className="actions">
              <button
                className="primary"
                disabled={saving}
                onClick={() => void save(() => onConfirm(acquiredPrice, quantity))}
              >
                {owned ? (saving ? "Saving…" : "Save its place") : saving ? "Adding…" : "Add to my cards"}
              </button>
              <button onClick={reject} disabled={saving}>
                Wrong card
              </button>
            </div>
          ) : (
            <CandidatePicker candidates={result.candidates} onPick={pick} onReject={reject} />
          )}
        </>
      )}

      {/* Everything past "what is it, what is it worth, add it" waits behind one tap:
          sales that back the price, grading, authenticity and recording a grade. */}
      {card && (
        <details className="result-section result-analysis">
          <summary>Take a closer look</summary>
          {features.ebay && <ProofOfSales fetcher={fetchProofOfSales} />}
          {/* The grading spread only makes sense once a card is identified — it is
              keyed on card_id. Hidden for not_found, where there is no card to price. */}
          <GradingUpside cardId={card.id} variant={variant} />
          {/* Absent whenever the border could not be measured. There is nothing to
              say in that case, so the panel does not appear at all rather than as
              an empty box. */}
          {result.centering && <CenteringPanel centering={result.centering} />}
          {/* A pre-submission self-assessment: the measured centering ceiling plus
              the user's own corner/edge/surface sub-score estimates -> an estimated
              grade band. A calculator of the user's inputs, not a prediction from
              the image. Card-gated like GradingUpside/CenteringPanel — no card, no
              estimate. */}
          <GradingStudio centering={result.centering} grader="PSA" />
          {/* Row 19 — trade-up / sell-now simulator. A scan with a measured
              centering ceiling pre-fills the cap box, so grades the card can't
              reach are ruled out from the start. Card-gated like the panels above. */}
          {features.ebay && (
            <TradeUp
              cardId={card.id}
              variant={variant}
              initialCenteringCap={result.centering?.psa_cap ?? null}
            />
          )}
          {/* The honest counterfeit tool: the one measurable auto-signal (printed
              number vs catalog) + a user-driven physical checklist. A guide, never
              a verdict — see AuthenticityPanel. Card-gated like GradingStudio:
              without a recognized card there is no catalog number to cross-check. */}
          {scanId !== null && <AuthenticityPanel scanId={scanId} />}
          {result.collector_number_read && (
            <p className="ocr-note">Read card number: {result.collector_number_read}</p>
          )}
      {/* Record a grade — the project's only labelled-data contribution. */}
      {scanId !== null && (
        <div className="grading-label-section">
          {labelError && <p className="error">{labelError}</p>}
          {labelLoading && <p className="muted small">Checking for a recorded grade…</p>}
          {existing && !labelLoading && (
            <div className="grading-label-display">
              <h4>Recorded grade</h4>
              <p className="muted small">
                {existing.grader} {existing.grade}
                {existing.cert_number ? `, cert ${existing.cert_number}` : ""}
                {existing.notes ? `. ${existing.notes}` : ""}
              </p>
            </div>
          )}
          {!existing && !labelLoading && (
            <form className="grading-label-form" onSubmit={handleSubmit}>
              <h4>Record this card's grade</h4>
              <p className="muted small">
                Got it back from PSA, CGC or BGS? Save the grade with this scan.
              </p>
              <label>
                <span>Grader</span>
                <select value={grader} onChange={(e) => setGrader(e.target.value as Grader)}>
                  <option value="PSA">PSA</option>
                  <option value="CGC">CGC</option>
                  <option value="BGS">BGS</option>
                </select>
              </label>
              <label>
                <span>Grade</span>
                <input
                  type="number"
                  min="1"
                  max="10"
                  step="0.5"
                  inputMode="decimal"
                  placeholder="e.g. 9"
                  value={grade}
                  onChange={(e) => setGrade(e.target.value)}
                />
              </label>
              <label>
                <span>Cert (optional)</span>
                <input
                  type="text"
                  placeholder="—"
                  value={cert}
                  onChange={(e) => setCert(e.target.value)}
                />
              </label>
              <label>
                <span>Notes (optional)</span>
                <input
                  type="text"
                  placeholder="—"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                />
              </label>
              {submitError && <p className="error">{submitError}</p>}
              {recorded && <p className="muted small">Grade saved.</p>}
              <button type="submit" className="primary" disabled={!canSubmit}>
                {submitting ? "Recording…" : "Record grade"}
              </button>
            </form>
          )}
        </div>
      )}
        </details>
      )}

      {onRescan && !added && (
        <button className="rescan" onClick={onRescan}>
          Scan another
        </button>
      )}
    </section>
  );
}