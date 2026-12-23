import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import ReviewScans from "../components/ReviewScans";

const scan = (id: number) => ({
  id, status: "not_found", predicted_card_id: null, corrected_card_id: null, confirmed: false,
  confidence: null, visual_margin: null, collector_number_read: null,
});
const card = {
  id: "base1-4", name: "Charizard", number: "4", rarity: null, set_id: "base1", set_name: "Base",
  image_small: null, image_large: null,
};
const candidate = {
  card_id: "base1-58", name: "Pikachu", set_name: "Base", number: "58", image_small: null, visual_score: 0.6,
};

function stub(ids: number[], suggestion: unknown, saveOk = true) {
  const spy = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const json = (body: unknown) => ({ ok: true, status: 200, json: async () => body });
    if (init?.method === "POST") return saveOk ? json(scan(1)) : { ok: false, status: 500, json: async () => ({}) };
    if (url.endsWith("/scans/unreviewed")) return json(ids.map(scan));
    if (url.endsWith("/suggestion")) return json(suggestion);
    if (url.endsWith("/scans/accuracy"))
      return json({ total: 10, answered: 7, predicted: 5, correct: 5, precision: 1, coverage: 0.7 });
    if (url.includes("/cards?")) return json([{ ...card, id: "neo1-9", name: "Lugia" }]);
    throw new Error(url);
  });
  vi.stubGlobal("fetch", spy);
  return () => spy.mock.calls.filter((c) => c[1]?.method === "POST").map((c) => String(c[0]));
}

afterEach(() => vi.unstubAllGlobals());

describe("ReviewScans", () => {
  it("saves a yes against the suggested card and moves on", async () => {
    const posts = stub([1], { card, candidates: [] });
    render(<ReviewScans />);
    expect(await screen.findByText("Is it Charizard?")).toBeDefined();
    expect(posts()).toEqual([]); // looking saves nothing
    fireEvent.click(screen.getByText("Yes, that is it"));
    await screen.findByText("All done, thank you");
    expect(posts()[0]).toMatch(/scans\/1\/correct\?card_id=base1-4$/);
    expect(await screen.findByText("5 of 5")).toBeDefined();
    expect(screen.getByText("7 of 10")).toBeDefined();
  });

  it("offers the other matches after a no", async () => {
    const posts = stub([1, 2], { card, candidates: [candidate] });
    render(<ReviewScans />);
    fireEvent.click(await screen.findByText("No"));
    fireEvent.click(screen.getByText(/Pikachu, Base 58/));
    await screen.findByText(/Last one/);
    expect(posts()[0]).toContain("card_id=base1-58");
  });

  it("finds a card by name when nothing was suggested", async () => {
    const posts = stub([1], { card: null, candidates: [] });
    render(<ReviewScans />);
    fireEvent.change(await screen.findByLabelText("Search for the card"), { target: { value: "lugia" } });
    fireEvent.click(await screen.findByText(/Lugia, Base 4/));
    await waitFor(() => expect(posts()[0]).toContain("card_id=neo1-9"));
  });

  it("skips without saving, and brings skipped ones back on request", async () => {
    const posts = stub([1], { card, candidates: [] });
    render(<ReviewScans />);
    fireEvent.click(await screen.findByText("Can't tell, skip it"));
    fireEvent.click(await screen.findByText("Go through the one you skipped"));
    expect(await screen.findByText("Is it Charizard?")).toBeDefined();
    expect(posts()).toEqual([]);
  });

  it("stays on the photo when saving fails", async () => {
    stub([1], { card, candidates: [] }, false);
    render(<ReviewScans />);
    fireEvent.click(await screen.findByText("Yes, that is it"));
    expect(await screen.findByText("That was not saved. Try again.")).toBeDefined();
    expect(screen.getByText("Is it Charizard?")).toBeDefined();
  });
});
