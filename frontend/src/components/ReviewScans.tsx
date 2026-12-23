import { useCallback, useEffect, useRef, useState } from "react";

import {
  correctScan,
  getScanAccuracy,
  getScanSuggestion,
  getUnreviewedScans,
  scanPhotoUrl,
  searchCards,
} from "../api/client";
import type { CardSearchResult, Scan, ScanAccuracy, ScanSuggestion } from "../api/types";
import CardArt from "./CardArt";

const SKIPPED_KEY = "cardplatform_skipped_scans";

function readSkipped(): number[] {
  try {
    const ids: unknown = JSON.parse(localStorage.getItem(SKIPPED_KEY) ?? "[]");
    return Array.isArray(ids) ? ids.filter((n): n is number => typeof n === "number") : [];
  } catch {
    return [];
  }
}

function saveSkipped(ids: number[]) {
  try {
    localStorage.setItem(SKIPPED_KEY, JSON.stringify(ids));
  } catch {
    /* It will be asked again next time. */
  }
}

/** Old scans, one photo at a time: you say which card it was. The answers are the
 *  only real evidence of how often the scanner is right, so nothing is saved until
 *  you tap a card, and a photo you cannot read is skipped, never guessed. */
export default function ReviewScans() {
  const [scans, setScans] = useState<Scan[] | null>(null);
  const [at, setAt] = useState(0);
  const [skippedCount, setSkippedCount] = useState(() => readSkipped().length);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (includeSkipped: boolean) => {
    setError(null);
    setScans(null);
    try {
      const all = await getUnreviewedScans();
      if (includeSkipped) saveSkipped([]);
      const skipped = readSkipped().filter((id) => all.some((s) => s.id === id));
      setSkippedCount(skipped.length);
      setScans(all.filter((s) => !skipped.includes(s.id)));
      setAt(0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load your scans.");
    }
  }, []);

  useEffect(() => void load(false), [load]);

  if (error) {
    return (
      <section className="review">
        <p className="error">{error}</p>
        <button className="link" onClick={() => void load(false)}>Try again</button>
      </section>
    );
  }
  if (scans === null) return <div className="skeleton skeleton-block" aria-label="Loading scans" />;

  const scan = scans[at];
  if (!scan) return <Done checked={scans.length > 0} skipped={skippedCount} onRetrySkipped={() => void load(true)} />;

  return (
    <section className="review">
      <div className="review-bar">
        <p className="muted">
          {scans.length - at === 1 ? "Last one" : `${scans.length - at} to go`}
          {scan.created_at && `, scanned ${new Date(scan.created_at).toLocaleDateString()}`}
        </p>
        {at > 0 && (
          <button className="link" onClick={() => setAt(at - 1)}>Previous</button>
        )}
      </div>
      <Question
        key={scan.id}
        scan={scan}
        onDone={() => setAt(at + 1)}
        onSkip={() => {
          const ids = [...new Set([...readSkipped(), scan.id])];
          saveSkipped(ids);
          setSkippedCount(ids.length);
          setAt(at + 1);
        }}
      />
    </section>
  );
}

function Question({ scan, onDone, onSkip }: { scan: Scan; onDone: () => void; onSkip: () => void }) {
  const [hint, setHint] = useState<ScanSuggestion | "loading" | "none">("loading");
  const [notThat, setNotThat] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    getScanSuggestion(scan.id)
      .then((s) => live && setHint(s))
      // No suggestion still leaves the photo and the search box.
      .catch(() => live && setHint("none"));
    return () => {
      live = false;
    };
  }, [scan.id]);

  async function answer(cardId: string) {
    setSaving(true);
    setError(null);
    try {
      await correctScan(scan.id, cardId);
      onDone();
    } catch {
      setError("That was not saved. Try again.");
      setSaving(false);
    }
  }

  const guess = typeof hint === "object" && !notThat ? hint.card : null;
  const candidates =
    typeof hint === "object" ? hint.candidates.filter((c) => c.card_id !== hint.card?.id).slice(0, 6) : [];

  return (
    <>
      <div className={`review-pair${guess ? " has-guess" : ""}`}>
        <img className="review-photo" src={scanPhotoUrl(scan.id)} alt="Your photo" />
        {guess && <CardArt src={guess.image_large ?? guess.image_small} name={guess.name} />}
      </div>
      {error && <p className="error">{error}</p>}

      {hint === "loading" && <p className="muted" role="status">Looking at the photo…</p>}

      {guess && (
        <>
          <h2>Is it {guess.name}?</h2>
          <p className="muted">
            {guess.set_name}, number {guess.number}. Check the number too: many cards share a picture.
          </p>
          <div className="actions">
            <button className="primary" disabled={saving} onClick={() => void answer(guess.id)}>
              {saving ? "Saving…" : "Yes, that is it"}
            </button>
            <button className="link" disabled={saving} onClick={() => setNotThat(true)}>No</button>
          </div>
        </>
      )}

      {hint !== "loading" && !guess && (
        <>
          <h2>Which card is it?</h2>
          {candidates.length > 0 && (
            <ul className="review-choices binder-sheet">
              {candidates.map((c) => (
                <li key={c.card_id}>
                  <Choice id={c.card_id} name={c.name} set={c.set_name} number={c.number} art={c.image_small} disabled={saving} onPick={answer} />
                </li>
              ))}
            </ul>
          )}
          <CardSearch disabled={saving} onPick={answer} />
        </>
      )}

      <button className="link review-skip" disabled={saving} onClick={onSkip}>
        Can't tell, skip it
      </button>
    </>
  );
}

function Choice({
  id, name, set, number, art, disabled, onPick,
}: {
  id: string; name: string; set: string; number: string; art: string | null;
  disabled: boolean; onPick: (cardId: string) => void;
}) {
  return (
    <button className="pocket" disabled={disabled} onClick={() => onPick(id)}>
      <span className="sleeve"><CardArt src={art} name={name} /></span>
      <span className="checklist-name">{name}, {set} {number}</span>
    </button>
  );
}

function CardSearch({ disabled, onPick }: { disabled: boolean; onPick: (cardId: string) => void }) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<CardSearchResult[] | null>(null);
  const [failed, setFailed] = useState(false);
  const latest = useRef(0);

  useEffect(() => {
    const q = query.trim();
    const mine = ++latest.current;
    if (q.length < 2) {
      setResults(null);
      return;
    }
    const timer = setTimeout(() => {
      searchCards(q, 60)
        .then((r) => {
          if (mine !== latest.current) return;
          setFailed(false);
          setResults(r);
        })
        .catch(() => mine === latest.current && setFailed(true));
    }, 250);
    return () => clearTimeout(timer);
  }, [query]);

  return (
    <>
      <input
        type="search"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="Not there? Type its name"
        aria-label="Search for the card"
        autoComplete="off"
      />
      {failed && <p className="error">Search did not work. Try again.</p>}
      {results?.length === 0 && <p className="muted">No card by that name.</p>}
      {results && results.length > 0 && (
        <ul className="review-choices binder-sheet">
          {results.map((c) => (
            <li key={c.id}>
              <Choice id={c.id} name={c.name} set={c.set_name} number={c.number} art={c.image_small} disabled={disabled} onPick={onPick} />
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function Done({ checked, skipped, onRetrySkipped }: { checked: boolean; skipped: number; onRetrySkipped: () => void }) {
  const [stats, setStats] = useState<ScanAccuracy | null>(null);
  useEffect(() => {
    getScanAccuracy().then(setStats).catch(() => setStats(null));
  }, []);
  return (
    <section className="review">
      <h2>{checked ? "All done, thank you" : "No scans to check"}</h2>
      {/* Two numbers, never one blended score: declining to answer is not a wrong answer. */}
      {stats && stats.predicted > 0 && (
        <dl className="facts review-stats">
          <div>
            <dt>Right when it gave an answer</dt>
            <dd>{stats.correct} of {stats.predicted}</dd>
          </div>
          <div>
            <dt>Scans it gave an answer to</dt>
            <dd>{stats.answered} of {stats.total}</dd>
          </div>
        </dl>
      )}
      {skipped > 0 && (
        <button className="link" onClick={onRetrySkipped}>
          Go through the {skipped === 1 ? "one" : skipped} you skipped
        </button>
      )}
    </section>
  );
}
