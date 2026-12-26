import { useEffect, useRef, useState } from "react";

import { collectSortRun, finishSortRun, sortedPhotoUrl, uncollectSortRun } from "../api/sorter";
import type { SortedCard, SortRunDetail } from "../api/sorter";
import { finishLabel, formatMoney } from "../lib/format";
import { needsYou, reasonText } from "../lib/sorter";
import { useSortRun } from "../lib/useSortRun";
import CameraCapture from "./CameraCapture";
import CardArt from "./CardArt";
import CardSearch, { Choice } from "./CardSearch";
import { useToast } from "./Toast";

const MAX_IN_LINE = 6;
const SHOWN = 60;
const NOT_DONE = "That did not work. Check that your computer is on, then try again.";
const cardsText = (n: number) => `${n} card${n === 1 ? "" : "s"}`;
const placeText = (row: SortedCard) => (row.bin === 0 ? "Check me" : `Bin ${row.bin}, ${row.bin_name}`);

/** The machine from above: a bin on each side of the belt, "check me" at its end. */
function Belt({ run, latest, chosen, onChoose }: {
  run: SortRunDetail; latest: number | null; chosen: number | null; onChoose: (bin: number | null) => void;
}) {
  const top = (bin: number) => run.cards.find((c) => c.bin === bin && c.card)?.card;
  const tile = (bin: number, name: string) => {
    const card = top(bin);
    return (
      <button
        key={bin}
        className={`sort-bin${bin === 0 ? " is-check" : ""}${latest === bin ? " is-latest" : ""}`}
        aria-pressed={chosen === bin}
        aria-label={`${bin === 0 ? "" : `Bin ${bin}, `}${name}, ${cardsText(run.counts[bin])}`}
        onClick={() => onChoose(chosen === bin ? null : bin)}
      >
        <span className="sort-bin-top">{card && <CardArt src={card.image_small} name={card.name} />}</span>
        <span className="sort-bin-text">
          <span className="sort-bin-name">{bin === 0 ? name : `${bin}. ${name}`}</span>
          <strong>{run.counts[bin]}</strong>
        </span>
      </button>
    );
  };
  return (
    <div className="sort-belt" role="group" aria-label="Bins">
      {run.bins.map((b, i) => tile(i + 1, b.name))}
      {tile(0, "Check me")}
    </div>
  );
}

function Row({ row, onSettle }: {
  row: SortedCard;
  onSettle: (row: SortedCard, cardId: string, variant?: string) => Promise<void>;
}) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const { card } = row;
  const asksPrinting = row.bin === 0 && row.reason === "printing" && card !== null;

  async function settle(cardId: string, variant?: string) {
    setBusy(true);
    await onSettle(row, cardId, variant);
    setBusy(false);
    setOpen(false);
  }

  return (
    <li className="stack-card">
      <div className="stack-row">
        {row.has_photo ? <img src={sortedPhotoUrl(row.id)} alt="" loading="lazy" /> : <span className="sort-no-photo" />}
        <div className="stack-text">
          <strong>{card?.name ?? "Unknown card"}</strong>
          <span className="muted">
            {card && `${card.set_name}, number ${card.number}. `}
            {row.price !== null && formatMoney(row.price)}
          </span>
          <span>{row.bin === 0 ? reasonText(row.reason) : placeText(row)}</span>
        </div>
        {!row.in_collection && row.reason !== "no_card" && (
          <div className="stack-actions">
            <button className={needsYou(row) && !asksPrinting ? undefined : "link"} aria-expanded={open} onClick={() => setOpen(!open)}>
              {card ? "Wrong card?" : "Choose"}
            </button>
          </div>
        )}
      </div>
      {asksPrinting && !open && (
        <div className="stack-choose printing-options">
          {row.printings.map((p) => (
            <button key={p.variant} disabled={busy} onClick={() => void settle(card.card_id, p.variant)}>
              <span>{finishLabel(p.variant)}</span>
              <span>{p.price === null ? "No price" : formatMoney(p.price)}</span>
            </button>
          ))}
        </div>
      )}
      {open && (
        <div className="stack-choose">
          {row.candidates.length > 0 && (
            <ul className="review-choices binder-sheet">
              {row.candidates.filter((c) => c.card_id !== card?.card_id).map((c) => (
                <li key={c.card_id}>
                  <Choice id={c.card_id} name={c.name} set={c.set_name} number={c.number} art={c.image_small} disabled={busy} onPick={(id) => void settle(id)} />
                </li>
              ))}
            </ul>
          )}
          <CardSearch disabled={busy} onPick={(id) => void settle(id)} placeholder="Type the card's name" />
        </div>
      )}
    </li>
  );
}

function Collect({ run, onDone }: { run: SortRunDetail; onDone: () => Promise<unknown> }) {
  const { toast } = useToast();
  const [leftOut, setLeftOut] = useState<number[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const ready = (bin: number) => run.cards.filter((c) => c.bin === bin && c.card && !c.in_collection).length;
  const bins = run.counts.map((_, bin) => bin).filter((bin) => ready(bin) > 0);
  const chosen = bins.filter((bin) => !leftOut.includes(bin));
  const count = chosen.reduce((n, bin) => n + ready(bin), 0);
  const already = run.cards.filter((c) => c.in_collection).length;

  async function go(work: () => Promise<{ cards: number }>, say: (n: number) => string) {
    setBusy(true);
    setError(null);
    try {
      toast(say((await work()).cards), "success");
    } catch {
      setError(NOT_DONE);
    }
    await onDone();
    setBusy(false);
  }

  if (bins.length === 0 && already === 0) return null;
  return (
    <section className="sort-collect">
      <h2>Your collection</h2>
      {bins.length > 0 && (
        <>
          <p className="muted">Choose the bins whose cards you want in your collection.</p>
          {bins.map((bin) => (
            <label key={bin} className="sort-check">
              <input
                type="checkbox"
                checked={!leftOut.includes(bin)}
                onChange={(e) => setLeftOut(e.target.checked ? leftOut.filter((b) => b !== bin) : [...leftOut, bin])}
              />
              {bin === 0 ? "Check me" : run.bins[bin - 1].name}, {cardsText(ready(bin))}
            </label>
          ))}
          <button className="primary" disabled={busy || count === 0} onClick={() => void go(() => collectSortRun(run.id, chosen), (n) => `Added ${cardsText(n)}`)}>
            Add {cardsText(count)}
          </button>
        </>
      )}
      {already > 0 && (
        <p className="sort-added">
          <span>{cardsText(already)} from this run in your collection</span>
          <button className="link" disabled={busy} onClick={() => void go(() => uncollectSortRun(run.id), (n) => `Took out ${cardsText(n)}`)}>
            Take out again
          </button>
        </p>
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  );
}

const speak = (text: string) => {
  try {
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(new SpeechSynthesisUtterance(text));
  } catch {
    /* It is on the screen too. */
  }
};

export default function SortRunView({ runId, onBack }: { runId: number; onBack: () => void }) {
  const { run, failed, pending, unsent, latest, shoot, resend, settle, load } = useSortRun(runId);
  const { toast } = useToast();
  const [chosen, setChosen] = useState<number | null>(null);
  const [auto, setAuto] = useState(false);
  const [aloud, setAloud] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const spoken = useRef<number | null>(null);
  const row = latest === "empty" ? null : latest;

  useEffect(() => {
    if (!row || spoken.current === row.id) return;
    spoken.current = row.id;
    if (aloud) speak(row.bin === 0 ? "Check me" : String(row.bin));
  }, [row, aloud]);

  if (!run) {
    return failed ? (
      <section className="sorter">
        <p className="error">Could not load this run.</p>
        <button className="link" onClick={() => void load()}>Try again</button>
        <button className="link" onClick={onBack}>Back</button>
      </section>
    ) : (
      <div className="skeleton skeleton-block" aria-label="Loading the run" />
    );
  }

  const open = run.finished_at === null;
  const total = run.cards.length;
  const toSettle = run.cards.filter(needsYou);
  const listed = chosen === null ? (toSettle.length > 0 ? toSettle : run.cards) : run.cards.filter((c) => c.bin === chosen);
  const heading =
    chosen !== null
      ? chosen === 0 ? "Check me" : run.bins[chosen - 1].name
      : toSettle.length > 0 ? `${toSettle.length} for you to settle` : "Every card";

  async function onSettle(sorted: SortedCard, cardId: string, variant?: string) {
    setError(null);
    try {
      toast(`Put it in: ${placeText(await settle(sorted, cardId, variant ?? null))}`, "success");
    } catch {
      setError(NOT_DONE);
    }
  }

  async function finish() {
    setError(null);
    try {
      await finishSortRun(runId);
    } catch {
      setError(NOT_DONE);
    }
    await load();
  }

  return (
    <section className="sorter">
      <header className="sort-head">
        <button className="link" onClick={onBack}>Back</button>
        <h2>{run.name}</h2>
        <strong>{cardsText(total)}</strong>
      </header>
      {open && (
        <>
          <p className={`sort-answer${row?.bin === 0 ? " is-check" : ""}`} role="status">
            {pending > 0 ? (
              <span className="muted">Looking{pending > 1 ? `, ${pending} in line` : ""}…</span>
            ) : row ? (
              <>
                <strong>{placeText(row)}</strong>
                <span>{row.bin === 0 ? reasonText(row.reason) : row.card?.name}{row.price !== null && `, ${formatMoney(row.price)}`}</span>
              </>
            ) : (
              <span className="muted">
                {latest === "empty" ? "No card seen. If there is one, tap Scan card" : "Take a photo of a card and put it where the app says"}
              </span>
            )}
          </p>
          {unsent > 0 && (
            <p className="error sort-unsent">
              <span>{unsent === 1 ? "A photo was" : `${unsent} photos were`} not sent. Is your computer on?</span>
              <button className="link" onClick={resend}>Send again</button>
            </p>
          )}
          <CameraCapture onCapture={shoot} busy={pending >= MAX_IN_LINE} auto={auto} />
          <div className="sort-switches">
            <label className="stack-auto">
              <input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} />
              Take the photo for me
            </label>
            <label className="stack-auto">
              <input
                type="checkbox"
                checked={aloud}
                onChange={(e) => {
                  setAloud(e.target.checked);
                  // A phone only speaks after a tap has made it speak once.
                  if (e.target.checked) speak("On");
                }}
              />
              Say the bin out loud
            </label>
          </div>
        </>
      )}
      <Belt run={run} latest={open ? (row?.bin ?? null) : null} chosen={chosen} onChoose={setChosen} />
      {error && <p className="error" role="alert">{error}</p>}
      {open
        ? total > 0 && <button className="primary" disabled={pending > 0} onClick={() => void finish()}>Finish this run</button>
        : <Collect run={run} onDone={load} />}
      {total > 0 && (
        <section className="stack">
          <header>
            <h2>{heading}</h2>
            {chosen !== null && <button className="link" onClick={() => setChosen(null)}>Show all</button>}
          </header>
          {listed.length === 0 ? <p className="muted">This bin is empty.</p> : (
            <ul>{listed.slice(0, SHOWN).map((c) => <Row key={c.id} row={c} onSettle={onSettle} />)}</ul>
          )}
          {listed.length > SHOWN && <p className="muted small">The newest {SHOWN} of {listed.length}. Tap a bin to see only its cards.</p>}
        </section>
      )}
    </section>
  );
}
