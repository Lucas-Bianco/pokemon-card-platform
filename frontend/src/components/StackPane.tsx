import { useState } from "react";

import { scanReason } from "../lib/scanReason";
import type { Stack, StackCard } from "../lib/useStack";
import CameraCapture from "./CameraCapture";
import CandidatePicker from "./CandidatePicker";
import CardSearch from "./CardSearch";

// More photos than this in line and the camera waits, so a slow computer cannot fall
// minutes behind.
const MAX_IN_LINE = 6;
const AUTO_KEY = "cardplatform_auto_scan";

function savedAuto(): boolean {
  try {
    return localStorage.getItem(AUTO_KEY) === "1";
  } catch {
    return false;
  }
}

function title({ state, result, added }: StackCard): string {
  if (added) return added.name;
  if (state === "waiting") return "In line";
  if (state === "looking") return result?.card?.name ?? "Looking…";
  if (state === "failed") return "No answer";
  return result?.card?.name ?? (result?.status === "not_found" ? "No card found" : "Which card is this?");
}

function detail({ state, result, error }: StackCard): string | null {
  if (error) return error;
  const card = result?.card;
  switch (state) {
    case "failed":
      return "Check that your computer is on.";
    case "same":
      return "Same card as the one before. Do you have two?";
    case "skipped":
      return "Not added";
    case "added":
      return card ? `${card.set_name}, number ${card.number}` : "Added";
    case "ask":
      return card ? "Not added" : null;
    default:
      return null;
  }
}

function Row({ card, stack }: { card: StackCard; stack: Stack }) {
  const [open, setOpen] = useState(false);
  const [searching, setSearching] = useState(false);
  const { key, state, result } = card;
  const known = result?.status === "confident" ? result.card : null;
  const candidates = result?.candidates ?? [];
  const reason = result && !known ? scanReason(result) : null;
  const choosing = open && state === "ask";

  function pick(cardId: string) {
    setOpen(false);
    setSearching(false);
    void stack.pick(key, cardId);
  }

  return (
    <li className={`stack-card is-${state}`}>
      <div className="stack-row">
        <img src={card.photoUrl} alt="" />
        <div className="stack-text">
          <strong>{title(card)}</strong>
          {detail(card) && <span className={card.error ? "error" : "muted"}>{detail(card)}</span>}
        </div>
        <div className="stack-actions">
          {state === "added" && (
            <button className="link" onClick={() => void stack.undo(key)}>
              Undo
            </button>
          )}
          {state === "failed" && <button onClick={() => stack.retry(key)}>Try again</button>}
          {state === "same" && known && (
            <>
              <button onClick={() => pick(known.id)}>Add another</button>
              <button className="link" onClick={() => stack.skip(key)}>
                Skip
              </button>
            </>
          )}
          {state === "ask" && !open && <button onClick={() => setOpen(true)}>Choose</button>}
        </div>
      </div>
      {choosing && (
        <div className="stack-choose">
          {reason && <p className="scan-reason">{reason}</p>}
          {known && !searching && (
            <button className="primary" onClick={() => pick(known.id)}>
              Add {known.name}
            </button>
          )}
          {searching || candidates.length === 0 ? (
            <CardSearch disabled={false} onPick={pick} placeholder="Type the card's name" />
          ) : (
            <CandidatePicker
              candidates={candidates.filter((c) => c.card_id !== known?.id)}
              onPick={pick}
              onReject={() => setSearching(true)}
            />
          )}
          <button className="link" onClick={() => stack.skip(key)}>
            Leave this one out
          </button>
        </div>
      )}
    </li>
  );
}

/** The outcome of the newest photo that has one, for the line above the camera. */
function latest({ cards, missed }: Stack): string {
  if (missed) return "No card seen. If there is one, tap Scan card";
  const card = cards.find((c) => c.state !== "waiting" && c.state !== "looking");
  if (cards[0] && card !== cards[0]) return "Looking…";
  if (!card) return "Ready for the first card";
  if (card.state === "added") return `Added ${title(card)}`;
  if (card.state === "same") return `${title(card)} again? See below`;
  if (card.state === "skipped") return "Ready for the next card";
  return card.state === "failed" ? "No answer. See below" : "Not sure about that one. See below";
}

/** Scan card after card. Sure ones are added straight away; the rest wait in the list. */
export default function StackPane({ stack }: { stack: Stack }) {
  const { cards, pending, addedCount } = stack;
  const [auto, setAuto] = useState(savedAuto);
  const toSettle = cards.filter((c) => ["ask", "same", "failed"].includes(c.state)).length;
  const count = (n: number) => `${n} card${n === 1 ? "" : "s"}`;

  return (
    <>
      <p className="stack-latest" role="status">
        <span>{latest(stack)}</span>
        {addedCount > 0 && <strong>{addedCount} added</strong>}
      </p>
      <CameraCapture onCapture={stack.shoot} busy={pending >= MAX_IN_LINE} auto={auto} />
      <label className="stack-auto">
        <input
          type="checkbox"
          checked={auto}
          onChange={(event) => {
            const on = event.target.checked;
            setAuto(on);
            try {
              localStorage.setItem(AUTO_KEY, on ? "1" : "0");
            } catch {
              /* Not remembered, but it works. */
            }
          }}
        />
        Take the photo for me when a new card lies still
      </label>
      {cards.length === 0 ? (
        <p className="muted small scan-first-hint">
          Scan one card after another without waiting. Sure matches are added by themselves, and you
          can undo any of them. The rest wait here for you.
        </p>
      ) : (
        <section className="stack">
          <header>
            <h2>{count(addedCount)} added</h2>
            {toSettle > 0 && <p>{toSettle} to settle</p>}
            {pending === 0 && (
              <button className="link" onClick={stack.clear}>
                {toSettle > 0 ? "Clear the list" : "Start a new stack"}
              </button>
            )}
          </header>
          <ul>
            {cards.map((card) => (
              <Row key={card.key} card={card} stack={stack} />
            ))}
          </ul>
          {addedCount > 0 && (
            <p className="muted small">
              Added as the regular printing. If some are reverse holo, use Check printings under My cards.
            </p>
          )}
        </section>
      )}
    </>
  );
}
