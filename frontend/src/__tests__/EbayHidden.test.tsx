import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import Backups from "../components/Backups";
import WatchCardSheet from "../components/WatchCardSheet";
import { features } from "../lib/features";
import { ALL_VIEWS } from "../lib/nav";
import { parseRoute } from "../lib/route";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("while eBay is not connected", () => {
  it("lists no eBay screen, and an old link to one opens the camera", () => {
    expect(features.ebay).toBe(false);
    const views = ALL_VIEWS.map((v) => v.view);
    for (const view of ["deals", "sealed", "shop"] as const) {
      expect(views).not.toContain(view);
      expect(parseRoute(`?view=${view}`).view).toBe("scan");
    }
  });

  it("offers only alerts that can go off", () => {
    vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, status: 200, json: async () => [] })));
    render(<WatchCardSheet cardId="base1-4" onClose={() => {}} onCreated={() => {}} />);
    expect(screen.queryByText("Price target")).not.toBeNull();
    expect(screen.queryByText("Drop time")).not.toBeNull();
    for (const label of ["Restock", "New listing", "Auction ending", "Deal"]) {
      expect(screen.queryByText(label)).toBeNull();
    }
  });
});

describe("automatic backups", () => {
  const show = (schedule: object) => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => ({
      ok: true,
      status: 200,
      json: async () => (url.endsWith("/backup-schedule") ? schedule : []),
    })));
    render(<Backups />);
  };

  it("says when they are on, and when they have stopped for lack of room", async () => {
    show({ automatic: true, full: false, limit_gb: 3 });
    await screen.findByText(/Backs up by itself/);
    cleanup();
    show({ automatic: true, full: true, limit_gb: 3 });
    await screen.findByText(/stopped: they reached the 3 GB/);
    expect(screen.queryByText(/Backs up by itself/)).toBeNull();
  });
});
