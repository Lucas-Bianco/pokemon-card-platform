import { useCallback, useRef, useState } from "react";

import {
  addToCollection,
  batchRecognize,
  confirmScan,
  correctScan,
  locateCards,
  recognize,
  recordScan,
  removeHolding,
} from "./api/client";
import type { CollectionItem, RecognizeResponse } from "./api/types";
import AppShell from "./components/AppShell";
import type { AddedCard } from "./components/ScanResult";
import { useToast } from "./components/Toast";
import { cleanPlace, nextPlace, readPlace, rememberPlace } from "./lib/place";

const VARIANT = "normal";

const NOT_ADDED = "That card was not added. Check that your computer is on, then try again.";

function asAdded(item: CollectionItem, quantity: number): AddedCard {
  return {
    itemId: item.id,
    name: item.card_name,
    quantity,
    place: item.location ?? undefined,
    cardId: item.card_id,
    // Only when no printing was picked before adding.
    askPrinting: item.variant === "normal",
    restChecked: item.rest_checked ?? false,
  };
}

const NOT_PLACED = {
  not_owned: "This card is not in your collection yet. Choose New cards above to add it.",
  unsure:
    "You own different copies of this card, and a photo cannot say which one this is. Open the card under My cards to set its place.",
};

/** The name of the card the user settled on, which may be one of the lookalikes. */
function nameOf(result: RecognizeResponse | undefined, cardId: string): string {
  if (result?.card?.id === cardId) return result.card.name;
  return result?.candidates.find((c) => c.card_id === cardId)?.name ?? "this card";
}

// The variant picker offered per bulk cell. Bulk repeats the same option set so a per-cell override is
// always one of the strings the price/grading endpoints accept. Kept small —
// these are the three TCGplayer variants the backend resolves.
const BULK_VARIANTS = ["normal", "holofoil", "reverseHolofoil"];

// A 3x3 binder page is the default; the backend clamps to [1, 18].
const BULK_MAX_CARDS = 9;

// App owns the recognition state + scan-log callbacks (the project's only
// source of real-photo ground truth); navigation lives in AppShell.
export default function App() {
  const { toast } = useToast();
  const [result, setResult] = useState<RecognizeResponse | null>(null);
  const [scanId, setScanId] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  // Kept so a failed detection can be re-submitted with hand-placed corners rather
  // than making the user take the photo again.
  const [lastImage, setLastImage] = useState<Blob | null>(null);
  const [adjusting, setAdjusting] = useState(false);
  const [variant, setVariant] = useState(VARIANT);
  // What this result put in the collection; null until it is saved, and after an undo.
  const [added, setAdded] = useState<AddedCard | null>(null);
  const [addedCount, setAddedCount] = useState(0);

  // --- Bulk mode (Phase 4) --------------------------------------------------
  // Additive: the single-card state above is untouched. `mode` defaults to
  // "single" so the existing render + handlers behave identically until the
  // user opts into bulk. Per-cell state is kept parallel by index — results,
  // logged scan ids, per-cell overridden variants, and a small saved/failed
  // logging indicator. Prices are never fabricated: a null price flows through
  // to ScanResult → PriceLine → formatMoney → "—".
  const [mode, setMode] = useState<"single" | "bulk">("single");
  const [bulkResults, setBulkResults] = useState<RecognizeResponse[]>([]);
  const [bulkBatchId, setBulkBatchId] = useState<string | null>(null);
  const [bulkScanIds, setBulkScanIds] = useState<(number | null)[]>([]);
  const [bulkVariants, setBulkVariants] = useState<string[]>([]);
  const [bulkLogStatus, setBulkLogStatus] = useState<("saved" | "failed" | null)[]>([]);
  const [bulkBusy, setBulkBusy] = useState(false);
  const [bulkError, setBulkError] = useState<string | null>(null);
  const [bulkNote, setBulkNote] = useState<string | null>(null);
  const [bulkAdded, setBulkAdded] = useState<(AddedCard | null)[]>([]);
  const [bulkPlace, setBulkPlace] = useState(readPlace);
  const [bulkOwned, setBulkOwned] = useState(false);
  const [bulkCellNotes, setBulkCellNotes] = useState<(string | null)[]>([]);
  // What this page already put where. Sent again with each save, so that the second of
  // two equal cards counts as a second copy.
  const settled = useRef(new Map<number, { cardId: string; place: string; copies: number }>());

  // Shared by the initial capture and the corner re-submission, so a corner-adjusted
  // scan is logged exactly like any other — the scan log is the project's only source
  // of real-photo ground truth and must not have a hole where the fallback was used.
  const runRecognition = useCallback(async (image: Blob, corners?: [number, number][]) => {
    setBusy(true);
    setError(null);
    setNote(null);
    try {
      const response = await recognize(image, { rectify: true, variant: VARIANT, corners });
      setResult(response);
      setVariant(VARIANT);
      setAdded(null);
      // Log every scan, including failures — the not_found cases are the ones worth
      // studying, and this is the project's only source of real-photo ground truth.
      const scan = await recordScan(image, response).catch(() => null);
      setScanId(scan?.id ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Scan failed.");
    } finally {
      setBusy(false);
      setAdjusting(false);
    }
  }, []);

  const handleCapture = useCallback(
    async (image: Blob) => {
      setLastImage(image);
      await runRecognition(image);
    },
    [runRecognition],
  );

  const handleCorners = useCallback(
    async (corners: [number, number][]) => {
      if (lastImage) await runRecognition(lastImage, corners);
    },
    [lastImage, runRecognition],
  );

  // Says "added" only once the server has saved it. Resolves to whether it was.
  const add = useCallback(
    async (cardId: string, acquiredPrice: number | null, quantity: number) => {
      setError(null);
      setNote(null);
      try {
        const item = await addToCollection(cardId, variant, acquiredPrice, quantity);
        setAdded(asAdded(item, quantity));
        setAddedCount((n) => n + quantity);
        return true;
      } catch {
        setError(NOT_ADDED);
        return false;
      }
    },
    [variant],
  );

  const handleConfirm = useCallback(
    async (acquiredPrice: number | null, quantity: number) => {
      if (!result?.card || !(await add(result.card.id, acquiredPrice, quantity))) return false;
      if (scanId !== null) await confirmScan(scanId).catch(() => null);
      return true;
    },
    [result, scanId, add],
  );

  const handlePick = useCallback(
    async (cardId: string, acquiredPrice: number | null, quantity: number) => {
      if (!(await add(cardId, acquiredPrice, quantity))) return false;
      if (scanId !== null) await correctScan(scanId, cardId).catch(() => null);
      return true;
    },
    [scanId, add],
  );

  const handleUndo = useCallback(async () => {
    if (!added) return;
    try {
      await removeHolding(added.itemId, added.quantity);
      setAdded(null);
      setAddedCount((n) => n - added.quantity);
      setError(null);
    } catch {
      setError("That was not undone. You can remove the card under My cards.");
    }
  }, [added]);

  const handleReject = useCallback(() => setError(null), []);

  const handleRescan = useCallback(() => {
    setResult(null);
    setScanId(null);
    setNote(null);
    setError(null);
    setLastImage(null);
    setAdjusting(false);
    setVariant(VARIANT);
    setAdded(null);
  }, []);

  // Switching modes clears the other mode's state so a stale single-card result
  // never coexists with a stale bulk grid. The single-card state reset mirrors
  // handleRescan so the toggle is a clean slate in both directions.
  const switchMode = useCallback(
    (next: "single" | "bulk") => {
      if (next === "bulk") {
        setResult(null);
        setScanId(null);
        setNote(null);
        setError(null);
        setLastImage(null);
        setAdjusting(false);
        setAdded(null);
      } else {
        setBulkResults([]);
        setBulkBatchId(null);
        setBulkScanIds([]);
        setBulkVariants([]);
        setBulkAdded([]);
        setBulkCellNotes([]);
        settled.current.clear();
        setBulkLogStatus([]);
        setBulkError(null);
        setBulkNote(null);
      }
      setMode(next);
    },
    [],
  );

  // Bulk recognition: one binder-page photo → N independent verdicts. Each card
  // is logged via recordScan with batch_id + batch_index + the rectified crop
  // threaded through, so the scan log keeps its per-card granularity. Logging
  // failures are surfaced per cell (saved/failed) rather than swallowed — the
  // scan log is the project's only real-photo ground truth.
  const runBulkRecognition = useCallback(async (image: Blob) => {
    setBulkBusy(true);
    setBulkError(null);
    setBulkNote(null);
    setBulkResults([]);
    setBulkScanIds([]);
    setBulkVariants([]);
    setBulkAdded([]);
    setBulkCellNotes([]);
    settled.current.clear();
    setBulkLogStatus([]);
    setBulkBatchId(null);
    try {
      const response = await batchRecognize(image, VARIANT, BULK_MAX_CARDS);
      const n = response.results.length;
      setBulkResults(response.results);
      setBulkBatchId(response.batch_id);
      setBulkScanIds(new Array(n).fill(null));
      setBulkVariants(new Array(n).fill(VARIANT));
      setBulkAdded(new Array(n).fill(null));
      setBulkLogStatus(new Array(n).fill(null));
      // Log each card in parallel; settle each cell's status independently so
      // one slow/failed POST never blocks the others or the grid render.
      response.results.forEach((res, i) => {
        recordScan(image, res, {
          batch_id: response.batch_id,
          batch_index: i,
          rectified_path: res.rectified_path ?? null,
          variant: VARIANT,
        })
          .then((scan) => {
            setBulkScanIds((prev) => {
              const next = [...prev];
              next[i] = scan.id;
              return next;
            });
            setBulkLogStatus((prev) => {
              const next = [...prev];
              next[i] = "saved";
              return next;
            });
          })
          .catch(() => {
            setBulkLogStatus((prev) => {
              const next = [...prev];
              next[i] = "failed";
              return next;
            });
          });
      });
    } catch (err) {
      setBulkError(err instanceof Error ? err.message : "Bulk scan failed.");
    } finally {
      setBulkBusy(false);
    }
  }, []);

  const handleBulkCapture = useCallback(
    async (image: Blob) => {
      await runBulkRecognition(image);
    },
    [runBulkRecognition],
  );

  const setCellAdded = useCallback((i: number, value: AddedCard | null) => {
    setBulkAdded((prev) => prev.map((a, at) => (at === i ? value : a)));
  }, []);

  /** Save where cards that are already owned are. Resolves to how many were saved. */
  const savePlaces = useCallback(
    async (cells: { i: number; cardId: string }[]) => {
      const place = cleanPlace(bulkPlace);
      if (!place) {
        setBulkError("Type where this page is first.");
        return 0;
      }
      setBulkError(null);
      setBulkNote(null);
      const before = [...settled.current.values()]
        .filter((s) => s.place === place)
        .flatMap((s) => Array<string>(s.copies).fill(s.cardId));
      try {
        const answers = await locateCards([...before, ...cells.map((c) => c.cardId)], place);
        rememberPlace(place);
        let saved = 0;
        cells.forEach(({ i, cardId }, at) => {
          const { status, moved_from } = answers[before.length + at];
          if (status === "saved") {
            saved += 1;
            settled.current.set(i, { cardId, place, copies: 1 });
            const name = nameOf(bulkResults[i], cardId);
            setCellAdded(i, { itemId: 0, name, quantity: 1, place, movedFrom: moved_from, owned: true });
          }
          setBulkCellNotes((prev) => {
            const next = [...prev];
            next[i] = status === "saved" ? null : NOT_PLACED[status];
            return next;
          });
        });
        return saved;
      } catch {
        setBulkError("That was not saved. Check that your computer is on, then try again.");
        return 0;
      }
    },
    [bulkPlace, bulkResults, setCellAdded],
  );

  const bulkSave = useCallback(
    async (i: number, cardId: string, acquiredPrice: number | null, quantity: number) => {
      const place = cleanPlace(bulkPlace);
      const variant = bulkVariants[i] ?? VARIANT;
      const item = await addToCollection(cardId, variant, acquiredPrice, quantity, place || null);
      if (place) {
        rememberPlace(place);
        settled.current.set(i, { cardId, place, copies: quantity });
      }
      setCellAdded(i, asAdded(item, quantity));
    },
    [bulkPlace, bulkVariants, setCellAdded],
  );

  const bulkAdd = useCallback(
    async (i: number, cardId: string, acquiredPrice: number | null, quantity: number) => {
      if (bulkOwned) return (await savePlaces([{ i, cardId }])) === 1;
      setBulkError(null);
      setBulkNote(null);
      try {
        await bulkSave(i, cardId, acquiredPrice, quantity);
        return true;
      } catch {
        setBulkError(NOT_ADDED);
        return false;
      }
    },
    [bulkOwned, savePlaces, bulkSave],
  );

  const handleBulkConfirm = useCallback(
    async (i: number, acquiredPrice: number | null, quantity: number) => {
      const card = bulkResults[i]?.card;
      if (!card || !(await bulkAdd(i, card.id, acquiredPrice, quantity))) return false;
      const scanId = bulkScanIds[i] ?? null;
      if (scanId !== null) await confirmScan(scanId).catch(() => null);
      return true;
    },
    [bulkResults, bulkScanIds, bulkAdd],
  );

  const handleBulkPick = useCallback(
    async (i: number, cardId: string, acquiredPrice: number | null, quantity: number) => {
      if (!(await bulkAdd(i, cardId, acquiredPrice, quantity))) return false;
      const scanId = bulkScanIds[i] ?? null;
      if (scanId !== null) await correctScan(scanId, cardId).catch(() => null);
      return true;
    },
    [bulkScanIds, bulkAdd],
  );

  const handleBulkUndo = useCallback(
    async (i: number) => {
      const cell = bulkAdded[i];
      if (!cell) return;
      try {
        await removeHolding(cell.itemId, cell.quantity);
        settled.current.delete(i);
        setCellAdded(i, null);
        setBulkNote(null);
      } catch {
        setBulkError("That was not undone. You can remove the card under My cards.");
      }
    },
    [bulkAdded, setCellAdded],
  );

  const handleBulkReject = useCallback(() => setBulkError(null), []);

  // Per-cell rescan is not feasible without per-cell crops, so a per-cell
  // "Scan another" resets the whole batch — the user re-shoots the page. This
  // matches the cell's "Scan another" affordance honestly rather than no-op'ing.
  const handleBulkRescan = useCallback(() => {
    // The next photo is usually the next page.
    if (settled.current.size > 0) setBulkPlace((place) => nextPlace(cleanPlace(place)));
    settled.current.clear();
    setBulkCellNotes([]);
    setBulkResults([]);
    setBulkBatchId(null);
    setBulkScanIds([]);
    setBulkVariants([]);
    setBulkAdded([]);
    setBulkLogStatus([]);
    setBulkError(null);
    setBulkNote(null);
  }, []);

  const handleBulkVariantChange = useCallback((i: number, variant: string) => {
    setBulkVariants((prev) => {
      const next = [...prev];
      next[i] = variant;
      return next;
    });
  }, []);

  // Every sure result that is not in the collection yet, one at a time so two copies of
  // a card count as two. A failure stops nothing and is counted, never reported as added.
  const handleBulkAddAll = useCallback(async () => {
    setBulkBusy(true);
    setBulkError(null);
    setBulkNote(null);
    const cards = (n: number) => `${n} card${n === 1 ? "" : "s"}`;
    if (bulkOwned) {
      const cells = bulkResults.flatMap(({ status, card }, i) =>
        status === "confident" && card && !bulkAdded[i] ? [{ i, cardId: card.id }] : [],
      );
      const saved = await savePlaces(cells);
      if (saved > 0) toast(`Saved the place of ${cards(saved)}.`, "success");
      setBulkBusy(false);
      return;
    }
    let done = 0;
    let failed = 0;
    for (let i = 0; i < bulkResults.length; i++) {
      const { status, card } = bulkResults[i];
      if (status !== "confident" || !card || bulkAdded[i]) continue;
      try {
        await bulkSave(i, card.id, null, 1);
        done += 1;
      } catch {
        failed += 1;
      }
    }
    setBulkBusy(false);
    if (done > 0) {
      setBulkNote(`Added ${cards(done)} to your cards.`);
      toast(`Added ${cards(done)} to your cards.`, "success");
    }
    if (failed > 0) setBulkError(`${cards(failed)} could not be added. Try again.`);
  }, [bulkResults, bulkAdded, bulkOwned, savePlaces, bulkSave, toast]);

  const canAdjust =
    lastImage !== null && (result?.status === "not_found" || result?.status === "ambiguous");

  return (
    <AppShell
      scan={{
        result,
        variant,
        scanId,
        added,
        addedCount,
        onUndo: handleUndo,
        onPrinting: setAdded,
        onVariantChange: setVariant,
        busy,
        error,
        note,
        adjusting,
        lastImage,
        canAdjust,
        onCapture: handleCapture,
        onCorners: handleCorners,
        onConfirm: handleConfirm,
        onPick: handlePick,
        onReject: handleReject,
        onRescan: handleRescan,
        onAdjust: () => setAdjusting(true),
        onCancelAdjust: () => setAdjusting(false),
        // Bulk mode (additive). `bulk` is null in single mode so AppShell's
        // ScanPane never touches it on the single-card path.
        mode,
        onToggleMode: switchMode,
        bulk: mode === "bulk"
          ? {
              results: bulkResults,
              batchId: bulkBatchId,
              scanIds: bulkScanIds,
              variants: bulkVariants,
              logStatus: bulkLogStatus,
              busy: bulkBusy,
              error: bulkError,
              note: bulkNote,
              added: bulkAdded,
              onUndo: handleBulkUndo,
              onPrinting: setCellAdded,
              variantOptions: BULK_VARIANTS,
              onCapture: handleBulkCapture,
              onConfirm: handleBulkConfirm,
              onPick: handleBulkPick,
              onReject: handleBulkReject,
              onRescan: handleBulkRescan,
              onVariantChange: handleBulkVariantChange,
              onAddAll: handleBulkAddAll,
              place: bulkPlace,
              onPlaceChange: setBulkPlace,
              owned: bulkOwned,
              onOwnedChange: setBulkOwned,
              cellNotes: bulkCellNotes,
            }
          : null,
      }}
    />
  );
}