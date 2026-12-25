import type { CollectionItem } from "../api/types";
import type { AddedCard } from "../components/ScanResult";

/** What a scan screen remembers about a card it just saved, so it can be undone. */
export function asAdded(item: CollectionItem, quantity: number): AddedCard {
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
