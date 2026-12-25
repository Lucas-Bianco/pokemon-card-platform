import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import TradeCheck from "../components/TradeCheck";

const price = (variant: string, market: number | null, date = "2026/12/24", source = "tcgplayer") => ({
  source, variant, market, low: null, mid: null, high: null, source_updated_at: date,
});
const CARDS: Record<string, { name: string; prices: object[] }> = {
  a: { name: "Abra", prices: [price("reverseHolofoil", 5.1), price("normal", 0.1), price("normal", 99, "2026/12/24", "cardmarket")] },
  b: { name: "Bulbasaur", prices: [price("holofoil", 0.3, "2026/12/20")] },
  c: { name: "Celebi", prices: [] },
};
let down = false;
let writes: string[] = [];
const reply = (body: unknown, status = 200) => ({ ok: status < 400, status, json: async () => body });

beforeEach(() => {
  localStorage.clear();
  down = false;
  writes = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const u = String(url);
    if (init?.method && !u.includes("/prices/refresh")) writes.push(u);
    const q = u.match(/\/cards\?.*name=(\w+)/)?.[1];
    if (q) {
      return reply(Object.entries(CARDS).filter(([, c]) => c.name.toLowerCase().startsWith(q))
        .map(([id, c]) => ({ id, name: c.name, number: "7", set_id: "s", set_name: "Set", image_small: null, image_large: null })));
    }
    if (u.includes("/prices/refresh")) return reply(null, 204);
    if (down) return reply({}, 500);
    return reply(CARDS[u.match(/\/cards\/(\w+)\/prices/)![1]].prices);
  }));
});
afterEach(() => vi.unstubAllGlobals());

async function add(side: "give" | "get", name: string) {
  fireEvent.click(screen.getByRole("button", { name: `Add a card you ${side}` }));
  fireEvent.change(screen.getByLabelText("Search for the card"), { target: { value: name.slice(0, 4).toLowerCase() } });
  fireEvent.click(await screen.findByRole("button", { name: new RegExp(name) }));
}

it("compares both sides by printing and copies, in whole cents", async () => {
  render(<TradeCheck />);
  await add("give", "Abra");
  await add("get", "Bulbasaur");
  await screen.findByText("You get $0.20 more");
  fireEvent.change(screen.getByLabelText("Copies of Abra"), { target: { value: "3" } });
  await screen.findByText("Both sides are worth the same");
  fireEvent.change(screen.getByLabelText("Printing of Abra"), { target: { value: "reverseHolofoil" } });
  await screen.findByText("You give $15.00 more");
  screen.getByText(/oldest from 2026\/12\/20/);
  expect(writes).toEqual([]);
});

it("names a card without a price instead of counting it as nothing", async () => {
  render(<TradeCheck />);
  await add("give", "Celebi");
  await add("get", "Bulbasaur");
  await screen.findByText("Not counted, because there is no price: Celebi.");
  screen.getByText("No price");
  expect(document.body.textContent).not.toContain("$0.00");
});

it("says a price did not load, and tries again", async () => {
  down = true;
  render(<TradeCheck />);
  await add("give", "Abra");
  await screen.findByText("Not loaded");
  down = false;
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  await waitFor(() => expect(screen.getAllByText("$0.10")).toHaveLength(2));
});

it("keeps the trade when you come back, until you start over", async () => {
  render(<TradeCheck />);
  await add("give", "Abra");
  cleanup();
  render(<TradeCheck />);
  screen.getByText("Abra");
  fireEvent.click(screen.getByRole("button", { name: "Start over" }));
  expect(screen.queryByText("Abra")).toBeNull();
});
