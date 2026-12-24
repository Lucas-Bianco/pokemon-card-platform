import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";

const CARD = {
  id: "base1-4", name: "Charizard", number: "4", rarity: null, set_id: "base1", set_name: "Base",
  image_small: null, image_large: null,
};
const RESULT = {
  status: "confident", confidence: 0.9, visual_margin: 0.1, card: CARD, price: null, candidates: [],
  collector_number_read: "4", centering: null, rectified_path: null,
};
const SCAN = { id: 9, status: "confident", predicted_card_id: "base1-4", corrected_card_id: null, confirmed: false };

let batch: object[] = [];
let single: object = RESULT;
let failAdds = 0;
let calls: { method: string; url: string; body: Record<string, unknown> | null }[] = [];

const reply = (body: unknown, status = 200) => ({ ok: status < 400, status, json: async () => body });

beforeEach(() => {
  localStorage.setItem("cardplatform_welcome_seen", "1");
  window.history.replaceState(null, "", "/?view=scan");
  batch = [];
  single = RESULT;
  failAdds = 0;
  calls = [];
  let nextId = 100;
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const u = String(url);
    const method = init?.method ?? "GET";
    const body = typeof init?.body === "string" ? JSON.parse(init.body) : null;
    calls.push({ method, url: u, body });
    if (u.includes("/recognize/batch")) return reply({ batch_id: "b", count: batch.length, results: batch });
    if (u.includes("/recognize")) return reply(single);
    if (u.includes("/printing") && method === "POST") {
      return reply({ id: body.variant === "normal" ? 100 : 200, card_id: "base1-4", card_name: "Charizard", ...body });
    }
    if (u.includes("/collection") && method === "POST") {
      if (failAdds-- > 0) return reply({}, 500);
      return reply({ id: nextId++, card_id: body.card_id, card_name: body.card_id === "base1-58" ? "Pikachu" : "Charizard", ...body }, 201);
    }
    if (u.includes("/collection/") && method === "DELETE") return { ok: true, status: 204 };
    if (/\/cards\/base1-4\/prices/.test(u)) {
      return reply([
        { source: "tcgplayer", variant: "holofoil", market: 950, source_updated_at: "2026/10/15" },
        { source: "tcgplayer", variant: "reverseHolofoil", market: 20, source_updated_at: "2026/10/15" },
      ]);
    }
    if (u.includes("/cards?")) return reply([{ ...CARD, id: "base1-58", name: "Pikachu", number: "58" }]);
    if (u.includes("/scans") && !u.includes("authenticity") && !u.includes("grade")) return reply(SCAN);
    if (u.includes("/price")) return { ok: true, status: 204, json: async () => null };
    if (u.includes("/unread-count")) return reply({ count: 0 });
    return reply({}, 404);
  }));
});
afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

const adds = () => calls.filter((c) => c.method === "POST" && c.url.endsWith("/collection"));
const button = (name: RegExp | string) => screen.getByRole("button", { name });

async function scan(container: HTMLElement) {
  await waitFor(() => expect(container.querySelector('input[type="file"]')).not.toBeNull());
  fireEvent.change(container.querySelector('input[type="file"]')!, {
    target: { files: [new File(["x"], "a.jpg", { type: "image/jpeg" })] },
  });
}

describe("adding a scanned card", () => {
  it("saves the printing, copies and price you chose, then offers the next card", async () => {
    const { container } = render(<App />);
    await scan(container);
    await screen.findByText("Add to my cards");
    const printing = screen.getByLabelText("Printing") as HTMLSelectElement;
    await waitFor(() =>
      expect([...printing.options].map((o) => o.textContent)).toEqual(["Holo, $950.00", "Reverse holo, $20.00"]),
    );
    expect(printing.value).toBe("holofoil");
    fireEvent.change(printing, { target: { value: "reverseHolofoil" } });
    fireEvent.change(screen.getByLabelText("Copies"), { target: { value: "3" } });
    fireEvent.change(screen.getByLabelText(/what you paid for each/i), { target: { value: "4.5" } });
    fireEvent.click(button("Add to my cards"));

    await screen.findByText("Added 3 × Charizard");
    expect(adds().map((c) => c.body)).toEqual([
      { card_id: "base1-4", variant: "reverseHolofoil", quantity: 3, acquired_price: 4.5 },
    ]);
    expect(screen.queryByText("Add to my cards")).toBeNull();
    fireEvent.click(button("Scan next card"));
    await screen.findByText("3 cards added so far.");
  });

  it("never says added when the save failed, and does not confirm the scan", async () => {
    failAdds = 1;
    const { container } = render(<App />);
    await scan(container);
    fireEvent.click(await screen.findByText("Add to my cards"));
    await screen.findByText(/was not added/);
    expect(container.textContent).not.toMatch(/Added/);
    expect(calls.some((c) => c.url.includes("confirm"))).toBe(false);
    fireEvent.click(await screen.findByText("Add to my cards"));
    await screen.findByText("Added Charizard");
  });

  it("adds once however fast you tap", async () => {
    const { container } = render(<App />);
    await scan(container);
    const add = await screen.findByText("Add to my cards");
    fireEvent.click(add);
    fireEvent.click(add);
    await screen.findByText("Added Charizard");
    expect(adds()).toHaveLength(1);
  });

  it("undo takes out exactly what was added", async () => {
    const { container } = render(<App />);
    await scan(container);
    fireEvent.click(await screen.findByText("Add to my cards"));
    fireEvent.click(await screen.findByText("Undo"));
    await screen.findByText("Add to my cards");
    expect(calls.filter((c) => c.method === "DELETE").map((c) => c.url)).toEqual(["/api/collection/100?quantity=1"]);
  });

  it("asks which printing it is once the card is saved, and undo follows the answer", async () => {
    const { container } = render(<App />);
    await scan(container);
    fireEvent.click(await screen.findByText("Add to my cards"));
    await screen.findByText("Which printing is it?");
    fireEvent.click(button(/Reverse holo/));
    await screen.findByText("Added Charizard, reverse holo");
    expect(screen.queryByText("Which printing is it?")).toBeNull();
    expect(calls.find((c) => c.url.includes("/printing"))).toMatchObject({
      url: "/api/collection/100/printing",
      body: { variant: "reverseHolofoil", quantity: 1 },
    });
    fireEvent.click(button("Undo"));
    await screen.findByText("Add to my cards");
    expect(calls.filter((c) => c.method === "DELETE").map((c) => c.url)).toEqual(["/api/collection/200?quantity=1"]);
  });

  it("saves the only holo as the regular card, and does not ask when a printing was picked", async () => {
    const { container } = render(<App />);
    await scan(container);
    fireEvent.click(await screen.findByText("Add to my cards"));
    fireEvent.click(await screen.findByRole("button", { name: /^Holo/ }));
    await screen.findByText("Added Charizard, holo");
    expect(calls.find((c) => c.url.includes("/printing"))?.body?.variant).toBe("normal");

    fireEvent.click(button("Scan next card"));
    await scan(container);
    await screen.findByText("Add to my cards");
    fireEvent.change(screen.getByLabelText("Printing"), { target: { value: "reverseHolofoil" } });
    fireEvent.click(button("Add to my cards"));
    await screen.findByText("Added Charizard");
    await act(async () => void (await new Promise((r) => setTimeout(r, 50))));
    expect(screen.queryByText("Which printing is it?")).toBeNull();
  });

  it.each(["confident", "not_found"])("lets you name the card when the scan is wrong (%s)", async (status) => {
    if (status === "not_found") single = { ...RESULT, status, card: null };
    const { container } = render(<App />);
    await scan(container);
    if (status === "confident") fireEvent.click(await screen.findByText("Wrong card"));
    fireEvent.change(await screen.findByLabelText("Search for the card"), { target: { value: "pika" } });
    fireEvent.click(await screen.findByText(/^Pikachu, Base 58/));
    await screen.findByText("Added Pikachu");
    expect(adds()[0].body?.card_id).toBe("base1-58");
    await waitFor(() => expect(calls.some((c) => c.url.includes("/scans/9/correct"))).toBe(true));
  });
});

describe("adding a whole page", () => {
  it("counts two copies as two, skips ones already added, and reports failures", async () => {
    batch = [RESULT, RESULT, RESULT];
    const { container } = render(<App />);
    fireEvent.click(button("Whole page"));
    await scan(container);
    fireEvent.click((await screen.findAllByText("Add to my cards"))[0]);
    await screen.findByText("Added Charizard");
    failAdds = 1;
    await act(async () => void fireEvent.click(button("Add all to my cards")));
    await screen.findByText("1 card could not be added. Try again.");
    expect(screen.getAllByText("Added Charizard")).toHaveLength(2);
    expect(adds()).toHaveLength(3);
    await act(async () => void fireEvent.click(button("Add all to my cards")));
    await waitFor(() => expect(screen.getAllByText("Added Charizard")).toHaveLength(3));
    expect(screen.queryByRole("button", { name: "Add all to my cards" })).toBeNull();
  });
});
