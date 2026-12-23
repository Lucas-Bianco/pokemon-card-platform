import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";

import type { Price } from "../api/types";
import PriceSources, { farApart } from "../components/PriceSources";

const base = { low: null, mid: null, high: null };
const holo: Price = {
  ...base, source: "tcgplayer", variant: "holofoil", market: 954.65, source_updated_at: "2026/10/15", currency: "USD",
};
const euro: Price = {
  ...base, source: "cardmarket", variant: "aggregate", market: 1531, source_updated_at: "2026/07/01", currency: "EUR",
};

function stub(prices: Price[]) {
  const spy = vi.fn(async () => ({ ok: true, status: 200, json: async () => prices }));
  vi.stubGlobal("fetch", spy);
  return spy;
}
afterEach(() => vi.unstubAllGlobals());

describe("PriceSources", () => {
  it("shows each price in its own currency with its own date", async () => {
    stub([euro, holo]);
    const { container } = render(<PriceSources cardId="base1-4" used={holo} />);
    expect(await screen.findByText("€1,531.00")).toBeDefined();
    const rows = [...container.querySelectorAll("li")].map((li) => li.textContent);
    expect(rows[0]).toContain("TCGplayer, holo");
    expect(rows[0]).toContain("Oct 15, 2026, the price this app uses");
    expect(rows[0]).toContain("$954.65");
    expect(rows[1]).toContain("Jul 1, 2026");
    expect(screen.getByRole("note").textContent).toMatch(/far apart/);
  });

  it("stays out of the way when there is nothing to compare", async () => {
    const spy = stub([holo]);
    const { container } = render(<PriceSources cardId="base1-4" used={holo} />);
    await waitFor(() => expect(spy).toHaveBeenCalled());
    expect(container.textContent).toBe("");
  });

  it("shows a euro price even when there is no dollar price, without a warning", async () => {
    stub([euro]);
    render(<PriceSources cardId="base1-4" used={null} />);
    expect(await screen.findByText("€1,531.00")).toBeDefined();
    expect(screen.queryByRole("note")).toBeNull();
  });

  it("only calls a gap far apart when no exchange rate could explain it", () => {
    const at = (market: number) => ({ ...euro, market });
    expect(farApart(holo, at(850))).toBe(false);
    expect(farApart(holo, at(1531))).toBe(true);
    expect(farApart(holo, at(300))).toBe(true);
    expect(farApart({ ...holo, market: 0.14 }, at(0.04))).toBe(false); // cents
  });
});
