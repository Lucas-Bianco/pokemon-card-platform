import { useCallback, useRef, useState } from "react";

import {
  addToCollection,
  confirmScan,
  correctScan,
  recognize,
  recordScan,
  removeHolding,
} from "../api/client";
import type { RecognizeResponse } from "../api/types";
import type { AddedCard } from "../components/ScanResult";
import { asAdded } from "./added";

const VARIANT = "normal";

/** waiting: its photo is in line. looking: being recognised or saved. added: in the
 *  collection. ask: not sure which card. same: the card before it again, so maybe a
 *  second photo of one card. failed: no answer from the computer. skipped: left out. */
export type StackState = "waiting" | "looking" | "added" | "ask" | "same" | "failed" | "skipped";

export interface StackCard {
  key: number;
  photo: Blob;
  photoUrl: string;
  state: StackState;
  result?: RecognizeResponse;
  scanId?: number | null;
  added?: AddedCard;
  error?: string;
}

export interface Stack {
  cards: StackCard[];
  /** Photos still in line, including the one being looked at. */
  pending: number;
  addedCount: number;
  /** The camera took the last photo by itself and there was no card in it. */
  missed: boolean;
  shoot: (photo: Blob, byItself?: boolean) => void;
  pick: (key: number, cardId: string) => Promise<void>;
  skip: (key: number) => void;
  undo: (key: number) => Promise<void>;
  retry: (key: number) => void;
  clear: () => void;
}

const buzz = (pattern: number | number[]) => {
  try {
    navigator.vibrate?.(pattern);
  } catch {
    /* A nicety only. */
  }
};

/** Card after card without waiting: photos line up and are looked at one at a time. It
 *  lives above the scan screen, so leaving that screen loses nothing. */
export function useStack(): Stack {
  const [cards, setCards] = useState<StackCard[]>([]);
  const nextKey = useRef(1);
  const [missed, setMissed] = useState(false);
  const line = useRef<Promise<void>>(Promise.resolve());
  // Saving has its own line, so the next photo does not wait for it. One at a time: two
  // copies of a card saved at once could end up as two entries.
  const saving = useRef<Promise<void>>(Promise.resolve());
  // The last card a photo was sure about, to notice the same card twice in a row.
  const last = useRef<string | null>(null);
  const busy = useRef(new Set<number>());

  const change = useCallback((key: number, values: Partial<StackCard>) => {
    setCards((prev) => prev.map((c) => (c.key === key ? { ...c, ...values } : c)));
  }, []);

  const save = useCallback(
    async (key: number, cardId: string, scanId: number | null, sure: boolean, otherwise: StackState) => {
      change(key, { state: "looking", error: undefined });
      try {
        const item = await addToCollection(cardId, VARIANT, null, 1);
        change(key, { state: "added", added: asAdded(item, 1) });
        buzz(40);
      } catch {
        change(key, { state: otherwise, error: "Not added. Check that your computer is on, then try again." });
        return;
      }
      if (scanId !== null) {
        await (sure ? confirmScan(scanId) : correctScan(scanId, cardId)).catch(() => null);
      }
    },
    [change],
  );

  const look = useCallback(
    async (key: number, photo: Blob, byItself: boolean) => {
      change(key, { state: "looking", error: undefined });
      let result: RecognizeResponse;
      try {
        result = await recognize(photo, { rectify: true, variant: VARIANT });
      } catch {
        change(key, { state: "failed" });
        buzz([40, 60, 40]);
        return;
      }
      if (byItself && result.status === "not_found") {
        // An empty table, or a hand. Say so, but leave nothing to settle.
        setCards((prev) => prev.filter((c) => c.key !== key));
        setMissed(true);
        return;
      }
      const card = result.status === "confident" ? result.card : null;
      const again = card !== null && card.id === last.current;
      last.current = card?.id ?? null;
      change(key, { result });
      saving.current = saving.current.then(async () => {
        const scan = await recordScan(photo, result).catch(() => null);
        const scanId = scan?.id ?? null;
        change(key, { scanId });
        if (card && !again) {
          await save(key, card.id, scanId, true, "ask");
        } else {
          change(key, { state: again ? "same" : "ask" });
          buzz([40, 60, 40]);
        }
      });
    },
    [change, save],
  );

  const enqueue = useCallback(
    (key: number, photo: Blob, byItself = false) => {
      line.current = line.current.then(() => look(key, photo, byItself));
    },
    [look],
  );

  const shoot = useCallback(
    (photo: Blob, byItself = false) => {
      const key = nextKey.current++;
      setMissed(false);
      const photoUrl = URL.createObjectURL(photo);
      setCards((prev) => [{ key, photo, photoUrl, state: "waiting" }, ...prev]);
      enqueue(key, photo, byItself);
    },
    [enqueue],
  );

  const retry = useCallback(
    (key: number) => {
      const card = cards.find((c) => c.key === key);
      if (!card || card.state !== "failed") return;
      change(key, { state: "waiting" });
      enqueue(key, card.photo);
    },
    [cards, change, enqueue],
  );

  const pick = useCallback(
    async (key: number, cardId: string) => {
      const card = cards.find((c) => c.key === key);
      if (!card || busy.current.has(key)) return;
      busy.current.add(key);
      const sure = card.result?.status === "confident" && card.result.card?.id === cardId;
      await save(key, cardId, card.scanId ?? null, sure, card.state);
      busy.current.delete(key);
    },
    [cards, save],
  );

  const undo = useCallback(
    async (key: number) => {
      const card = cards.find((c) => c.key === key);
      if (!card?.added || busy.current.has(key)) return;
      busy.current.add(key);
      try {
        await removeHolding(card.added.itemId, 1);
        change(key, { state: "ask", added: undefined, error: undefined });
      } catch {
        change(key, { error: "Not undone. You can remove the card under My cards." });
      }
      busy.current.delete(key);
    },
    [cards, change],
  );

  const skip = useCallback((key: number) => change(key, { state: "skipped" }), [change]);

  const clear = useCallback(() => {
    cards.forEach((c) => URL.revokeObjectURL(c.photoUrl));
    setCards([]);
    setMissed(false);
    last.current = null;
  }, [cards]);

  return {
    cards,
    pending: cards.filter((c) => c.state === "waiting" || c.state === "looking").length,
    addedCount: cards.filter((c) => c.state === "added").length,
    missed,
    shoot,
    pick,
    skip,
    undo,
    retry,
    clear,
  };
}
