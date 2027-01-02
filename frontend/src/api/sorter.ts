/** The card sorter's calls. The machine uses the same ones as this app. */

export const KINDS = ["Pokémon", "Trainer", "Energy"] as const;
export const TYPES = [
  "Grass", "Fire", "Water", "Lightning", "Psychic", "Fighting",
  "Darkness", "Metal", "Dragon", "Fairy", "Colorless",
] as const;
export const MAX_BINS = 19;

export interface SortBin {
  name: string;
  min_price: number | null;
  max_price: number | null;
  set_ids: string[];
  kinds: string[];
  types: string[];
  not_owned: boolean;
}

export interface SortSetup {
  id: number;
  name: string;
  bins: SortBin[];
}

export interface SortRun {
  id: number;
  name: string;
  bins: SortBin[];
  started_at: string;
  finished_at: string | null;
  /** Cards per bin; index 0 is "check me". */
  counts: number[];
}

export interface SorterCard {
  card_id: string;
  name: string;
  set_name: string;
  number: string;
  image_small: string | null;
}

export interface SortedCard {
  id: number;
  photo_id: string;
  /** 0 is "check me", and `reason` says why. */
  bin: number;
  bin_name: string;
  reason: string | null;
  /** The bin for a card that the machine couldn't put there itself. */
  belongs_in?: string | null;
  card: SorterCard | null;
  variant: string | null;
  price: number | null;
  price_updated_at: string | null;
  settled: boolean;
  in_collection: boolean;
  has_photo: boolean;
  candidates: SorterCard[];
  printings: { variant: string; price: number | null }[];
}

export interface SortRunDetail extends SortRun {
  cards: SortedCard[];
}

export interface MachineBin {
  number: number;
  /** Null is a free bin, 0 is "check me". Several bins can hold one pile. */
  pile: number | null;
  pile_name: string | null;
  count: number;
  holds: number;
  full: boolean;
  there: boolean;
  ask: boolean;
}

export interface MachineStatus {
  state: "ready" | "running" | "paused" | "stopped" | "finished";
  reason: string;
  pausing: boolean;
  run: { id: number; name: string; kind: string } | null;
  cards: number;
  check_me: number;
  per_hour: number | null;
  bins: MachineBin[];
}

const BASE = "/api/sorter";

async function call<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await fetch(`${BASE}${path}`, {
    method,
    ...(body === undefined
      ? {}
      : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  });
  if (!response.ok) throw new Error(`request failed: ${response.status}`);
  return (response.status === 204 ? null : await response.json()) as T;
}

export const getSortSetups = () => call<SortSetup[]>("/setups");
export const saveSortSetup = (setup: { id?: number; name: string; bins: SortBin[] }) =>
  call<SortSetup>(
    setup.id === undefined ? "/setups" : `/setups/${setup.id}`,
    setup.id === undefined ? "POST" : "PUT",
    { name: setup.name, bins: setup.bins },
  );
export const deleteSortSetup = (id: number) => call<null>(`/setups/${id}`, "DELETE");

/** Null when the machine is off, or there is none. */
export const getMachine = () => call<MachineStatus | null>("/machine");
export const pauseMachine = () => call<null>("/machine/pause", "POST");

export const getSortRuns = () => call<SortRun[]>("/runs");
export const startSortRun = (setupId: number) => call<SortRun>("/runs", "POST", { setup_id: setupId });
export const getSortRun = (id: number) => call<SortRun>(`/runs/${id}`);
export const getSortRunCards = (id: number) => call<SortRunDetail>(`/runs/${id}/cards`);
export const finishSortRun = (id: number) => call<SortRun>(`/runs/${id}/finish`, "POST");
export const collectSortRun = (id: number, bins: number[]) =>
  call<{ cards: number }>(`/runs/${id}/collect`, "POST", { bins });
export const uncollectSortRun = (id: number) => call<{ cards: number }>(`/runs/${id}/uncollect`, "POST");
export const settleSortedCard = (id: number, cardId: string, variant: string | null = null) =>
  call<SortedCard>(`/cards/${id}/settle`, "POST", { card_id: cardId, variant });
export const sortedPhotoUrl = (id: number) => `${BASE}/cards/${id}/photo`;

/** Null when `skipEmpty` is set and there was no card in the photo. The same `photoId`
 *  always gets the same answer, so sending a photo again never sorts it twice. */
export async function sortPhoto(
  runId: number,
  photoId: string,
  photo: Blob,
  skipEmpty: boolean,
): Promise<SortedCard | null> {
  const params = new URLSearchParams({ photo_id: photoId, skip_empty: String(skipEmpty) });
  const body = new FormData();
  body.append("file", photo, "card.jpg");
  const response = await fetch(`${BASE}/runs/${runId}/cards?${params}`, { method: "POST", body });
  if (response.status === 204) return null;
  if (!response.ok) throw new Error(`request failed: ${response.status}`);
  return (await response.json()) as SortedCard;
}
