// The app's map: four places, each holding the screens that belong to it. The
// phone shows the four as a bottom bar with the screens as a row under the title;
// the desktop sidebar lists everything at once. Alerts is the bell in the header.
//
// Exactly one control may be named "Scan" (tests and shortcuts rely on it), so no
// screen label may repeat it.
import { features } from "./features";
import type { TabView } from "./route";

export interface NavView {
  view: TabView;
  label: string;
  /** Plain-language purpose: the tooltip, and the hint in search. */
  desc: string;
}

export interface NavGroup {
  id: "scan" | "cards" | "money" | "more";
  label: string;
  views: NavView[];
}

const EBAY_VIEWS: NavView[] = [
  { view: "deals", label: "Card deals", desc: "eBay listings priced below what the card is worth" },
  { view: "sealed", label: "Sealed deals", desc: "Boxes and packs priced below resale" },
  { view: "shop", label: "Check a listing", desc: "Paste an eBay link to see if it is a good price" },
];

export const NAV_GROUPS: readonly NavGroup[] = [
  {
    id: "scan",
    label: "Scan",
    views: [{ view: "scan", label: "Scan", desc: "Identify and price a card with your camera" }],
  },
  {
    id: "cards",
    label: "My cards",
    views: [
      { view: "vault", label: "Collection", desc: "Every card you own, and what it is worth" },
      { view: "sets", label: "Sets", desc: "How much of each set you have" },
      { view: "binder", label: "Showcase", desc: "Your best cards, ready to share" },
      { view: "wants", label: "Wish list", desc: "Cards you are looking for" },
      { view: "browse", label: "Find a card", desc: "Search every card in the catalog" },
    ],
  },
  {
    id: "money",
    label: "Money",
    views: [
      { view: "home", label: "Overview", desc: "What your collection is worth, by set" },
      { view: "prices", label: "Price check", desc: "Look up what any card sells for" },
      { view: "trade", label: "Trade check", desc: "Compare both sides of a trade" },
      ...(features.ebay ? EBAY_VIEWS : []),
      { view: "ledger", label: "Sealed I bought", desc: "What you paid for boxes and packs" },
      { view: "catalog", label: "Sealed products", desc: "Every box, pack and tin, with its price" },
    ],
  },
  {
    id: "more",
    label: "More",
    views: [
      { view: "more", label: "Settings", desc: "Appearance, notifications and watched cards" },
      { view: "sorter", label: "Sort cards", desc: "Sort a stack into bins by value, set or type" },
      { view: "printings", label: "Check printings", desc: "Say which of your cards are reverse holos" },
      { view: "review", label: "Check old scans", desc: "Tell the app which card was in each old photo" },
    ],
  },
];

export const ALERTS: NavView = {
  view: "alerts",
  label: "Alerts",
  desc: "Price and restock alerts for cards you watch",
};

export const ALL_VIEWS: readonly NavView[] = [...NAV_GROUPS.flatMap((g) => g.views), ALERTS];

/** Null for Alerts, which lives in the header rather than in a group. */
export function groupOf(view: TabView): NavGroup | null {
  return NAV_GROUPS.find((g) => g.views.some((v) => v.view === view)) ?? null;
}

export function viewLabel(view: TabView): string {
  return ALL_VIEWS.find((v) => v.view === view)?.label ?? "";
}
