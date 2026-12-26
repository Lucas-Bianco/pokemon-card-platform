import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, waitFor } from "@testing-library/react";

import Deals from "../components/Deals";
import type { CardSearchResult, DealAssessment, DealsResponse } from "../api/types";

// A complete DealAssessment with sensible defaults; tests override the fields
// that exercise each honest-empty branch. Every nullable column has a real
// value here so the "ranked deal" test asserts the full chip set, and each
// empty-state test only flips the relevant fields to null.
function baseDeal(over: Partial<DealAssessment> = {}): DealAssessment {
  return {
    listing_id: "L1",
    title: "Charizard ex 215",
    listing_price: 80.0,
    currency: "USD",
    url: "https://ebay.com/1",
    condition: "Raw",
    listing_type: "fixed_price",
    auction_end_at: null,
    fetched_at: "2026-08-02T00:00:00Z",
    raw_market: { price: 120.0, source: "tcgplayer", source_updated_at: "2026-08-01" },
    rip_edge: 40.0,
    psa9_comp: { price: 150.0, source: "pkmnprices", source_updated_at: "2026-08-01" },
    psa10_comp: { price: 200.0, source: "pkmnprices", source_updated_at: "2026-08-01" },
    flip_edge_to_9: 25.0,
    flip_edge_to_10: 95.0,
    grading_fee: 25.0,
    deal_score: 95.0,
    is_rip: true,
    is_flip: true,
    ...over,
  };
}

function baseResponse(over: Partial<DealsResponse> = {}): DealsResponse {
  return {
    card_id: null,
    variant: null,
    listings_unavailable: false,
    listings_empty: false,
    deals: [],
    thresholds: { deal_rip_min_abs: 2.0, deal_rip_min_pct: 0.1, deal_flip_min_abs: 20.0 },
    ...over,
  };
}

// Routed fetch stub. The Deals screen mounts and, with the watched toggle ON
// and no card picked, calls getDealsFeed() → GET /deals. Card search
// (GET /cards?name=) returns [] so the search box never interferes. Per-card
// deals (GET /cards/{id}/deals) return the per-card body when a test selects
// one. Mirrors the AlertsFeed/CardDetail stub idiom.
function stubFetch(opts: {
  feed?: DealsResponse;
  card?: DealsResponse | null;
  search?: CardSearchResult[];
}) {
  const feed = opts.feed ?? baseResponse();
  const spy = vi.fn().mockImplementation(async (url: string) => {
    const u = String(url);
    // Catalog search — empty by default, so the search box stays out of the
    // way; `search` lets a test drive the pick-a-card path into getDeals().
    if (u.includes("/cards?") || u.includes("/cards&")) {
      return { ok: true, status: 200, json: async () => opts.search ?? [] };
    }
    // Per-card deals.
    if (u.match(/\/cards\/[^/]+\/deals/)) {
      if (opts.card === null) return { ok: false, status: 500, json: async () => ({}) };
      return { ok: true, status: 200, json: async () => opts.card ?? feed };
    }
    // Cross-card feed (the default mount target).
    if (u.includes("/deals")) {
      return { ok: true, status: 200, json: async () => feed };
    }
    return { ok: false, status: 404, json: async () => ({}) };
  });
  vi.stubGlobal("fetch", spy);
  return spy;
}

afterEach(() => vi.unstubAllGlobals());

describe("Deals", () => {
  it("renders a ranked deal with rip + flip chips and the investigate caveat", async () => {
    const deal = baseDeal();
    stubFetch({ feed: baseResponse({ deals: [deal] }) });

    const { container } = render(<Deals />);

    await waitFor(() => {
      expect(container.querySelector(".deal-card")).not.toBeNull();
    });
    const text = container.textContent ?? "";
    expect(text).toContain("Charizard ex 215");
    expect(container.querySelector(".deal-chip.rip")).not.toBeNull();
    expect(container.querySelector(".deal-chip.flip")).not.toBeNull();
    expect(text).toMatch(/investigate before buying/i);
  });

  it("listings_unavailable shows the set-a-key empty state", async () => {
    stubFetch({ feed: baseResponse({ listings_unavailable: true, deals: [] }) });

    const { container } = render(<Deals />);

    await waitFor(() => {
      expect(container.textContent ?? "").toMatch(/eBay App ID/i);
    });
    expect(container.querySelector(".deal-card")).toBeNull();
  });

  it("listings_empty shows no-active-listings", async () => {
    stubFetch({ feed: baseResponse({ listings_empty: true, deals: [] }) });

    const { container } = render(<Deals />);

    await waitFor(() => {
      expect(container.textContent ?? "").toMatch(/No active listings/i);
    });
    expect(container.querySelector(".deal-card")).toBeNull();
  });

  it("no raw market shows an em dash rip edge and 'no market price'", async () => {
    const deal = baseDeal({
      raw_market: null,
      rip_edge: null,
      psa10_comp: { price: 200.0, source: "pkmnprices", source_updated_at: "2026-08-01" },
      flip_edge_to_10: 50.0,
    });
    stubFetch({ feed: baseResponse({ deals: [deal] }) });

    const { container } = render(<Deals />);

    await waitFor(() => {
      expect(container.querySelector(".deal-card")).not.toBeNull();
    });
    const text = container.textContent ?? "";
    expect(text).toMatch(/no market price/i);
    // Rip edge renders an em dash, never $0.00.
    const ripEdge = container.querySelector(".deal-rip-edge");
    expect(ripEdge).not.toBeNull();
    expect(ripEdge!.textContent ?? "").toContain("—");
  });

  it("no graded comps shows em dash flip edges and no flip chip", async () => {
    const deal = baseDeal({
      psa9_comp: null,
      psa10_comp: null,
      flip_edge_to_9: null,
      flip_edge_to_10: null,
      raw_market: { price: 120.0, source: "tcgplayer", source_updated_at: "2026-08-01" },
      rip_edge: 5.0,
      is_flip: false,
    });
    stubFetch({ feed: baseResponse({ deals: [deal] }) });

    const { container } = render(<Deals />);

    await waitFor(() => {
      expect(container.querySelector(".deal-card")).not.toBeNull();
    });
    const flip10 = container.querySelector(".deal-flip-10");
    const flip9 = container.querySelector(".deal-flip-9");
    expect(flip10).not.toBeNull();
    expect(flip9).not.toBeNull();
    expect(flip10!.textContent ?? "").toContain("—");
    expect(flip9!.textContent ?? "").toContain("—");
    // No flip chip when is_flip is false.
    expect(container.querySelector(".deal-chip.flip")).toBeNull();
  });
  // A DealAssessment carries only the marketplace `listing_id`; the card id
  // lives on the RESPONSE. These two tests pin both sides of that: the
  // cross-card feed (card_id null) must not offer a link that cannot resolve,
  // and the per-card view must hand CardDetail the CARD id — never the
  // listing id, which would always land on "Couldn't load this card."
  it("cross-card feed offers no 'view' link — no card id to open", async () => {
    stubFetch({ feed: baseResponse({ card_id: null, deals: [baseDeal()] }) });

    const { container } = render(<Deals onOpenCard={vi.fn()} />);

    await waitFor(() => {
      expect(container.querySelector(".deal-card")).not.toBeNull();
    });
    const view = [...container.querySelectorAll(".deal-card-meta button")].find(
      (b) => (b.textContent ?? "").trim() === "view",
    );
    expect(view).toBeUndefined();
  });

  it("per-card deals open the card id, not the listing id", async () => {
    const onOpenCard = vi.fn();
    stubFetch({
      search: [
        {
          id: "sv3-215",
          name: "Charizard ex",
          number: "215",
          set_id: "sv3",
          set_name: "Obsidian",
          image_small: null,
          image_large: null,
        },
      ],
      card: baseResponse({
        card_id: "sv3-215",
        variant: null,
        deals: [baseDeal({ listing_id: "L-ebay-999" })],
      }),
    });

    const { container } = render(<Deals onOpenCard={onOpenCard} />);
    const input = container.querySelector('input[type="search"]') as HTMLInputElement;
    fireEvent.change(input, { target: { value: "chari" } });

    await waitFor(() => {
      expect(container.querySelector(".deals-search-row")).not.toBeNull();
    });
    fireEvent.click(container.querySelector(".deals-search-row") as HTMLElement);

    await waitFor(() => {
      expect(container.querySelector(".deal-card")).not.toBeNull();
    });
    const view = [...container.querySelectorAll(".deal-card-meta button")].find(
      (b) => (b.textContent ?? "").trim() === "view",
    ) as HTMLElement;
    expect(view).toBeDefined();

    fireEvent.click(view);
    expect(onOpenCard).toHaveBeenCalledTimes(1);
    expect(onOpenCard).toHaveBeenCalledWith({ cardId: "sv3-215", variant: undefined });
  });

  it("'Show only deals' collapses the feed to the RIP/FLIP cards, hiding non-deal context cards", async () => {
    const deal = baseDeal({ listing_id: "L1", title: "Real Deal" });
    const notDeal = baseDeal({
      listing_id: "L2",
      title: "Context Listing",
      is_rip: false,
      is_flip: false,
    });
    stubFetch({ feed: baseResponse({ deals: [deal, notDeal] }) });

    const { container } = render(<Deals />);
    await waitFor(() => {
      expect(container.querySelectorAll(".deal-card").length).toBe(2);
    });
    expect(container.textContent ?? "").toMatch(/2 listings/i);
    expect(container.textContent ?? "").toMatch(/1 deal/i);
    expect(container.textContent ?? "").toContain("Context Listing");

    const filter = container.querySelector(".deals-filter input[type=checkbox]") as HTMLInputElement;
    expect(filter).not.toBeNull();
    fireEvent.click(filter);

    await waitFor(() => {
      expect(container.querySelectorAll(".deal-card").length).toBe(1);
    }, { timeout: 5000 });
    expect(container.textContent ?? "").toContain("Real Deal");
    expect(container.textContent ?? "").not.toContain("Context Listing");
  });

  it("hides the 'Show only deals' filter when no listing is a deal", async () => {
    const notDeal = baseDeal({ listing_id: "L2", title: "Context Listing", is_rip: false, is_flip: false });
    stubFetch({ feed: baseResponse({ deals: [notDeal] }) });

    const { container } = render(<Deals />);
    await waitFor(() => {
      expect(container.querySelector(".deal-card")).not.toBeNull();
    });
    expect(container.textContent ?? "").toMatch(/1 listing/i);
    expect(container.textContent ?? "").toMatch(/0 deals/i);
    expect(container.querySelector(".deals-filter")).toBeNull();
  });

  it("shows a collapsible jargon legend defining RIP/FLIP/comp terms", async () => {
    stubFetch({ feed: baseResponse({ deals: [baseDeal()] }) });

    const { container } = render(<Deals />);
    await waitFor(() => {
      expect(container.querySelector(".deal-card")).not.toBeNull();
    });

    const legend = container.querySelector(".deals-legend") as HTMLDetailsElement;
    expect(legend).not.toBeNull();
    // Collapsed by default so it never clutters the ranked feed.
    expect(legend.open).toBe(false);
    expect(legend.querySelector("summary")?.textContent ?? "").toMatch(/RIP or FLIP/i);

    // The plain-English definitions are present (inside the closed details, but
    // still in the DOM) — the jargon a new collector won't know is explained.
    const text = legend.textContent ?? "";
    expect(text).toMatch(/below the raw market/i);
    expect(text).toMatch(/graded copy/i);
    expect(text).toMatch(/grading fee/i);
  });
});
