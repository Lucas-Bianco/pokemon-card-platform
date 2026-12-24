import { useEffect, useState } from "react";

import {
  backupUrl,
  createBackup,
  getBackupContents,
  getBackups,
  getBackupSchedule,
  restoreBackup,
} from "../api/client";
import type { Backup, BackupContents, BackupSchedule } from "../api/types";

function megabytes(size: number): string {
  return `${Math.max(1, Math.round(size / 1_000_000))} MB`;
}

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
const when = (b: Backup) =>
  new Date(b.created_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });

/** Go back to an earlier backup: pick one, compare it with now, then confirm. */
function Restore({ backups, onRestored }: { backups: Backup[]; onRestored: (before: Backup) => void }) {
  const [chosen, setChosen] = useState<Backup | null>(null);
  const [contents, setContents] = useState<{ backup: BackupContents; now: BackupContents } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  async function choose(backup: Backup) {
    setChosen(backup);
    setContents(null);
    setError(null);
    setDone(null);
    setBusy(true);
    try {
      setContents(await getBackupContents(backup.name));
    } catch (err) {
      setError(err instanceof Error ? err.message : "That backup could not be read.");
      setChosen(null);
    } finally {
      setBusy(false);
    }
  }

  async function restore(backup: Backup) {
    setBusy(true);
    setError(null);
    try {
      const { now, before } = await restoreBackup(backup.name);
      setDone(
        `Done. You have ${plural(now.cards, "card")}. To undo this, go back to the one from ${when(before)}.`,
      );
      setChosen(null);
      onRestored(before);
    } catch (err) {
      setError(err instanceof Error ? err.message : "That did not work. Nothing was changed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className="backup-restore">
      <summary>Go back to a backup</summary>
      {done && (
        <p className="restored" role="status">
          {done}
        </p>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {chosen ? (
        <div className="restore-check">
          <strong>{when(chosen)}</strong>
          {contents ? (
            <>
              <p>
                That backup has {plural(contents.backup.cards, "card")}. You have{" "}
                {plural(contents.now.cards, "card")} now.
              </p>
              <p className="muted small">
                Your cards, what you paid, sales and scan answers go back to how they were then. Today
                is backed up first, so you can undo this. Photos and newer prices are kept.
              </p>
            </>
          ) : (
            <p className="muted">Checking that backup…</p>
          )}
          <div className="backup-actions">
            <button className="primary" disabled={busy || !contents} onClick={() => void restore(chosen)}>
              {busy && contents ? "Going back…" : "Go back to this"}
            </button>
            <button className="link" disabled={busy && !!contents} onClick={() => setChosen(null)}>
              Cancel
            </button>
          </div>
        </div>
      ) : (
        <ul className="backup-list">
          {backups.map((b) => (
            <li key={b.name}>
              <button disabled={busy} onClick={() => void choose(b)}>
                {when(b)}
              </button>
            </li>
          ))}
        </ul>
      )}
    </details>
  );
}

/** Your cards, prices paid and scan photos in one file. */
export default function Backups() {
  const [backups, setBackups] = useState<Backup[] | null>(null);
  const [schedule, setSchedule] = useState<BackupSchedule | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    getBackups()
      .then((b) => live && setBackups(b))
      .catch(() => live && setError("Could not check your backups."));
    // Only adds a line of text, so nothing is said when it fails.
    getBackupSchedule()
      .then((s) => live && setSchedule(s))
      .catch(() => undefined);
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
      {schedule?.automatic && !schedule.full && (
        <p className="muted small">Backs up by itself each day that something changed.</p>
      )}
      {schedule?.full && (
        <p className="error">
          Automatic backups have stopped: they reached the {schedule.limit_gb} GB set aside. Move some
          old ones off your computer to make room.
        </p>
      )}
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
      {latest && (
        <Restore backups={backups} onRestored={(before) => setBackups((all) => [before, ...(all ?? [])])} />
      )}
    </div>
  );
}
