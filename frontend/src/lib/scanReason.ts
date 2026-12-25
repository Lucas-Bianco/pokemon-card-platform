import type { RecognizeResponse } from "../api/types";

/** What to do about a scan the app could not settle, or null when nothing measured
 *  explains it. It says only what was measured, so there is no advice about glare. */
export function scanReason(result: RecognizeResponse): string | null {
  switch (result.reason) {
    case "lookalikes": {
      const name = result.candidates[0]?.name;
      const alike = result.candidates.filter((c) => c.name === name);
      const numbers = [...new Set(alike.map((c) => c.number))];
      const list = numbers.length > 1 ? `${numbers.slice(0, -1).join(", ")} or ${numbers.at(-1)}` : numbers[0];
      return numbers.length === alike.length
        ? `There is more than one ${name} card that looks like this. Check the number printed at the bottom of yours: ${list}.`
        : `There is more than one ${name} card that looks like this. Check the number and the set symbol on yours.`;
    }
    case "blurry":
      return "The photo is blurry. Hold still for a moment before you take it, and wipe the lens if it keeps happening.";
    case "dark":
      return "The photo is too dark. Scan it again with more light.";
    case "unread": {
      const name = result.candidates[0]?.name;
      return name
        ? `The picture matches ${name}, but the app could not read the name or number. If yours is the English card, pick it below. A card in another language has a different price.`
        : null;
    }
    default:
      return null;
  }
}
