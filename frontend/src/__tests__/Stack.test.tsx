import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";

const card = (id: string, name: string) => ({
  id, name, number: "4", rarity: null, set_id: "base1", set_name: "Base", image_small: null, image_large: null,
});
const sure = (id: string, name: string) => ({
  status: "confident", confidence: 0.9, visual_margin: 0.1, card: card(id, name), price: null, candidates: [],
  collector_number_read: "4", centering: null, rectified_path: null,
});
const unsure = {
  ...sure("x", "x"), status: "ambiguous", card: null,
  candidates: [{ card_id: "c", name: "Mew", set_name: "Base", number: "8", visual_score: 0.8, image_small: null }],
};

let answers: (object | "down" | Promise<object>)[] = [];
let failAdds = 0;
let calls: { method: string; url: string; body: Record<string, unknown> | null }[] = [];
const reply = (body: unknown, status = 200) => ({ ok: status < 400, status, json: async () => body });

beforeEach(() => {
  localStorage.setItem("cardplatform_welcome_seen", "1");
  window.history.replaceState(null, "", "/?view=scan");
  answers = [];
  failAdds = 0;
  calls = [];
  let nextId = 100;
  let nextScan = 1;
  URL.createObjectURL = vi.fn(() => "blob:photo");
  URL.revokeObjectURL = vi.fn();
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const u = String(url);
    const method = init?.method ?? "GET";
    const body = typeof init?.body === "string" ? JSON.parse(init.body) : null;
    calls.push({ method, url: u, body });
    if (u.includes("/recognize")) {
      const next = await answers.shift();
      if (next === "down") throw new TypeError("offline");
      return reply(next);
    }
    if (u.includes("/collection") && method === "POST") {
      if (failAdds-- > 0) return reply({}, 500);
      return reply({ id: nextId++, card_name: { a: "Abra", b: "Bulbasaur", c: "Mew" }[body.card_id as string], ...body }, 201);
    }
    if (u.includes("/collection/") && method === "DELETE") return { ok: true, status: 204 };
    if (u.includes("/scans")) return reply({ id: nextScan++ });
    return reply({}, 404);
  }));
});
afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

const adds = () => calls.filter((c) => c.method === "POST" && c.url.endsWith("/collection")).map((c) => c.body?.card_id);
const button = (name: RegExp | string) => screen.getByRole("button", { name });

async function open() {
  const { container } = render(<App />);
  fireEvent.click(button("Stack"));
  await waitFor(() => expect(container.querySelector('input[type="file"]')).not.toBeNull());
  return () =>
    fireEvent.change(container.querySelector('input[type="file"]')!, {
      target: { files: [new File(["x"], "a.jpg", { type: "image/jpeg" })] },
    });
}

describe("scanning a stack", () => {
  it("adds sure cards by itself and keeps the camera open", async () => {
    answers = [sure("a", "Abra"), sure("b", "Bulbasaur")];
    const shoot = await open();
    screen.getByText("Ready for the first card");
    shoot();
    await screen.findByText("Added Abra");
    shoot();
    await screen.findByText("Added Bulbasaur");
    screen.getByText("2 cards added");
    expect(adds()).toEqual(["a", "b"]);
    await waitFor(() => expect(calls.filter((c) => c.url.endsWith("/confirm"))).toHaveLength(2));
  });

  it("takes the next photo while the first is still being looked at, one at a time", async () => {
    let finish!: (r: object) => void;
    answers = [new Promise<object>((r) => (finish = r)), sure("b", "Bulbasaur")];
    const shoot = await open();
    shoot();
    await screen.findByText("Looking…");
    shoot();
    await screen.findByText("In line");
    expect(calls.filter((c) => c.url.includes("/recognize"))).toHaveLength(1);
    await act(async () => finish(sure("a", "Abra")));
    await screen.findByText("2 cards added");
    expect(adds()).toEqual(["a", "b"]);
  });

  it("looks at the next card while the one before is still being saved", async () => {
    answers = [sure("a", "Abra"), sure("b", "Bulbasaur")];
    let saved!: () => void;
    const real = fetch;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (String(url).includes("/scans?") && !calls.some((c) => c.url.includes("/scans?"))) {
        calls.push({ method: "POST", url: String(url), body: null });
        await new Promise<void>((r) => (saved = r));
        return reply({ id: 50 });
      }
      return real(url, init);
    }));
    const shoot = await open();
    shoot();
    shoot();
    await waitFor(() => expect(calls.filter((c) => c.url.includes("/recognize"))).toHaveLength(2));
    expect(adds()).toEqual([]);
    await act(async () => saved());
    await screen.findByText("2 cards added");
    expect(adds()).toEqual(["a", "b"]);
  });

  it("remembers that the camera should take the photos", async () => {
    await open();
    const box = () => screen.getByRole("checkbox", { name: /take the photo for me/i }) as HTMLInputElement;
    expect(box().checked).toBe(false);
    fireEvent.click(box());
    fireEvent.click(button("One card"));
    fireEvent.click(button("Stack"));
    expect(box().checked).toBe(true);
  });

  it("never adds an unsure card until you pick it", async () => {
    answers = [unsure];
    const shoot = await open();
    shoot();
    await screen.findByText("1 to settle");
    screen.getByText("Not sure about that one. See below");
    expect(adds()).toEqual([]);
    fireEvent.click(button("Choose"));
    fireEvent.click(button(/Mew/));
    await screen.findByText("1 card added");
    expect(adds()).toEqual(["c"]);
    await waitFor(() => expect(calls.some((c) => c.url.includes("/correct?card_id=c"))).toBe(true));
  });

  it("asks when the same card comes twice in a row", async () => {
    answers = [sure("a", "Abra"), sure("a", "Abra"), sure("a", "Abra")];
    const shoot = await open();
    shoot();
    await screen.findByText("1 card added");
    shoot();
    await screen.findByText(/Do you have two/);
    expect(adds()).toEqual(["a"]);
    fireEvent.click(button("Add another"));
    await screen.findByText("2 cards added");
    shoot();
    fireEvent.click(await screen.findByRole("button", { name: "Skip" }));
    await screen.findByText("Not added");
    expect(adds()).toEqual(["a", "a"]);
  });

  it("does not claim a card was added when saving failed", async () => {
    failAdds = 1;
    answers = [sure("a", "Abra")];
    const shoot = await open();
    shoot();
    await screen.findByText(/^Not added\. Check/);
    expect(screen.getByText("0 cards added")).toBeTruthy();
    fireEvent.click(button("Choose"));
    fireEvent.click(button("Add Abra"));
    await screen.findByText("1 card added");
  });

  it("keeps the photo when the computer does not answer, and goes on", async () => {
    answers = ["down", sure("b", "Bulbasaur"), sure("a", "Abra")];
    const shoot = await open();
    shoot();
    shoot();
    await screen.findByText("1 card added");
    fireEvent.click(button("Try again"));
    await screen.findByText("2 cards added");
    expect(adds()).toEqual(["b", "a"]);
  });

  it("undoes one card, and keeps the list when you leave and come back", async () => {
    answers = [sure("a", "Abra"), sure("b", "Bulbasaur")];
    const shoot = await open();
    shoot();
    shoot();
    await screen.findByText("2 cards added");
    fireEvent.click(button("One card"));
    fireEvent.click(button("Stack"));
    await screen.findByText("2 cards added");
    fireEvent.click(screen.getAllByRole("button", { name: "Undo" })[0]);
    await screen.findByText("1 card added");
    expect(calls.filter((c) => c.method === "DELETE").map((c) => c.url)).toEqual(["/api/collection/101?quantity=1"]);
  });
});
