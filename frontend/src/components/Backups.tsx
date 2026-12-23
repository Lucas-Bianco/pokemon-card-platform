import { useEffect, useState } from "react";

import { backupUrl, createBackup, getBackups } from "../api/client";
import type { Backup } from "../api/types";

function megabytes(size: number): string {
  return `${Math.max(1, Math.round(size / 1_000_000))} MB`;
}

/** Your cards, prices paid and scan photos in one file. */
export default function Backups() {
  const [backups, setBackups] = useState<Backup[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    getBackups()
      .then((b) => live && setBackups(b))
      .catch(() => live && setError("Could not check your backups."));
    return () => {
      live = false;
    };
  }, []);

  async function make() {
    setBusy(true);
    setError(null);
    try {
      const made = await createBackup();
      setBackups((all) => [made, ...(all ?? []).filter((b) => b.name !== made.name)]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "The backup was not made. Try again.");
    } finally {
      setBusy(false);
    }
  }

  const latest = backups?.[0];
  return (
    <div className="channel-card backups">
      <div className="channel-head">
        <strong>Backup</strong>
        {backups && (
          <span className="muted small">
            {latest ? `Last one ${new Date(latest.created_at).toLocaleDateString()}` : "None yet"}
          </span>
        )}
      </div>
      <p className="muted small">
        One file with your cards, what you paid, price history and scan photos. It is kept on your
        computer, so save a copy somewhere else too in case the drive fails.
      </p>
      {error && <p className="error">{error}</p>}
      <div className="backup-actions">
        <button className="link" onClick={() => void make()} disabled={busy}>
          {busy ? "Backing up…" : "Back up now"}
        </button>
        {latest && (
          <a className="link" href={backupUrl(latest.name)} download={latest.name}>
            Save a copy ({megabytes(latest.size)})
          </a>
        )}
      </div>
    </div>
  );
}
