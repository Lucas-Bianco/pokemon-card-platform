import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import Backups from "../components/Backups";
import PortfolioView from "../components/PortfolioView";
import { ToastProvider } from "../components/Toast";

const item = (id: number, over: object = {}) => ({
  id, card_id: `sv9-${id}`, card_name: `Card ${id}`, set_id: "sv9", set_name: "Journey Together",
  variant: "normal", quantity: 1, acquired_price: null, acquired_at: "2026-08-01T00:00:00Z", condition: null,
  notes: null, market_price: 1, market_source: "tcgplayer", market_source_updated_at: "2026/10/15",
  unrealized: null, priced: true, image_small: null, printing: "normal", own_value: null, ...over,
});
const ITEMS = [
  item(1, { card_name: "Flabébé", market_price: 2, quantity: 2, notes: "gift", acquired_price: 1, location: "Red binder, page 4" }),
  item(2, { card_name: "Charizard", set_name: "Base", condition: "PSA 9", market_price: 950 }),
  item(3, { card_name: "Nymble", market_price: null, market_source: null, priced: false }),
];
let calls: { method: string; url: string; body: Record<string, unknown> | null }[] = [];
let failBackup = false;

beforeEach(() => {
  sessionStorage.clear();
  calls = [];
  failBackup = false;
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    calls.push({ method, url, body: typeof init?.body === "string" ? JSON.parse(init.body) : null });
    const ok = (body: unknown, status = 200) => ({ ok: status < 400, status, json: async () => body });
    if (url.endsWith("/backups")) {
      if (method === "GET") return ok([]);
      return failBackup ? ok({ detail: "There is not enough free space for a backup." }, 507)
        : ok({ name: "cards-20261222-220000.zip", created_at: "2026-12-22T22:00:00-05:00", size: 58_400_000 }, 201);
    }
    if (url.endsWith("/collection/portfolio")) {
      return ok({ items: ITEMS, summary: { market_value: 954, cost_basis: 2, unrealized: 2, unpriced_items: 1, priced_items: 2, allocation: [], top_gainers: [], top_losers: [] } });
    }
    if (method !== "GET") return ok({ id: 1 });
    return ok({}, 404);
  }));
});
afterEach(() => vi.unstubAllGlobals());

const pockets = () => [...document.querySelectorAll("button.pocket")].map((p) => p.getAttribute("aria-label")!.split(",")[0]);
const writes = () => calls.filter((c) => c.method !== "GET");
async function open(name?: string) {
  const view = render(<ToastProvider><PortfolioView /></ToastProvider>);
  await screen.findByLabelText("Search your cards");
  if (name) fireEvent.click(document.querySelector(`button.pocket[aria-label^="${name}"]`)!);
  return view;
}
const search = (value: string) => fireEvent.change(screen.getByLabelText("Search your cards"), { target: { value } });

describe("finding a card you own", () => {
  it("matches name without accents, set, number, grade and notes", async () => {
    await open();
    for (const [query, want] of [
      ["flabebe", ["Flabébé"]], ["base chari", ["Charizard"]], ["psa 9", ["Charizard"]],
      ["GIFT", ["Flabébé"]], ["journey 3", ["Nymble"]], ["red page 4", ["Flabébé"]], ["zzz", []],
    ] as [string, string[]][]) {
      search(query);
      expect(pockets(), query).toEqual(want);
    }
    expect(screen.getByText(/None of your cards match/)).toBeDefined();
    fireEvent.click(screen.getByText("Show all"));
    expect(pockets()).toHaveLength(3);
  });

  it("shows and changes where a card is kept", async () => {
    await open("Flabébé");
    screen.getByText("Kept in: Red binder, page 4");
    fireEvent.click(screen.getByText("Condition, value and place"));
    fireEvent.change(screen.getByLabelText("Where it is"), { target: { value: "" } });
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(writes()).toHaveLength(1));
    expect(writes()[0].body).toMatchObject({ location: null });
  });

  it("filters, says what the shown cards are worth, and never prices an unpriced one", async () => {
    await open();
    const show = (v: string) => fireEvent.change(screen.getByLabelText("Show"), { target: { value: v } });
    show("doubles");
    expect(document.querySelector(".shown-count")!.textContent).toContain("2 cards, worth $4.00.");
    show("unpriced");
    expect(pockets()).toEqual(["Nymble"]);
    expect(document.querySelector(".shown-count")!.textContent).toMatch(/^1 card\. /);
  });

  it("keeps the search when you come back from a card", async () => {
    const first = await open();
    search("nymble");
    first.unmount();
    await open();
    expect(pockets()).toEqual(["Nymble"]);
  });
});

describe("condition and value", () => {
  it("warns that a graded card has an ungraded price, and saves your value", async () => {
    await open("Charizard");
    expect(screen.getByText(/This is an ungraded price/)).toBeDefined();
    fireEvent.click(screen.getByText("Condition, value and place"));
    expect((screen.getByLabelText("Condition") as HTMLSelectElement).value).toBe("PSA");
    const link = screen.getByText(/sold for on eBay/) as HTMLAnchorElement;
    expect(new URL(link.href).searchParams.get("_nkw")).toBe("Charizard 2 Base PSA 9");
    fireEvent.change(screen.getByLabelText("Grade"), { target: { value: "11" } });
    fireEvent.click(screen.getByText("Save"));
    expect(screen.getByRole("alert").textContent).toMatch(/from 1 to 10/);
    fireEvent.change(screen.getByLabelText("Grade"), { target: { value: "9.5" } });
    fireEvent.change(screen.getByLabelText(/Your own value/), { target: { value: "3000" } });
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(writes()).toHaveLength(1));
    expect(writes()[0]).toEqual({
      method: "PATCH", url: "/api/collection/2", body: { condition: "PSA 9.5", notes: null, own_value: 3000 },
    });
  });

  it("can describe just one of several copies, and leaves an unset value alone", async () => {
    await open("Flabébé");
    fireEvent.click(screen.getByText("Condition, value and place"));
    fireEvent.change(screen.getByLabelText("Condition"), { target: { value: "LP" } });
    fireEvent.change(screen.getByLabelText("How many"), { target: { value: "1" } });
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(writes()).toHaveLength(1));
    expect(writes()[0].body).toEqual({ condition: "LP", notes: "gift", copies: 1 });
  });
});

it("undo puts a removed card back with its price and notes", async () => {
  await open("Flabébé");
  fireEvent.click(screen.getByText("Remove"));
  fireEvent.click(screen.getByText("Just one"));
  fireEvent.click(await screen.findByText("Undo"));
  await waitFor(() => expect(writes()).toHaveLength(2));
  expect(writes()[0].url).toBe("/api/collection/1?quantity=1");
  expect(writes()[1].body).toMatchObject({
    card_id: "sv9-1", quantity: 1, acquired_price: 1, notes: "gift", acquired_at: "2026-08-01T00:00:00Z",
  });
});

describe("Backups", () => {
  it("offers a copy to save once one is made", async () => {
    render(<Backups />);
    await screen.findByText("None yet");
    fireEvent.click(screen.getByText("Back up now"));
    const link = (await screen.findByText("Save a copy (58 MB)")) as HTMLAnchorElement;
    expect(link.getAttribute("href")).toBe("/api/backups/cards-20261222-220000.zip");
  });

  it("says why when it could not", async () => {
    failBackup = true;
    render(<Backups />);
    fireEvent.click(await screen.findByText("Back up now"));
    expect(await screen.findByText(/not enough free space/)).toBeDefined();
  });

  it("compares a backup with now before going back, and says how to undo it", async () => {
    const at = (name: string, day: number) => ({ name, created_at: `2026-12-${day}T22:00:00-05:00`, size: 5e7 });
    const size = (cards: number) => ({ entries: cards, cards, photos: 3 });
    const posts: string[] = [];
    let broken = true;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      const ok = (body: unknown, status = 200) => ({ ok: status < 400, status, json: async () => body });
      if (init?.method === "POST") {
        posts.push(url);
        return ok({ now: size(55), before: at("cards-b.zip", 23), photos_added: 0 });
      }
      if (url.endsWith("/contents")) {
        return broken ? ok({ detail: "This backup is damaged." }, 422) : ok({ backup: size(55), now: size(1) });
      }
      return ok([at("cards-a.zip", 22)]);
    }));
    render(<Backups />);
    fireEvent.click(await screen.findByText("Go back to a backup"));
    fireEvent.click(screen.getByText(/Dec 22, 2026/));
    await screen.findByText("This backup is damaged.");
    broken = false;
    fireEvent.click(screen.getByText(/Dec 22, 2026/));
    await screen.findByText(/has 55 cards\. You have 1 card now\./);
    expect(posts).toEqual([]);
    fireEvent.click(screen.getByText("Go back to this"));
    await screen.findByText(/Done\. You have 55 cards\. To undo this, go back to the one from Dec 23/);
    expect(posts).toEqual(["/api/backups/cards-a.zip/restore"]);
    expect(document.querySelectorAll(".backup-list li")).toHaveLength(2);
  });
});
