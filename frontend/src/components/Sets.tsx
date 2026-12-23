import { useEffect, useRef, useState } from "react";

import { getSets } from "../api/client";
import type { SetProgress } from "../api/types";

interface Props {
  onSelectSet: (setId: string) => void;
}

type State =
  | { kind: "idle" }
  | { kind: "searching"; query: string }
  | { kind: "results"; query: string; sets: SetProgress[] }
  | { kind: "error"; message: string };

// Searchable list of every set in the catalog with per-set
// completion progress. All valuation is server-side (getSets returns owned/total
// only — no price fan-out here); the client never resolves prices itself.
// The endpoint's ceiling. Its default of 50 would hide every set older than about 2017.
const ALL_SETS = 200;
const NEW_FOR_DAYS = 120;

function isNew(releaseDate: string | null): boolean {
  if (!releaseDate) return false;
  const age = (Date.now() - new Date(releaseDate.replace(/\//g, "-")).getTime()) / 86_400_000;
  return age >= 0 && age <= NEW_FOR_DAYS;
}

/** What just came out, sets you have cards from, then the rest by series, newest first. */
function shelves(sets: SetProgress[]): { title: string; sets: SetProgress[] }[] {
  const fresh = sets.filter((s) => isNew(s.release_date));
  const started = sets.filter((s) => s.owned > 0 && !fresh.includes(s));
  const out: { title: string; sets: SetProgress[] }[] = [];
  if (fresh.length > 0) out.push({ title: "New", sets: fresh });
  if (started.length > 0) out.push({ title: "Started", sets: started });
  for (const s of sets) {
    if (s.owned > 0 || fresh.includes(s)) continue;
    const title = s.series ?? "Other";
    const shelf = out.find((x) => x.title === title);
    if (shelf) shelf.sets.push(s);
    else out.push({ title, sets: [s] });
  }
  return out;
}

export default function Sets({ onSelectSet }: Props) {
  const [query, setQuery] = useState("");
  const [state, setState] = useState<State>({ kind: "idle" });
  const reqId = useRef(0);

  useEffect(() => {
    const id = ++reqId.current;
    const trimmed = query.trim();
    // On mount (empty query) we load the newest sets immediately so the tab is
    // never blank; a typed query debounces and refines.
    const delay = trimmed === "" ? 0 : 250;
    if (delay > 0) setState({ kind: "searching", query: trimmed });
    let cancelled = false;
    const t = setTimeout(() => {
      getSets(trimmed || undefined, ALL_SETS)
        .then((sets) => {
          if (cancelled || id !== reqId.current) return;
          setState({ kind: "results", query: trimmed, sets });
        })
        .catch(() => {
          if (cancelled || id !== reqId.current) return;
          setState({ kind: "error", message: "Could not load sets." });
        });
    }, delay);
    return () => {
      cancelled = true;
      clearTimeout(t);
    };
  }, [query]);

  return (
    <section className="sets">
      <input
        className="sets-input"
        type="search"
        placeholder="Search sets"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        aria-label="Search sets"
      />

      {state.kind === "searching" && <p className="muted">Searching…</p>}
      {state.kind === "error" && <p className="error">{state.message}</p>}
      {state.kind === "results" && state.sets.length === 0 && (
        <p className="sets-empty muted">No sets found for “{state.query}”. Check the spelling, or try part of the name.</p>
      )}
      {state.kind === "idle" && <p className="muted">Loading sets…</p>}
      {state.kind === "results" &&
        shelves(state.sets).map((shelf) => (
          <section className="shelf" key={shelf.title}>
            <h2>{shelf.title}</h2>
            <ul className="sets-list">
              {shelf.sets.map((s) => (
                <li key={s.id}>
                  <button className="sets-row" onClick={() => onSelectSet(s.id)}>
                    <SetLogo src={s.image_logo} />
                    <span className="sets-row-name">
                      {s.name}
                    </span>
                    {s.owned > 0 && (
                      <span className="sets-progress" aria-hidden="true">
                        <span
                          className="sets-progress-fill"
                          style={{ width: `${Math.max(1, Math.round(s.pct_complete * 100))}%` }}
                        />
                      </span>
                    )}
                    <span className="sets-row-count muted small">
                      {s.owned > 0
                        ? `${s.owned} / ${s.checklist_size} owned`
                        : `${s.checklist_size} card${s.checklist_size === 1 ? "" : "s"}${s.release_date ? `, ${s.release_date.slice(0, 4)}` : ""}`}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        ))}
    </section>
  );
}

/** The name is printed underneath, so a logo that will not load simply goes away. */
function SetLogo({ src }: { src?: string | null }) {
  const [failed, setFailed] = useState(false);
  return (
    <span className="set-logo">
      {src && !failed && <img src={src} alt="" loading="lazy" onError={() => setFailed(true)} />}
    </span>
  );
}
