import { useCallback, useEffect, useRef, useState } from "react";

import { getSortRun, getSortRunCards, settleSortedCard, sortPhoto } from "../api/sorter";
import type { SortedCard, SortRunDetail } from "../api/sorter";

const LOOK_EVERY_MS = 3000;

interface Waiting {
  id: string;
  photo: Blob;
  byItself: boolean;
}

const newId = () => crypto.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`;

/** One run: its cards, the photos in line, and what the machine adds meanwhile. */
export function useSortRun(runId: number) {
  const [run, setRun] = useState<SortRunDetail | null>(null);
  const [failed, setFailed] = useState(false);
  const [pending, setPending] = useState(0);
  const [unsent, setUnsent] = useState<Waiting[]>([]);
  const [latest, setLatest] = useState<SortedCard | "empty" | null>(null);
  const line = useRef<Promise<void>>(Promise.resolve());
  const inLine = useRef(0);
  const total = useRef(0);

  const load = useCallback(async () => {
    try {
      const fresh = await getSortRunCards(runId);
      total.current = fresh.cards.length;
      setRun(fresh);
      setFailed(false);
      return fresh;
    } catch {
      setFailed(true);
      return null;
    }
  }, [runId]);

  useEffect(() => void load(), [load]);

  const open = run !== null && run.finished_at === null;
  // The machine sends its own photos, so look now and then for cards that came from there.
  useEffect(() => {
    if (!open) return;
    const timer = window.setInterval(() => {
      if (document.hidden || inLine.current > 0) return;
      getSortRun(runId)
        .then(async (now) => {
          const cards = now.counts.reduce((a, b) => a + b, 0);
          if (inLine.current > 0 || (cards === total.current && now.finished_at === null)) return;
          const fresh = await load();
          if (fresh?.cards[0]) setLatest(fresh.cards[0]);
        })
        .catch(() => undefined);
    }, LOOK_EVERY_MS);
    return () => window.clearInterval(timer);
  }, [open, runId, load]);

  const send = useCallback(
    (waiting: Waiting) => {
      inLine.current += 1;
      setPending(inLine.current);
      line.current = line.current.then(async () => {
        try {
          const row = await sortPhoto(runId, waiting.id, waiting.photo, waiting.byItself);
          setLatest(row ?? "empty");
          if (row) await load();
        } catch {
          setUnsent((prev) => [...prev, waiting]);
        }
        inLine.current -= 1;
        setPending(inLine.current);
      });
    },
    [runId, load],
  );

  const shoot = useCallback(
    (photo: Blob, byItself: boolean) => send({ id: newId(), photo, byItself }),
    [send],
  );

  const resend = useCallback(() => {
    setUnsent([]);
    unsent.forEach(send);
  }, [unsent, send]);

  const settle = useCallback(
    async (row: SortedCard, cardId: string, variant: string | null = null) => {
      const placed = await settleSortedCard(row.id, cardId, variant);
      await load();
      return placed;
    },
    [load],
  );

  return { run, failed, pending, unsent: unsent.length, latest, shoot, resend, settle, load };
}
