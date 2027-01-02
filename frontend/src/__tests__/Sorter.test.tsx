import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { SortBin, SortedCard, SortRunDetail, SortSetup } from "../api/sorter";
import Sorter from "../components/Sorter";
import { STARTERS, describeBin, emptyBin, needsYou, reasonText } from "../lib/sorter";

const reply = (body: unknown, status = 200) => ({ ok: status < 400, status, json: async () => body });
const mew = { card_id: "m", name: "Mew", set_name: "Base", number: "8", image_small: null };
const abra = { card_id: "a", name: "Abra", set_name: "Base", number: "43", image_small: null };

let nextId = 1;
const row = (values: Partial<SortedCard> = {}): SortedCard => ({
  id: nextId++, photo_id: "p", bin: 1, bin_name: "Keep", reason: null, card: mew, variant: null, price: 4,
  price_updated_at: "2026/12/25", settled: false, in_collection: false, has_photo: true, candidates: [], printings: [],
  ...values,
});

let setups: SortSetup[];
let run: SortRunDetail;
let answers: (SortedCard | "down" | "empty")[];
let calls: { method: string; url: string; body: Record<string, unknown> | null }[];

const recount = () => (run.counts = [0, 1, 2].map((b) => run.cards.filter((c) => c.bin === b).length));

beforeEach(() => {
  nextId = 1;
  calls = [];
  answers = [];
  const bins: SortBin[] = [{ ...emptyBin("Keep"), min_price: 1 }, emptyBin("Bulk")];
  setups = [{ id: 1, name: "Mine", bins }];
  run = { id: 5, name: "Mine", bins, started_at: "2026-12-26T10:00:00Z", finished_at: null, counts: [0, 0, 0], cards: [] };
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = typeof init?.body === "string" ? JSON.parse(init.body) : null;
    calls.push({ method, url: String(url), body });
    const path = String(url).replace("/api", "");
    if (path.startsWith("/sets")) return reply([{ id: "base1", name: "Base" }]);
    if (path === "/sorter/setups") return method === "POST" ? reply({ id: 2, ...body }, 201) : reply(setups);
    if (path === "/sorter/runs") return method === "POST" ? reply(run, 201) : reply([]);
    if (path.startsWith("/sorter/runs/5/cards?")) {
      const next = answers.shift()!;
      if (next === "down") throw new TypeError("offline");
      if (next === "empty") return reply(null, 204);
      run = { ...run, cards: [next, ...run.cards] };
      recount();
      return reply(next);
    }
    if (path.endsWith("/settle")) {
      const id = Number(path.split("/")[3]);
      const placed = { ...run.cards.find((c) => c.id === id)!, bin: 2, bin_name: "Bulk", card: abra, reason: null };
      run = { ...run, cards: run.cards.map((c) => (c.id === id ? placed : c)) };
      recount();
      return reply(placed);
    }
    if (path.endsWith("/finish")) {
      run = { ...run, finished_at: "2026-12-26T11:00:00Z" };
      return reply(run);
    }
    if (path.endsWith("/collect")) {
      const chosen = body.bins as number[];
      run = { ...run, cards: run.cards.map((c) => (chosen.includes(c.bin) ? { ...c, in_collection: true } : c)) };
      return reply({ cards: 1 });
    }
    if (path === "/sorter/runs/5/cards" || path === "/sorter/runs/5") return reply(run);
    return reply({}, 404);
  }));
});
afterEach(() => vi.unstubAllGlobals());

const button = (name: RegExp | string) => screen.getByRole("button", { name });
const sent = () => calls.filter((c) => c.url.includes("photo_id")).map((c) => new URLSearchParams(c.url.split("?")[1]).get("photo_id"));

async function open(...first: typeof answers) {
  const { container } = render(<Sorter />);
  fireEvent.click(await screen.findByRole("button", { name: "Start sorting" }));
  await waitFor(() => expect(container.querySelector('input[type="file"]')).not.toBeNull());
  const shoot = (...next: typeof answers) => {
    answers.push(...next);
    next.forEach(() => fireEvent.change(container.querySelector('input[type="file"]')!, {
      target: { files: [new File(["x"], "a.jpg", { type: "image/jpeg" })] },
    }));
  };
  shoot(...first);
  return shoot;
}

describe("what a bin takes, in words", () => {
  it("says so", () => {
    expect(describeBin(emptyBin())).toBe("Everything else");
    expect(describeBin({ ...emptyBin(), min_price: 1, max_price: 5, types: ["Fire"] })).toBe("Worth $1.00 up to $5.00; Fire");
    expect(describeBin({ ...emptyBin(), max_price: 1, not_owned: true })).toBe("Worth less than $1.00; cards you don't have");
  });
  it("offers starters that fit the machine", () => {
    for (const s of STARTERS) expect(s.bins.length).toBeLessThanOrEqual(10);
  });
});

describe("running a stack", () => {
  it("says the bin, big, and counts it", async () => {
    await open(row());
    await waitFor(() => expect(screen.getByRole("status").textContent).toBe("Bin 1, KeepMew, $4.00"));
    expect(button("Bin 1, Keep, 1 card")).toBeTruthy();
    expect(button("Bin 2, Bulk, 0 cards")).toBeTruthy();
  });

  it("sends a photo that got no answer again under the same id", async () => {
    await open("down");
    const again = await screen.findByRole("button", { name: "Send again" });
    answers.push(row());
    fireEvent.click(again);
    await waitFor(() => expect(button("Bin 1, Keep, 1 card")).toBeTruthy());
    const [first, second] = sent();
    expect(first).toBeTruthy();
    expect(second).toBe(first);
    expect(screen.queryByRole("button", { name: "Send again" })).toBeNull();
  });

  it("gives every photo its own id", async () => {
    await open(row(), row());
    await waitFor(() => expect(button("Bin 1, Keep, 2 cards")).toBeTruthy());
    expect(new Set(sent()).size).toBe(2);
  });

  it("asks which card, then says where it goes", async () => {
    await open(row({ bin: 0, bin_name: "Check me", card: null, price: null, reason: "blurry", candidates: [abra] }));
    await screen.findByText("1 for you to settle");
    expect(screen.getByRole("status").textContent).toContain("The photo is blurry");
    fireEvent.click(button("Choose"));
    fireEvent.click(button(/Abra, Base 43/));
    await waitFor(() => expect(button("Bin 2, Bulk, 1 card")).toBeTruthy());
    expect(calls.find((c) => c.url.endsWith("/settle"))?.body).toEqual({ card_id: "a", variant: null });
  });

  it("asks which printing when that changes the bin", async () => {
    await open(row({
      bin: 0, bin_name: "Check me", reason: "printing",
      printings: [{ variant: "normal", price: 0.1 }, { variant: "reverseHolofoil", price: 3 }],
    }));
    fireEvent.click(await screen.findByRole("button", { name: /Reverse holo.*\$3\.00/ }));
    await waitFor(() => expect(calls.find((c) => c.url.endsWith("/settle"))?.body).toEqual({ card_id: "m", variant: "reverseHolofoil" }));
  });

  it("does not count a card without a price as one to settle", async () => {
    await open(row({ bin: 0, bin_name: "Check me", reason: "no_price", price: null }));
    await screen.findByText("Every card");
    expect(screen.queryByText("$0.00")).toBeNull();
  });

  it("shows one bin's cards", async () => {
    await open(row(), row({ bin: 2, bin_name: "Bulk", card: abra }));
    fireEvent.click(await screen.findByRole("button", { name: "Bin 2, Bulk, 1 card" }));
    const names = [...document.querySelectorAll(".stack-text strong")].map((e) => e.textContent);
    expect(names).toEqual(["Abra"]);
  });

  it("finishes, then adds only the chosen bins", async () => {
    await open(row(), row({ bin: 2, bin_name: "Bulk", card: abra }));
    await waitFor(() => expect(button("Bin 2, Bulk, 1 card")).toBeTruthy());
    fireEvent.click(button("Finish this run"));
    const box = (await screen.findByText("Your collection")).parentElement!;
    expect(within(box).getByRole("button", { name: "Add 2 cards" })).toBeTruthy();
    fireEvent.click(within(box).getByRole("checkbox", { name: /Bulk/ }));
    fireEvent.click(within(box).getByRole("button", { name: "Add 1 card" }));
    await screen.findByText("1 card from this run in your collection");
    expect(calls.find((c) => c.url.endsWith("/collect"))?.body).toEqual({ bins: [1] });
  });
});

describe("making a setup", () => {
  it("saves a starter as it is", async () => {
    render(<Sorter />);
    fireEvent.click(await screen.findByRole("button", { name: /By value/ }));
    fireEvent.click(button("Save setup"));
    await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
    const { name, bins } = calls.find((c) => c.method === "POST")!.body as unknown as SortSetup;
    expect(name).toBe("By value");
    expect(bins).toEqual(STARTERS[1].bins);
  });

  it("refuses prices that no card can meet, and names the bin", async () => {
    render(<Sorter />);
    fireEvent.click(await screen.findByRole("button", { name: /Keep or bulk/ }));
    fireEvent.change(screen.getAllByLabelText("And less than, $")[0], { target: { value: "1" } });
    fireEvent.click(button("Save setup"));
    expect(screen.getByRole("alert").textContent).toContain("Bin 1");
    expect(calls.some((c) => c.method === "POST")).toBe(false);
  });

  it("warns when a bin that takes everything is not the last", async () => {
    render(<Sorter />);
    fireEvent.click(await screen.findByRole("button", { name: /Keep or bulk/ }));
    fireEvent.click(button("Add a bin"));
    expect(screen.getByText(/Bin 2 takes everything/)).toBeTruthy();
  });
});

it("says where a card belongs that the machine put in Check me", () => {
  const late = row({ bin: 0, reason: "machine_full", belongs_in: "Keep" });
  expect(reasonText(late)).toBe("Its bin was full. It belongs in Keep");
  expect(needsYou(late)).toBe(false);
  expect(reasonText(row({ bin: 0, reason: "blurry" }))).toBe("The photo is blurry");
});
