const KEY = "card-place";
export const PLACE_MAX = 60;

/** "Red binder, page 4" becomes "Red binder, page 5"; a place without a number stays. */
export function nextPlace(place: string): string {
  return place.replace(/\d+(?=\D*$)/, (n) => String(Number(n) + 1)).slice(0, PLACE_MAX);
}

/** Same spelling as the server saves. */
export function cleanPlace(place: string): string {
  return place.trim().replace(/\s+/g, " ");
}

export function readPlace(): string {
  try {
    return localStorage.getItem(KEY) ?? "";
  } catch {
    return "";
  }
}

export function rememberPlace(place: string): void {
  try {
    localStorage.setItem(KEY, place);
  } catch {
    /* Only a convenience. */
  }
}
