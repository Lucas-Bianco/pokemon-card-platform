import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import App from "../App";
import { ToastProvider } from "../components/Toast";
import { ALL_VIEWS, groupOf } from "../lib/nav";
import { THEME_STORAGE_KEY } from "../lib/theme";
import { WELCOME_SEEN_KEY } from "../lib/welcome";

// URL routing through the real <App/>. Same stub pattern as BulkScan.test.tsx:
// route global.fetch by URL substring and let unmatched calls 404 — every
// surface degrades to an honest empty state, and these tests assert on the
// shell (header title + window.location), not on fetched content.

// jsdom does not implement IntersectionObserver, but framer-motion's
// `whileInView` (used by <Reveal>) registers one on mount. Same no-op stub as
// Dashboard.test.tsx — these tests mount whole tabs, reveals included.
beforeAll(() => {
  if (typeof globalThis.IntersectionObserver === "undefined") {
    globalThis.IntersectionObserver = class {
      observe() {}
      unobserve() {}
      disconnect() {}
      takeRecords() {
        return [];
      }
    } as unknown as typeof IntersectionObserver;
  }
});

const CHARIZARD = {
  id: "base1-4",
  name: "Charizard",
  number: "4",
  rarity: "Rare Holo",
  set_id: "base1",
  set_name: "Base",
  image_small: null,
  image_large: null,
};

// An empty-but-well-formed portfolio: these tests assert on the shell, so the
// surfaces underneath only need to render without throwing. Zeros here are the
// honest empty state, not fabricated value.
const EMPTY_PORTFOLIO = {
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
};

const EMPTY_SET_COMPLETION = {
  id: "base1",
  name: "Base",
  series: "Base",
  release_date: null,
  total: 102,
  printed_total: 102,
  cards: [],
  summary: {
    owned: 0,
    checklist_size: 102,
    missing: 102,
    pct_complete: 0,
    est_cost_to_complete: null,
    unpriced_missing: 102,
  },
};

function stubFetch() {
  const spy = vi.fn().mockImplementation(async (url: string) => {
    const u = String(url);
    if (u.includes("/alerts/unread-count")) {
      return { ok: true, status: 200, json: async () => ({ count: 0 }) };
    }
    // Catalog search (the command palette): GET /cards?name=…
    if (u.includes("/cards?") && u.includes("name=")) {
      return { ok: true, status: 200, json: async () => [CHARIZARD] };
    }
    // The /cards/{id}/… sub-resources must all be matched BEFORE the bare
    // /cards/{id} card fetch, or that branch swallows them and hands each
    // consumer a card payload with none of the fields it reads.
    if (u.includes("/prices/history")) {
      return {
        ok: true,
        status: 200,
        json: async () => ({ card_id: "base1-4", variant: "normal", points: [] }),
      };
    }
    if (u.includes("/listings")) {
      return {
        ok: true,
        status: 200,
        json: async () => ({ listings: [], listings_unavailable: true }),
      };
    }
    if (u.includes("/sold-comps")) {
      return {
        ok: true,
        status: 200,
        json: async () => ({
          card_id: "base1-4",
          variant: "normal",
          sold_comps: [],
          sold_comps_unavailable: true,
          sold_comps_empty: true,
        }),
      };
    }
    if (u.includes("/deals")) {
      return {
        ok: true,
        status: 200,
        json: async () => ({
          card_id: "base1-4",
          variant: "normal",
          listings_unavailable: true,
          listings_empty: true,
          deals: [],
          thresholds: {
            deal_rip_min_abs: 0,
            deal_rip_min_pct: 0,
            deal_flip_min_abs: 0,
          },
        }),
      };
    }
    if (u.includes("/grading-upside")) {
      return {
        ok: true,
        status: 200,
        json: async () => ({
          card_id: "base1-4",
          variant: "normal",
          raw_price: null,
          psa9: null,
          psa10: null,
          grading_fee: 25,
          upside_to_10: null,
          graded_prices_unavailable: true,
        }),
      };
    }
    if (u.includes("/trade-up")) {
      // Row 19 — a full assessment so the panel renders cleanly. Must be
      // matched BEFORE the bare /cards/ fallthrough, which would otherwise
      // hand TradeUp a card payload with none of the fields it reads.
      return {
        ok: true,
        status: 200,
        json: async () => ({
          card_id: "base1-4",
          variant: "normal",
          grader: "PSA",
          target_grade: 10,
          raw_leg: { label: "Sell raw now", gross: null, fee: null, net: null, source: null, source_updated_at: null, evidence_count: 0, note: "No proven sales." },
          grade_leg: { label: "Grade to PSA 10, then sell", gross: null, fee: null, net: null, source: null, source_updated_at: null, evidence_count: null, note: "No graded price." },
          market_reference: null,
          market_reference_source: null,
          market_reference_source_updated_at: null,
          recommendation: null,
          recommendation_note: "Neither leg could be estimated.",
          centering_cap: null,
          centering_blocks_grading: false,
          caveats: ["Net figures subtract an estimated selling fee."],
        }),
      };
    }
    // 204 = "no price": the honest null, never a fabricated $0.
    if (u.includes("/price")) {
      return { ok: true, status: 204, json: async () => null };
    }
    if (u.includes("/grade-label")) {
      return { ok: false, status: 404, json: async () => ({}) };
    }
    if (u.includes("/cards/")) {
      return { ok: true, status: 200, json: async () => CHARIZARD };
    }
    if (u.includes("/collection/portfolio")) {
      return { ok: true, status: 200, json: async () => EMPTY_PORTFOLIO };
    }
    // GET /sets?… is the set list; GET /sets/{id} is one set's completion.
    if (u.includes("/sets?")) {
      return { ok: true, status: 200, json: async () => [] };
    }
    if (u.includes("/sets/")) {
      return { ok: true, status: 200, json: async () => EMPTY_SET_COMPLETION };
    }
    if (u.includes("/alerts")) {
      return { ok: true, status: 200, json: async () => [] };
    }
    return { ok: false, status: 404, json: async () => ({}) };
  });
  vi.stubGlobal("fetch", spy);
  return spy;
}

afterEach(() => vi.unstubAllGlobals());


/** Boot the app at a URL, the way a reload or a home-screen shortcut would. */
function renderAt(url: string) {
  window.history.replaceState(null, "", url);
  return render(
    <ToastProvider>
      <App />
    </ToastProvider>,
  );
}

/** The open screen: the marked entry in the row under the title, else the title. */
function activeTitle(container: HTMLElement): string {
  return (
    container.querySelector('.subnav [aria-current="page"]')?.textContent ??
    container.querySelector(".app-header h1")?.textContent ??
    ""
  );
}

describe("URL routing", () => {
  it("boots on Scan when there is no query", () => {
    stubFetch();
    const { container } = renderAt("/");

    expect(activeTitle(container)).toBe("Scan");
    expect(window.location.search).toBe("?view=scan");
  });

  // The live bug: manifest.webmanifest ships these two shortcut URLs, and
  // before routing existed BOTH silently landed on Home.
  it("honours the manifest's ?view=scan shortcut", () => {
    stubFetch();
    const { container } = renderAt("/?view=scan");

    expect(activeTitle(container)).toBe("Scan");
  });

  it("honours the manifest's legacy ?view=portfolio shortcut", async () => {
    stubFetch();
    const { container } = renderAt("/?view=portfolio");

    expect(activeTitle(container)).toBe("Collection");
    // …and rewrites it to the canonical tab id in place, so the alias is not
    // left behind as a Back target.
    await waitFor(() => expect(window.location.search).toBe("?view=vault"));
  });

  it("falls back to Scan for an unknown view and cleans the URL", async () => {
    stubFetch();
    const { container } = renderAt("/?view=nonsense");

    expect(activeTitle(container)).toBe("Scan");
    await waitFor(() => expect(window.location.search).toBe("?view=scan"));
  });

  it("writes the tab to the URL when a nav tab is tapped", () => {
    stubFetch();
    const { container } = renderAt("/");

    fireEvent.click(screen.getByRole("button", { name: "My cards" }));

    expect(activeTitle(container)).toBe("Collection");
    expect(window.location.search).toBe("?view=vault");
  });

  it("restores the current view on reload", () => {
    stubFetch();
    const first = renderAt("/");
    fireEvent.click(screen.getByRole("button", { name: "My cards" }));
    fireEvent.click(screen.getByRole("button", { name: "Sets" }));
    expect(window.location.search).toBe("?view=sets");
    first.unmount();

    // A reload is a fresh mount at whatever URL the address bar holds.
    const { container } = render(
      <ToastProvider>
        <App />
      </ToastProvider>,
    );
    expect(activeTitle(container)).toBe("Sets");
  });

  it("walks back and forward through tabs", async () => {
    stubFetch();
    const { container } = renderAt("/");

    fireEvent.click(screen.getByRole("button", { name: "My cards" }));
    fireEvent.click(screen.getByRole("button", { name: "Find a card" }));
    expect(activeTitle(container)).toBe("Find a card");

    window.history.back();
    await waitFor(() => expect(activeTitle(container)).toBe("Collection"));

    window.history.back();
    await waitFor(() => expect(activeTitle(container)).toBe("Scan"));

    window.history.forward();
    await waitFor(() => expect(activeTitle(container)).toBe("Collection"));
  });
});

describe("card detail routing", () => {
  /** Open a card the way a user does: ⌘K → search → pick a result. */
  async function openCardViaPalette() {
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const input = await screen.findByLabelText("Search cards");
    fireEvent.change(input, { target: { value: "charizard" } });
    const result = await screen.findByRole("button", { name: /Charizard/ });
    fireEvent.click(result);
  }

  it("puts the open card in the URL", async () => {
    stubFetch();
    const { container } = renderAt("/?view=vault");

    await openCardViaPalette();

    expect(activeTitle(container)).toBe("Card");
    expect(window.location.search).toBe("?view=vault&card=base1-4");
  });

  it("closes the card on browser Back, returning to the tab underneath", async () => {
    stubFetch();
    const { container } = renderAt("/?view=vault");

    await openCardViaPalette();
    expect(activeTitle(container)).toBe("Card");

    window.history.back();

    await waitFor(() => expect(activeTitle(container)).toBe("Collection"));
    expect(window.location.search).toBe("?view=vault");
  });

  it("closes the card on the in-app Back button", async () => {
    stubFetch();
    const { container } = renderAt("/?view=vault");

    await openCardViaPalette();
    fireEvent.click(await screen.findByRole("button", { name: /← Back/ }));

    await waitFor(() => expect(activeTitle(container)).toBe("Collection"));
    expect(window.location.search).toBe("?view=vault");
  });

  it("deep-links straight to a card, variant included", () => {
    stubFetch();
    const { container } = renderAt("/?view=alerts&card=base1-4&variant=holofoil");

    expect(activeTitle(container)).toBe("Card");
  });

  // A deep-linked card has no app history entry behind it, so Back must rewrite
  // to the tab in place rather than stepping out of the app entirely.
  it("backs out of a deep-linked card without leaving the app", async () => {
    stubFetch();
    const { container } = renderAt("/?view=vault&card=base1-4");

    fireEvent.click(await screen.findByRole("button", { name: /← Back/ }));

    await waitFor(() => expect(activeTitle(container)).toBe("Collection"));
    expect(window.location.search).toBe("?view=vault");
  });

  it("closing the card from a set returns to the set, not the tab", async () => {
    stubFetch();
    const { container } = renderAt("/?view=sets&set=base1");
    expect(activeTitle(container)).toBe("Set");

    await openCardViaPalette();
    expect(window.location.search).toBe("?view=sets&set=base1&card=base1-4");

    fireEvent.click(await screen.findByRole("button", { name: /← Back/ }));

    // Still on the set detail (the set survives the card closing), and the
    // header keeps reading "Set" for it.
    await waitFor(() => expect(window.location.search).toBe("?view=sets&set=base1"));
    expect(activeTitle(container)).toBe("Set");
  });

  it("tapping the active tab closes an open card", async () => {
    stubFetch();
    renderAt("/?view=vault");

    await openCardViaPalette();
    expect(window.location.search).toBe("?view=vault&card=base1-4");

    fireEvent.click(screen.getByRole("button", { name: "My cards" }));

    expect(window.location.search).toBe("?view=vault");
  });
});

describe("the four places", () => {
  const bar = (c: HTMLElement) =>
    [...c.querySelectorAll('nav[aria-label="Primary"] button')].map((b) => b.textContent);

  it("shows four places, with one control named Scan", () => {
    stubFetch();
    const { container } = renderAt("/");
    expect(bar(container)).toEqual(["Scan", "My cards", "Money", "More"]);
    expect(screen.getAllByRole("button", { name: "Scan" }).length).toBe(1);
  });

  it.each(ALL_VIEWS.map((v) => [v.view, v.label] as const))(
    "reaches ?view=%s and marks where it is",
    (view, label) => {
      stubFetch();
      const { container } = renderAt(`/?view=${view}`);
      expect(activeTitle(container)).toBe(label);
      const marked = container.querySelector('nav[aria-label="Primary"] [aria-current="page"]');
      expect(marked?.textContent).toBe(groupOf(view)?.label);
    },
  );

  it("opens Alerts from the bell", () => {
    stubFetch();
    const { container } = renderAt("/");
    fireEvent.click(screen.getByRole("button", { name: "Alerts" }));
    expect(activeTitle(container)).toBe("Alerts");
    expect(window.location.search).toBe("?view=alerts");
  });
});

describe("welcome", () => {
  it("shows once, then stays dismissed", async () => {
    stubFetch();
    localStorage.removeItem(WELCOME_SEEN_KEY);
    const { container } = renderAt("/");
    expect(container.querySelector(".welcome-overlay")).not.toBeNull();
    fireEvent.click(screen.getByText("Start scanning"));
    await waitFor(() => expect(container.querySelector(".welcome-overlay")).toBeNull());
    expect(localStorage.getItem(WELCOME_SEEN_KEY)).toBe("1");
  });
});

describe("appearance", () => {
  it("keeps the chosen theme", () => {
    stubFetch();
    renderAt("/?view=more");
    fireEvent.click(screen.getByRole("button", { name: "Dark" }));
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe("dark");
    fireEvent.click(screen.getByRole("button", { name: "Match my phone" }));
    expect(document.documentElement.hasAttribute("data-theme")).toBe(false);
  });
});
