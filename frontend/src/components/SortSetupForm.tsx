import { useEffect, useState } from "react";

import { getSets } from "../api/client";
import { KINDS, MAX_BINS, TYPES, saveSortSetup } from "../api/sorter";
import type { SortBin } from "../api/sorter";
import type { SetProgress } from "../api/types";
import { describeBin, emptyBin } from "../lib/sorter";

const ARM_BINS = 6;

type Draft = SortBin & { key: number; min: string; max: string };

const price = (text: string): number | null => (text.trim() === "" ? null : Number(text));
const finished = ({ key: _key, min, max, ...bin }: Draft): SortBin => ({
  ...bin, name: bin.name.trim(), min_price: price(min), max_price: price(max),
});

function problem(name: string, bins: SortBin[]): string | null {
  if (!name.trim()) return "Give the setup a name.";
  for (const [i, b] of bins.entries()) {
    if (!b.name) return `Give bin ${i + 1} a name.`;
    const { min_price: min, max_price: max } = b;
    if ([min, max].some((p) => p !== null && !(p >= 0))) return `Check the prices of bin ${i + 1}.`;
    if (max === 0 || (min !== null && max !== null && min >= max)) {
      return `Bin ${i + 1} can't take any card: its second price must be higher.`;
    }
  }
  return null;
}

function Chips({ label, all, chosen, onChange }: {
  label: string; all: readonly string[]; chosen: string[]; onChange: (chosen: string[]) => void;
}) {
  return (
    <div className="sort-chips" role="group" aria-label={label}>
      <span>{label}</span>
      {all.map((one) => {
        const on = chosen.includes(one);
        return (
          <button
            key={one}
            type="button"
            aria-pressed={on}
            onClick={() => onChange(on ? chosen.filter((c) => c !== one) : [...chosen, one])}
          >
            {one}
          </button>
        );
      })}
    </div>
  );
}

function SetPicker({ sets, chosen, onChange }: {
  sets: SetProgress[]; chosen: string[]; onChange: (chosen: string[]) => void;
}) {
  return (
    <div className="sort-sets">
      <label>
        From these sets
        <select value="" onChange={(e) => onChange([...chosen, e.target.value])}>
          <option value="">{chosen.length ? "Add another set" : "Any set"}</option>
          {sets.filter((s) => !chosen.includes(s.id)).map((s) => (
            <option key={s.id} value={s.id}>{s.name}</option>
          ))}
        </select>
      </label>
      {chosen.map((id) => {
        const name = sets.find((s) => s.id === id)?.name ?? id;
        return (
          <button key={id} type="button" aria-label={`Remove ${name}`} onClick={() => onChange(chosen.filter((c) => c !== id))}>
            {name} <span aria-hidden="true">×</span>
          </button>
        );
      })}
    </div>
  );
}

/** Name the bins and say what goes in each. */
export default function SortSetupForm({ setup, onSaved, onCancel }: {
  setup: { id?: number; name: string; bins: SortBin[] };
  onSaved: () => void;
  onCancel: () => void;
}) {
  const [name, setName] = useState(setup.name);
  const [bins, setBins] = useState<Draft[]>(() =>
    setup.bins.map((b, key) => ({
      ...b, key, min: b.min_price?.toString() ?? "", max: b.max_price?.toString() ?? "",
    })),
  );
  const [sets, setSets] = useState<SetProgress[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    getSets(undefined, 200).then(setSets).catch(() => undefined);
  }, []);

  const change = (key: number, values: Partial<Draft>) =>
    setBins((prev) => prev.map((b) => (b.key === key ? { ...b, ...values } : b)));

  function moveUp(at: number) {
    setBins((prev) => {
      const next = [...prev];
      [next[at - 1], next[at]] = [next[at], next[at - 1]];
      return next;
    });
  }

  async function save(event: React.FormEvent) {
    event.preventDefault();
    const ready = bins.map(finished);
    const wrong = problem(name, ready);
    setError(wrong);
    if (wrong) return;
    setSaving(true);
    try {
      await saveSortSetup({ id: setup.id, name: name.trim(), bins: ready });
      onSaved();
    } catch {
      setError("Not saved. Check that your computer is on, then try again.");
      setSaving(false);
    }
  }

  const takesAll = bins.findIndex((b) => describeBin(finished(b)) === "Everything else");

  return (
    <form className="sorter sort-form" onSubmit={(e) => void save(e)} noValidate>
      <label>
        Setup name
        <input value={name} maxLength={60} onChange={(e) => setName(e.target.value)} />
      </label>
      <p className="muted">
        A card goes in the first bin that takes it. Cards the app is not sure about always go to Check me.
      </p>
      <ol className="sort-bins">
        {bins.map((b, at) => (
          <li key={b.key}>
            <details open={!b.name || undefined}>
              <summary>
                <span className="sort-number">{at + 1}</span>
                <span>
                  <strong>{b.name || "New bin"}</strong>
                  <span className="muted">{describeBin(finished(b))}</span>
                </span>
              </summary>
              <div className="sort-rules">
                <label>
                  Bin name
                  <input value={b.name} maxLength={40} onChange={(e) => change(b.key, { name: e.target.value })} />
                </label>
                <div className="sort-prices">
                  <label>
                    Worth at least, $
                    <input type="number" inputMode="decimal" min="0" step="0.01" placeholder="Any" value={b.min} onChange={(e) => change(b.key, { min: e.target.value })} />
                  </label>
                  <label>
                    And less than, $
                    <input type="number" inputMode="decimal" min="0" step="0.01" placeholder="Any" value={b.max} onChange={(e) => change(b.key, { max: e.target.value })} />
                  </label>
                </div>
                <Chips label="Type" all={TYPES} chosen={b.types} onChange={(types) => change(b.key, { types })} />
                <Chips label="Kind of card" all={KINDS} chosen={b.kinds} onChange={(kinds) => change(b.key, { kinds })} />
                <SetPicker sets={sets} chosen={b.set_ids} onChange={(set_ids) => change(b.key, { set_ids })} />
                <label className="sort-check">
                  <input type="checkbox" checked={b.not_owned} onChange={(e) => change(b.key, { not_owned: e.target.checked })} />
                  Only cards I don&apos;t have yet
                </label>
                <div className="sort-bin-actions">
                  {at > 0 && <button type="button" className="link" onClick={() => moveUp(at)}>Move up</button>}
                  {bins.length > 1 && (
                    <button type="button" className="link danger" onClick={() => setBins(bins.filter((x) => x.key !== b.key))}>
                      Remove bin
                    </button>
                  )}
                </div>
              </div>
            </details>
          </li>
        ))}
      </ol>
      {takesAll >= 0 && takesAll < bins.length - 1 && (
        <p className="tray-warning">
          Bin {takesAll + 1} takes everything, so the bins after it stay empty. Move them above it.
        </p>
      )}
      {bins.length < MAX_BINS && (
        <button type="button" className="link" onClick={() => setBins([...bins, { ...emptyBin(), key: Math.max(...bins.map((b) => b.key)) + 1, min: "", max: "" }])}>
          Add a bin
        </button>
      )}
      {bins.length > ARM_BINS && (
        <p className="muted small">The arm side of the sorter is planned with {ARM_BINS} bins, so this setup is for the belt side.</p>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="sort-form-actions">
        <button className="primary" disabled={saving}>{saving ? "Saving…" : "Save setup"}</button>
        <button type="button" className="link" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}
