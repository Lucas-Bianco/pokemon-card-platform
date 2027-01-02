import type { SortBin, SortedCard } from "../api/sorter";
import { formatMoney } from "./format";

export const emptyBin = (name = ""): SortBin => ({
  name, min_price: null, max_price: null, set_ids: [], kinds: [], types: [], not_owned: false,
});

/** What a bin takes, in words. */
export function describeBin(bin: SortBin): string {
  const { min_price: min, max_price: max } = bin;
  const parts: string[] = [];
  if (min !== null && max !== null) parts.push(`worth ${formatMoney(min)} up to ${formatMoney(max)}`);
  else if (min !== null) parts.push(`worth ${formatMoney(min)} or more`);
  else if (max !== null) parts.push(`worth less than ${formatMoney(max)}`);
  if (bin.types.length) parts.push(bin.types.join(", "));
  if (bin.kinds.length) parts.push(bin.kinds.join(", "));
  if (bin.set_ids.length) parts.push(bin.set_ids.length === 1 ? "one set" : `${bin.set_ids.length} sets`);
  if (bin.not_owned) parts.push("cards you don't have");
  const text = parts.join("; ") || "everything else";
  return text[0].toUpperCase() + text.slice(1);
}

const bin = (name: string, takes: Partial<SortBin> = {}): SortBin => ({ ...emptyBin(name), ...takes });

export const STARTERS: { name: string; desc: string; bins: SortBin[] }[] = [
  {
    name: "Keep or bulk",
    desc: "Cards worth $1 or more in one bin, the rest in another",
    bins: [bin("Keep", { min_price: 1 }), bin("Bulk")],
  },
  {
    name: "By value",
    desc: "Four price ranges",
    bins: [
      bin("$20 and up", { min_price: 20 }),
      bin("$5 to $20", { min_price: 5, max_price: 20 }),
      bin("$1 to $5", { min_price: 1, max_price: 5 }),
      bin("Under $1", { max_price: 1 }),
    ],
  },
  {
    name: "By type",
    desc: "Fire, Water and the rest, with trainers and energy last",
    bins: [
      ...["Grass", "Fire", "Water", "Lightning", "Psychic", "Fighting", "Darkness", "Metal"].map((t) =>
        bin(t, { types: [t] }),
      ),
      bin("Other Pokémon", { kinds: ["Pokémon"] }),
      bin("Trainers, energy", { kinds: ["Trainer", "Energy"] }),
    ],
  },
  {
    name: "Fill my collection",
    desc: "Cards you don't have yet, then doubles worth selling",
    bins: [bin("New to me", { not_owned: true }), bin("Doubles to sell", { min_price: 1 }), bin("Other doubles")],
  },
];

const REASONS: Record<string, string> = {
  no_card: "No card in the photo",
  lookalikes: "More than one card looks like this",
  blurry: "The photo is blurry",
  dark: "The photo is too dark",
  unread: "The name and number could not be read",
  no_price: "No price found, so it can't be sorted by value",
  printing: "Which printing is it? It changes the bin",
  no_type: "Its type is not known",
  no_bin: "None of your bins takes it",
  machine_late: "The answer came too late for the machine",
  machine_full: "Its bin was full",
  machine_stuck: "Its tray didn't let go in time",
  machine_stopped: "It was in a tray when the machine stopped",
};

export const reasonText = ({ reason, belongs_in }: Pick<SortedCard, "reason" | "belongs_in">): string => {
  const why = REASONS[reason ?? ""] ?? "Not sure which card this is";
  return belongs_in ? `${why}. It belongs in ${belongs_in}` : why;
};

/** Cards only the owner can place: which card is it, or which printing. */
export const needsYou = (row: SortedCard): boolean =>
  row.bin === 0 && row.reason !== "no_card" && (row.card === null || row.reason === "printing");
