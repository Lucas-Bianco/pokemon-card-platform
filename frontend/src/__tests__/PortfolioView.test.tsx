import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, waitFor } from "@testing-library/react";

import type { Portfolio, PortfolioItem, PriceHistory } from "../api/types";
import PortfolioView from "../components/PortfolioView";

function pricedItem(overrides: Partial<PortfolioItem> = {}): PortfolioItem {
  return {
    id: 1,
    card_id: "base1-4",
    card_name: "Charizard",
    set_id: "base1",
    set_name: "Base",
    variant: "holofoil",
    quantity: 1,
    acquired_price: 200.0,
    acquired_at: "2026-07-01T00:00:00Z",
    condition: null,
    notes: null,
    market_price: 250.0,
    market_source: "tcgplayer",
    market_source_updated_at: "2026/07/29",
    unrealized: 50.0,
    priced: true,
    ...overrides,
  };
}

function unpricedItem(overrides: Partial<PortfolioItem> = {}): PortfolioItem {
  return {
    ...pricedItem({
      id: 2,
      card_id: "base1-58",
      card_name: "Gyarados",
      acquired_price: null,
      acquired_at: null,
      market_price: null,
      market_source: null,
      market_source_updated_at: null,
      unrealized: null,
      priced: false,
    }),
    ...overrides,
  };
}

function portfolio(over: Partial<Portfolio> = {}): Portfolio {
  return {
    summary: {
      market_value: 250.0,
      cost_basis: 200.0,
      unrealized: 50.0,
      unpriced_items: 1,
      priced_items: 1,
      allocation: [
        { set_id: "base1", set_name: "Base", market_value: 250.0, cost_basis: 200.0, item_count: 2 },
      ],
      top_gainers: [pricedItem()],
      top_losers: [],
    },
    items: [pricedItem(), unpricedItem()],
    ...over,
  };
}

function stubFetch(body: Portfolio, history?: PriceHistory) {
  const insurance = {
    conservative: 90.0,
    median: 100.0,
    aggressive: 120.0,
    priced_items: 1,
    unpriced_items: 1,
    schedule: [
      {
        card_id: "base1-4",
        card_name: "Charizard",
        set_name: "Base",
        variant: "holofoil",
        quantity: 1,
        low: 90.0,
        market: 100.0,
        high: 120.0,
        source: "tcgplayer",
        source_updated_at: "2026/07/29",
        priced: true,
      },
    ],
    caveat: "An indicative estimate, not a binding appraisal.",
  };
  const spy = vi.fn().mockImplementation(async (url: string) => {
    // The portfolio-history endpoint must be matched BEFORE the bare /collection/portfolio
    // branch, because "/collection/portfolio/history" contains "/collection/portfolio".
    if (String(url).includes("/collection/portfolio/history")) {
      return {
        ok: true,
        status: 200,
        json: async () => ({ points: [], priced_items: 0, unpriced_items: 0, total_items: 0, caveat: "" }),
      };
    }
    if (String(url).includes("/collection/portfolio")) {
      return { ok: true, status: 200, json: async () => body };
    }
    if (String(url).includes("/collection/insurance")) {
      return { ok: true, status: 200, json: async () => insurance };
    }
    if (String(url).includes("/collection/diversification")) {
      // Honest empty diversification — no priced value to concentrate.
      return {
        ok: true,
        status: 200,
        json: async () => ({
          concentration: { top_share: null, cards_for_50: null, cards_for_80: null, cards_for_90: null },
          top_holdings: [],
          by_rarity: [],
          by_supertype: [],
          by_set: [],
          priced_total: 0,
          priced_items: 0,
          unpriced_items: 0,
          total_items: 0,
          caveat: "",
        }),
      };
    }
    if (String(url).includes("/collection/price-freshness")) {
      // Honest empty freshness — nothing priced to band.
      return {
        ok: true,
        status: 200,
        json: async () => ({
          bands: [
            { label: "fresh", max_age_days: 7, holdings: 0, quantity: 0, market_value: 0, share: 0 },
            { label: "aging", max_age_days: 30, holdings: 0, quantity: 0, market_value: 0, share: 0 },
            { label: "stale", max_age_days: 90, holdings: 0, quantity: 0, market_value: 0, share: 0 },
            { label: "outdated", max_age_days: null, holdings: 0, quantity: 0, market_value: 0, share: 0 },
          ],
          priced_holdings: 0,
          unpriced_holdings: 0,
          total_holdings: 0,
          priced_value_total: 0,
          oldest_fetched_at: null,
          newest_fetched_at: null,
          caveat: "",
        }),
      };
    }
    if (String(url).includes("/collection/acquisition-timeline")) {
      // Honest empty acquisition timeline — no holdings to grow.
      return {
        ok: true,
        status: 200,
        json: async () => ({
          points: [],
          total_holdings: 0,
          holdings_with_cost: 0,
          holdings_without_cost: 0,
          undated_holdings: 0,
          total_cards: 0,
          total_cost_basis: 0,
          caveat: "",
        }),
      };
    }
    if (String(url).includes("/prices/history")) {
      return {
        ok: true,
        status: 200,
        json: async () => history ?? { card_id: "base1-4", variant: "holofoil", points: [] },
      };
    }
    if (String(url).includes("/sold-lots/summary")) {
      // Honest empty sold-ledger summary — no sales recorded.
      return {
        ok: true,
        status: 200,
        json: async () => ({
          lot_count: 0,
          lots_with_cost: 0,
          lots_without_cost: 0,
          total_proceeds: 0,
          total_cost_basis: 0,
          total_realized: 0,
          winners: 0,
          losers: 0,
          caveat: "",
        }),
      };
    }
    if (String(url).endsWith("/sold-lots")) {
      return { ok: true, status: 200, json: async () => ({ items: [] }) };
    }
    return { ok: false, status: 404, json: async () => ({}) };
  });
  vi.stubGlobal("fetch", spy);
  return spy;
}

/** The table is the List layout; the binder pages are the default. */
async function showList(container: HTMLElement) {
  await waitFor(() => expect(container.querySelector(".binder-sheet .pocket")).not.toBeNull());
  const list = [...container.querySelectorAll("button")].find((b) => b.textContent === "List");
  fireEvent.click(list as HTMLButtonElement);
}

beforeEach(() => localStorage.clear());
afterEach(() => vi.unstubAllGlobals());

describe("PortfolioView", () => {
  it("renders the summary grid with market value, cost basis, and unrealised P/L", async () => {
    stubFetch(portfolio());

    const { container } = render(<PortfolioView />);

    await waitFor(() => {
      expect(container.textContent ?? "").toContain("$250.00");
    });
    const text = container.textContent ?? "";
    expect(text).toContain("$200.00");
    // Unrealised is +$50.00 with the up colouring — a gain, never missing data here.
    expect(text).toContain("+");
    expect(text).toContain("$50.00");
    expect(container.querySelector(".valuation .up")).not.toBeNull();
  });

  it("renders an em dash and the 'no purchase prices' note when cost basis is zero", async () => {
    stubFetch(
      portfolio({
        summary: {
          market_value: 250.0,
          cost_basis: 0,
          unrealized: 50.0,
          unpriced_items: 1,
          priced_items: 1,
          allocation: [],
          top_gainers: [],
          top_losers: [],
        },
        items: [unpricedItem()],
      }),
    );

    const { container } = render(<PortfolioView />);

    await waitFor(() => {
      expect(container.textContent ?? "").toMatch(/add what you paid/i);
    });
    expect(container.querySelector(".valuation .unknown")).not.toBeNull();
  });

  it("shows per-item market price and unrealised P/L in the holdings table", async () => {
    stubFetch(portfolio());

    const { container } = render(<PortfolioView />);
    await showList(container);

    await waitFor(() => {
      expect(container.querySelector(".portfolio-table")).not.toBeNull();
    });
    const text = container.textContent ?? "";
    expect(text).toContain("Charizard");
    expect(text).toContain("$250.00"); // market price for the priced item
  });

  it("renders an 'No price yet' for an unpriced item, not $0.00", async () => {
    stubFetch(portfolio());

    const { container } = render(<PortfolioView />);
    await showList(container);

    await waitFor(() => {
      expect(container.textContent ?? "").toContain("Gyarados");
    });
    const text = container.textContent ?? "";
    expect(text).toMatch(/no price yet/i);
    // The unpriced row's market cell is an em dash, not a dressed-up zero.
    expect(container.querySelectorAll(".portfolio-table .unpriced").length).toBeGreaterThan(0);
  });

  it("renders a History button per holding row", async () => {
    stubFetch(portfolio());

    const { container } = render(<PortfolioView />);
    await showList(container);

    await waitFor(() => {
      expect(container.querySelector(".portfolio-table")).not.toBeNull();
    });
    const historyButtons = [...container.querySelectorAll("button")].filter((b) =>
      /history/i.test(b.textContent ?? ""),
    );
    expect(historyButtons.length).toBeGreaterThan(0);
  });

  it("renders the chart after clicking History and fetching price history", async () => {
    const history: PriceHistory = {
      card_id: "base1-4",
      variant: "holofoil",
      points: [
        {
          fetched_at: "2026-07-01T12:00:00Z",
          source: "tcgplayer",
          variant: "holofoil",
          market: 80.0,
          source_updated_at: "2026/07/01",
        },
        {
          fetched_at: "2026-07-29T12:00:00Z",
          source: "tcgplayer",
          variant: "holofoil",
          market: 100.0,
          source_updated_at: "2026/07/29",
        },
      ],
    };
    stubFetch(portfolio(), history);

    const { container } = render(<PortfolioView />);
    await showList(container);

    await waitFor(() => {
      expect(container.querySelector(".portfolio-table")).not.toBeNull();
    });
    const historyButton = [...container.querySelectorAll("button")].find((b) =>
      /history/i.test(b.textContent ?? ""),
    );
    expect(historyButton).toBeDefined();

    fireEvent.click(historyButton as HTMLButtonElement);

    await waitFor(() => {
      expect(container.querySelector(".price-chart")).not.toBeNull();
    });
    expect(container.querySelector("polyline")).not.toBeNull();
  });

  it("renders the responsive table with data-labels on every holding cell", async () => {
    // The responsive layout switches presentation via CSS media queries on ONE
    // DOM; jsdom has no layout engine, so we assert the enabling structure —
    // each holding cell carries a data-label that the stacked-card CSS turns
    // into its key. This is what makes the mobile layout work without a second
    // DOM tree.
    stubFetch(portfolio());

    const { container } = render(<PortfolioView />);
    await showList(container);

    await waitFor(() => {
      expect(container.querySelector(".portfolio-table")).not.toBeNull();
    });

    const rows = container.querySelectorAll(".portfolio-table .holding-row");
    expect(rows.length).toBe(2);

    const firstRow = rows[0];
    const labelled = firstRow.querySelectorAll("td[data-label]");
    // Eight columns: Qty, Card, Variant, Set, Paid, Market, Unrealised, Actions.
    expect(labelled.length).toBe(8);
    const labels = [...labelled].map((cell) => cell.getAttribute("data-label"));
    expect(labels).toEqual(
      expect.arrayContaining(["Copies", "Card", "Finish", "Set", "Paid", "Worth", "Gain", "Actions"]),
    );

    // The wrapper provides the overflow-x fallback guard.
    expect(container.querySelector(".portfolio-table-wrap")).not.toBeNull();
  });
  // A brand-new user's portfolio comes back with a real summary whose every
  // figure is zero. Rendering the valuation block off that asserts a $0.00
  // market value and cost basis for a collection that does not exist — a
  // fabricated valuation. Nothing to value → no valuation block, just the
  // honest empty state (the same trade Dashboard.tsx makes).
  it("shows no valuation block for an empty collection — never a fabricated $0.00", async () => {
    stubFetch(
      portfolio({
        summary: {
          market_value: 0,
          cost_basis: 0,
          unrealized: 0,
          unpriced_items: 0,
          priced_items: 0,
          allocation: [],
          top_gainers: [],
          top_losers: [],
        },
        items: [],
      }),
    );

    const { container } = render(<PortfolioView />);

    await waitFor(() => {
      expect(container.textContent ?? "").toMatch(/nothing here yet/i);
    });
    expect(container.querySelector(".valuation")).toBeNull();
    const text = container.textContent ?? "";
    expect(text).not.toContain("$0.00");
    expect(text).not.toMatch(/worth now/i);
    expect(container.querySelector(".valuation-note")).toBeNull();
  });

  // The shell header already reads "Vault", so the surface orients with a
  // one-line intro instead of a redundant heading — naming value/holdings/
  // analytics and the tools loop so the dense layout is scannable. Shown only
  // when there are holdings; the empty state above already orients.
  // The flip side: a GENUINE zero must still be reported. Holdings that are
  // all unpriced really are worth $0.00 so far, and the caveat says why.
  // Suppressing that would be its own dishonesty.

  const unpricedOnly = () =>
    portfolio({
      summary: {
        market_value: 0,
        cost_basis: 200.0,
        unrealized: 0,
        unpriced_items: 1,
        priced_items: 0,
        allocation: [],
        top_gainers: [],
        top_losers: [],
      },
      items: [unpricedItem({ acquired_price: 200 })],
    });

  it("says there are no prices yet when every card is unpriced, never $0.00", async () => {
    stubFetch(unpricedOnly());
    const { container } = render(<PortfolioView />);
    await waitFor(() => expect(container.querySelector(".valuation")).not.toBeNull());
    const text = container.querySelector(".valuation")?.textContent ?? "";
    expect(text).toContain("No prices yet");
    expect(text).not.toContain("$0.00");
    expect(container.querySelector(".valuation-note")?.textContent).toMatch(/left out of the total/i);
  });

  it("says how many cards the gain covers when some have no price paid", async () => {
    stubFetch(portfolio());
    const { container } = render(<PortfolioView />);
    await waitFor(() => expect(container.querySelector(".valuation")).not.toBeNull());
    expect(container.querySelector(".valuation-note")?.textContent).toMatch(/covers the one card/i);
  });

  it("fills a sheet to nine pockets and starts a new sheet for the tenth card", async () => {
    const items = Array.from({ length: 10 }, (_, i) => pricedItem({ id: i + 1, card_id: `base1-${i}` }));
    stubFetch(portfolio({ items }));
    const { container } = render(<PortfolioView />);
    await waitFor(() => expect(container.querySelectorAll(".binder-sheet").length).toBe(2));
    const [first, second] = container.querySelectorAll(".binder-sheet");
    expect(first.querySelectorAll("button.pocket").length).toBe(9);
    expect(second.querySelectorAll("button.pocket").length).toBe(1);
    expect(second.querySelectorAll(".pocket-empty").length).toBe(8);
  });

  it("sorts by price with unpriced cards last", async () => {
    stubFetch(
      portfolio({
        items: [
          unpricedItem({ id: 1, card_name: "Unknown" }),
          pricedItem({ id: 2, card_name: "Cheap", market_price: 1 }),
          pricedItem({ id: 3, card_name: "Dear", market_price: 90 }),
        ],
      }),
    );
    const { container } = render(<PortfolioView />);
    await waitFor(() => expect(container.querySelector(".sort select")).not.toBeNull());
    fireEvent.change(container.querySelector(".sort select") as HTMLSelectElement, { target: { value: "value" } });
    const names = [...container.querySelectorAll("button.pocket")].map((b) => b.getAttribute("aria-label")?.split(",")[0]);
    expect(names).toEqual(["Dear", "Cheap", "Unknown"]);
  });

  it("opens a card from its pocket with its price source and date, and Escape puts it back", async () => {
    stubFetch(portfolio());
    const onOpenCard = vi.fn();
    const { container } = render(<PortfolioView onOpenCard={onOpenCard} />);
    await waitFor(() => expect(container.querySelector("button.pocket")).not.toBeNull());
    fireEvent.click(container.querySelector('button.pocket[aria-label^="Charizard"]') as HTMLElement);
    const tray = container.querySelector(".tray") as HTMLElement;
    expect(tray.textContent).toContain("$250.00");
    expect(tray.textContent).toContain("TCGplayer market reference, as of 2026/07/29");
    fireEvent.click([...tray.querySelectorAll("button")].find((b) => b.textContent === "Open card page") as HTMLElement);
    expect(onOpenCard).toHaveBeenCalledWith({ cardId: "base1-4", variant: "holofoil" });
    fireEvent.keyDown(window, { key: "Escape" });
    expect(container.querySelector(".tray")).toBeNull();
  });

  it("asks before removing a card", async () => {
    const spy = stubFetch(portfolio());
    const { container } = render(<PortfolioView />);
    await waitFor(() => expect(container.querySelector("button.pocket")).not.toBeNull());
    fireEvent.click(container.querySelector("button.pocket") as HTMLElement);
    const button = (t: string) =>
      [...container.querySelectorAll(".tray button")].find((b) => b.textContent === t) as HTMLElement;
    const deletes = () => spy.mock.calls.filter((c) => (c[1] as RequestInit | undefined)?.method === "DELETE").length;
    fireEvent.click(button("Remove"));
    expect(deletes()).toBe(0);
    fireEvent.click(button("Yes, remove it"));
    await waitFor(() => expect(deletes()).toBe(1));
  });
});
