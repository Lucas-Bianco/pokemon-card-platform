import { useEffect, useState } from "react";

import { getMachine, pauseMachine } from "../api/sorter";
import type { MachineStatus } from "../api/sorter";

const EVERY = 3000;

function heading(m: MachineStatus): string {
  if (m.state === "running") return m.pausing ? "Pausing" : "Sorting";
  if (m.state === "finished") return "Done";
  if (m.state === "stopped") return "Stopped";
  return m.reason === "Paused." ? "Paused" : "Needs you";
}

/** Piles in the order of their numbers, each with the bins it is in. */
function piles(m: MachineStatus) {
  const by = new Map<number, { name: string; count: number; bins: string[] }>();
  for (const b of m.bins) {
    if (b.pile === null || (b.count === 0 && !b.full)) continue;
    const pile = by.get(b.pile) ?? { name: b.pile_name ?? "", count: 0, bins: [] };
    pile.count += b.count;
    pile.bins.push(`${b.number === 0 ? "Check me" : b.number}${b.full ? " (full)" : ""}`);
    by.set(b.pile, pile);
  }
  return [...by.entries()].sort(([a], [b]) => (a || 99) - (b || 99)).map(([id, pile]) => ({ id, ...pile }));
}

/** What the sorting machine is doing. Nothing at all when there is no machine. */
export default function SorterMachine() {
  const [machine, setMachine] = useState<MachineStatus | null>(null);
  const [asked, setAsked] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let gone = false;
    let timer: ReturnType<typeof setTimeout>;
    async function look() {
      if (!document.hidden) {
        const seen = await getMachine().catch(() => null);
        if (gone) return;
        setMachine(seen);
        if (seen?.state !== "running") setAsked(false);
      }
      timer = setTimeout(() => void look(), EVERY);
    }
    void look();
    return () => {
      gone = true;
      clearTimeout(timer);
    };
  }, []);

  if (!machine?.run) return null;
  const { state } = machine;

  async function pause() {
    setAsked(true);
    setError(null);
    try {
      await pauseMachine();
    } catch {
      setAsked(false);
      setError("It didn't get that. Use the buttons on the machine.");
    }
  }

  return (
    <section className={`sort-machine is-${state}`} aria-label="The sorting machine">
      <header>
        <h2>{heading(machine)}</h2>
        <span>{machine.run.name}</span>
      </header>
      {state !== "running" && machine.reason !== "Paused." && <p role="status">{machine.reason}</p>}
      <p>
        <strong>{machine.cards.toLocaleString()}</strong> cards, {machine.check_me.toLocaleString()} in Check me
        {machine.per_hour !== null && `. About ${machine.per_hour.toLocaleString()} an hour`}
      </p>
      <ul>
        {piles(machine).map((p) => (
          <li key={p.id}>
            <span>{p.name}</span>
            <span>{p.count.toLocaleString()}</span>
            <span className="muted">{p.bins.length === 1 && p.bins[0] === "Check me" ? "" : `Bin ${p.bins.join(", ")}`}</span>
          </li>
        ))}
      </ul>
      {state === "running" && (
        <button disabled={asked || machine.pausing} onClick={() => void pause()}>
          {asked || machine.pausing ? "Pausing…" : "Pause the machine"}
        </button>
      )}
      {(state === "paused" || state === "stopped") && (
        <p className="muted small">Start it again at the machine, so that nobody's hand is in it.</p>
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  );
}
