// Light, dark, or whatever the phone is set to. Colours are CSS light-dark()
// tokens keyed on color-scheme, so choosing a theme only sets one attribute.
export type Theme = "auto" | "light" | "dark";

export const THEME_STORAGE_KEY = "cardplatform_theme";

export function readTheme(): Theme {
  try {
    const t = localStorage.getItem(THEME_STORAGE_KEY);
    return t === "light" || t === "dark" ? t : "auto";
  } catch {
    return "auto";
  }
}

export function applyTheme(theme: Theme): void {
  const root = document.documentElement;
  if (theme === "auto") root.removeAttribute("data-theme");
  else root.setAttribute("data-theme", theme);
}

export function saveTheme(theme: Theme): void {
  try {
    localStorage.setItem(THEME_STORAGE_KEY, theme);
  } catch {
    /* Storage unavailable: the choice still applies until the app closes. */
  }
  applyTheme(theme);
}
