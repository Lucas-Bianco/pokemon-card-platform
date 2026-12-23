import { useState } from "react";

import { patchCollectionItem } from "../api/client";
import type { PortfolioItem } from "../api/types";
import { conditionLabel, isGraded } from "../lib/format";

const RAW = ["NM", "LP", "MP", "HP", "DMG"];
const GRADERS = ["PSA", "CGC", "BGS", "SGC", "TAG"];

function soldSearchUrl(item: PortfolioItem, condition: string | null): string {
  const number = item.card_id.slice(item.card_id.lastIndexOf("-") + 1);
  const words = [item.card_name, number, item.set_name, isGraded(condition) ? condition : ""];
  const query = new URLSearchParams({ _nkw: words.filter(Boolean).join(" "), LH_Sold: "1", LH_Complete: "1" });
  return `https://www.ebay.com/sch/i.html?${query}`;
}

/** Condition or grade, your own value, and notes. The market price is for an ungraded
 *  copy in good shape, so a graded or damaged one needs a value only you can give. */
export default function HoldingForm({
  item,
  onSaved,
  onCancel,
}: {
  item: PortfolioItem;
  onSaved: () => Promise<void>;
  onCancel: () => void;
}) {
  const graded = isGraded(item.condition);
  const [grader, wasGrade] = graded ? item.condition!.split(" ", 2) : ["", ""];
  // An imported condition in other words stays as it was unless something else is picked.
  const [kind, setKind] = useState(graded ? grader : (item.condition ?? ""));
  const [grade, setGrade] = useState(wasGrade);
  const [value, setValue] = useState(item.own_value != null ? String(item.own_value) : "");
  const [notes, setNotes] = useState(item.notes ?? "");
  const [place, setPlace] = useState(item.location ?? "");
  const [copies, setCopies] = useState(item.quantity);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isGrader = GRADERS.includes(kind);
  const condition = kind === "" ? null : isGrader ? `${kind} ${grade}` : kind;

  async function save(event: React.FormEvent) {
    event.preventDefault();
    const n = Number(grade);
    if (isGrader && !(n >= 1 && n <= 10 && Number.isInteger(n * 2))) {
      setError("Type the grade on the label, from 1 to 10.");
      return;
    }
    const own = value.trim() === "" ? null : Number(value);
    if (own !== null && !(own > 0)) {
      setError("Your value must be more than zero. Leave it empty to use the market price.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await patchCollectionItem(item.id, {
        condition: isGrader ? `${kind} ${n}` : condition,
        notes: notes.trim() || null,
        ...(place.trim() !== (item.location ?? "") && { location: place.trim() || null }),
        // Only when changed: sending it again would reset the date you set it.
        ...(own !== (item.own_value ?? null) && { own_value: own }),
        ...(copies < item.quantity && { copies }),
      });
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "That was not saved. Try again.");
      setSaving(false);
    }
  }

  return (
    <form className="holding-form" onSubmit={(e) => void save(e)} noValidate>
      <label>
        <span>Condition</span>
        <select value={kind} onChange={(e) => setKind(e.target.value)}>
          <option value="">Not set</option>
          {kind && !RAW.includes(kind) && !isGrader && <option value={kind}>{kind}</option>}
          {RAW.map((c) => (
            <option key={c} value={c}>
              {conditionLabel(c)}
            </option>
          ))}
          {GRADERS.map((g) => (
            <option key={g} value={g}>
              Graded by {g}
            </option>
          ))}
        </select>
      </label>
      {isGrader && (
        <label>
          <span>Grade</span>
          <input
            type="number"
            inputMode="decimal"
            min="1"
            max="10"
            step="0.5"
            value={grade}
            onChange={(e) => setGrade(e.target.value)}
          />
        </label>
      )}
      {item.quantity > 1 && (
        <label>
          <span>How many</span>
          <select value={copies} onChange={(e) => setCopies(Number(e.target.value))}>
            {Array.from({ length: item.quantity }, (_, i) => item.quantity - i).map((n) => (
              <option key={n} value={n}>
                {n === item.quantity ? `All ${n}` : n}
              </option>
            ))}
          </select>
        </label>
      )}
      <label>
        <span>Your own value ($ each)</span>
        <input
          type="number"
          inputMode="decimal"
          min="0"
          step="0.01"
          placeholder="Use the market price"
          value={value}
          onChange={(e) => setValue(e.target.value)}
        />
      </label>
      <label className="wide">
        <span>Where it is</span>
        <input
          type="text"
          maxLength={60}
          placeholder="Red binder, page 4"
          value={place}
          onChange={(e) => setPlace(e.target.value)}
        />
      </label>
      <label className="wide">
        <span>Notes</span>
        <input type="text" maxLength={2000} value={notes} onChange={(e) => setNotes(e.target.value)} />
      </label>
      <p className="muted small wide">
        The market price is for an ungraded card in good shape.{" "}
        <a href={soldSearchUrl(item, isGrader && !grade ? kind : condition)} target="_blank" rel="noreferrer">
          See what copies like yours sold for on eBay
        </a>
      </p>
      {error && (
        <p className="error wide" role="alert">
          {error}
        </p>
      )}
      <div className="actions wide">
        <button className="primary" type="submit" disabled={saving}>
          {saving ? "Saving…" : "Save"}
        </button>
        <button type="button" onClick={onCancel} disabled={saving}>
          Cancel
        </button>
      </div>
    </form>
  );
}
