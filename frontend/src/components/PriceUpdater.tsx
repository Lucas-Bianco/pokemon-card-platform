import { useEffect, useRef, useState } from "react";

import { getPriceRefresh, startPriceRefresh } from "../api/client";
import type { PriceRefresh } from "../api/types";

const POLL_MS = 3000;

function summary(s: PriceRefresh): string {
  if (s.failed === s.total) return "The price source did not answer. Your old prices are still here.";
  const parts = [s.updated === 0 ? "Nothing newer to get." : `${s.updated} of ${s.total} cards got new prices.`];
  if (s.failed > 0) parts.push(`${s.failed} could not be checked, so try again later.`);
  return parts.join(" ");
}

/** Gets new prices for every card you own. The PC does the work, so leaving is fine. */
export default function PriceUpdater({ onUpdated }: { onUpdated: () => Promise<void> }) {
  const [status, setStatus] = useState<PriceRefresh | null>(null);
  const [finished, setFinished] = useState(false);
  const [error, setError] = useState(false);
  const running = status?.running === true;
  const refresh = useRef(onUpdated);
  refresh.current = onUpdated;

  // An update may already be going, started before the app was closed.
  useEffect(() => {
    let live = true;
    getPriceRefresh()
      .then((s) => live && s.running && setStatus(s))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, []);

  useEffect(() => {
    if (!running) return;
    let live = true;
    const timer = setInterval(() => {
      getPriceRefresh()
        .then((s) => {
          if (!live) return;
          setStatus(s);
          if (!s.running) {
            setFinished(true);
            void refresh.current();
          }
        })
        // One missed check is not the end of the update.
        .catch(() => undefined);
    }, POLL_MS);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, [running]);

  async function start() {
    setError(false);
    setFinished(false);
    try {
      setStatus(await startPriceRefresh());
    } catch {
      setError(true);
    }
  }

  return (
    <div className="price-updater">
      <button className="link" onClick={() => void start()} disabled={running}>
        {running ? "Updating prices…" : "Update prices"}
      </button>
      <span className="muted small" role="status">
        {running && status.total > 0 && `${status.done} of ${status.total} checked. You can leave this page.`}
        {!running && finished && status && summary(status)}
        {error && "Could not start. Try again."}
      </span>
    </div>
  );
}
