import { useCallback, useEffect, useState } from "react";

import { deleteSortSetup, getSortRuns, getSortSetups, saveSortSetup, startSortRun } from "../api/sorter";
import type { SortBin, SortRun, SortSetup } from "../api/sorter";
import { STARTERS, describeBin, emptyBin } from "../lib/sorter";
import SortRunView from "./SortRunView";
import SorterMachine from "./SorterMachine";
import SortSetupForm from "./SortSetupForm";
import { useToast } from "./Toast";

type Screen = { at: "home" } | { at: "edit"; setup: { id?: number; name: string; bins: SortBin[] } } | { at: "run"; id: number };

const count = (run: SortRun) => run.counts.reduce((a, b) => a + b, 0);

/** Sort a stack into bins, with the sorting machine or by hand. */
export default function Sorter() {
  const { toast } = useToast();
  const [screen, setScreen] = useState<Screen>({ at: "home" });
  const [setups, setSetups] = useState<SortSetup[] | null>(null);
  const [runs, setRuns] = useState<SortRun[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [s, r] = await Promise.all([getSortSetups(), getSortRuns()]);
      setSetups(s);
      setRuns(r);
      setError(null);
    } catch {
      setError("Could not load the sorter. Check that your computer is on.");
    }
  }, []);

  useEffect(() => {
    if (screen.at === "home") void load();
    else window.scrollTo?.(0, 0);
  }, [screen, load]);

  const home = () => setScreen({ at: "home" });
  if (screen.at === "edit") return <SortSetupForm setup={screen.setup} onSaved={home} onCancel={home} />;
  if (screen.at === "run") return <SortRunView key={screen.id} runId={screen.id} onBack={home} />;

  if (error) {
    return (
      <section className="sorter">
        <p className="error">{error}</p>
        <button className="link" onClick={() => void load()}>Try again</button>
      </section>
    );
  }
  if (setups === null) return <div className="skeleton skeleton-block" aria-label="Loading the sorter" />;

  async function start(id: number) {
    try {
      setScreen({ at: "run", id: (await startSortRun(id)).id });
    } catch {
      setError("The run did not start. Check that your computer is on.");
    }
  }

  async function remove({ id, name, bins }: SortSetup) {
    try {
      await deleteSortSetup(id);
      toast(`Deleted ${name}`, "info", { label: "Undo", run: () => void saveSortSetup({ name, bins }).then(load) });
    } catch {
      setError("Not deleted. Check that your computer is on.");
      return;
    }
    await load();
  }

  const starters = STARTERS.filter((s) => !setups.some((x) => x.name === s.name));

  return (
    <section className="sorter">
      <SorterMachine />
      <p className="muted">
        Photograph cards one at a time and the app says which bin each one goes in. Sort by hand with your phone
        now; the sorting machine will use the same setups.
      </p>
      {setups.map((s) => (
        <article key={s.id} className="sort-setup">
          <h2>{s.name}</h2>
          <ol>
            {s.bins.map((b, i) => <li key={i}><strong>{b.name}</strong> <span className="muted">{describeBin(b)}</span></li>)}
          </ol>
          <div className="sort-form-actions">
            <button className="primary" onClick={() => void start(s.id)}>Start sorting</button>
            <button className="link" onClick={() => setScreen({ at: "edit", setup: s })}>Edit</button>
            <button className="link danger" onClick={() => void remove(s)}>Delete</button>
          </div>
        </article>
      ))}
      <section className="sort-list">
        <h2>{setups.length ? "Make another setup" : "Choose how to sort"}</h2>
        <ul>
          {starters.map((s) => (
            <li key={s.name}>
              <button onClick={() => setScreen({ at: "edit", setup: s })}><strong>{s.name}</strong><span>{s.desc}</span></button>
            </li>
          ))}
          <li>
            <button onClick={() => setScreen({ at: "edit", setup: { name: "", bins: [emptyBin()] } })}>
              <strong>My own</strong><span>Start with one empty bin</span>
            </button>
          </li>
        </ul>
      </section>
      {runs.length > 0 && (
        <section className="sort-list">
          <h2>Runs</h2>
          <ul>
            {runs.map((r) => (
              <li key={r.id}>
                <button onClick={() => setScreen({ at: "run", id: r.id })}>
                  <strong>{r.name}</strong>
                  <span>
                    {count(r)} card{count(r) === 1 ? "" : "s"}, {new Date(r.started_at).toLocaleDateString()}
                    {r.counts[0] > 0 && `, ${r.counts[0]} in Check me`}
                    {r.finished_at === null && ". Not finished"}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </section>
  );
}
