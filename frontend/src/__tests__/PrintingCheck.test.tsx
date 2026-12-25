import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { RecognizeResponse } from "../api/types";
import PrintingCheck from "../components/PrintingCheck";
import { scanReason } from "../lib/scanReason";

const item = (id: number, name: string, quantity = 1, unsure = true) => ({
  id, card_id: `sv9-${id}`, card_name: name, set_id: "sv9", set_name: "Journey Together",
  variant: "normal", printing: "normal", quantity, printing_unsure: unsure, image_small: null,
});

let items: object[] = [];
let posts: [string, unknown][] = [];
let fail = false;
const reply = (body: unknown, status = 200) => ({ ok: status < 400, status, json: async () => body });

beforeEach(() => {
  posts = [];
  fail = false;
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const u = String(url);
    if (init?.method === "POST") {
      const body = JSON.parse(String(init.body));
      posts.push([u, body]);
      if (fail) return reply({}, 500);
      return reply({ id: body.variant === "normal" ? 1 : 77, ...body });
    }
    if (u.includes("/portfolio")) return reply({ items, summary: {} });
    return reply([
      { source: "tcgplayer", variant: "normal", market: 0.1 },
      { source: "tcgplayer", variant: "reverseHolofoil", market: 2.5 },
      { source: "cardmarket", variant: "holo", market: 9 },
    ]);
  }));
});

describe("PrintingCheck", () => {
  it("asks only about cards with a choice, saves the answer, and can undo it", async () => {
    items = [item(1, "Nymble"), item(2, "Lotad"), item(3, "Done", 1, false)];
    render(<PrintingCheck onDone={() => {}} />);
    expect(await screen.findByText("2 to go")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /holo.*9/ })).toBeNull();
    fireEvent.click(await screen.findByRole("button", { name: /Reverse holo.*2\.50/ }));
    expect(await screen.findByText("Which Lotad do you have?")).toBeTruthy();
    expect(posts).toEqual([["/api/collection/1/printing", { variant: "reverseHolofoil", quantity: 1 }]]);

    fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    expect(await screen.findByText("Which Nymble do you have?")).toBeTruthy();
    expect(posts[1]).toEqual(["/api/collection/77/printing", { variant: "normal", quantity: 1 }]);
  });

  it("splits copies that are not all the same", async () => {
    items = [item(1, "Nymble", 3)];
    render(<PrintingCheck onDone={() => {}} />);
    fireEvent.click(await screen.findByRole("button", { name: "They are not all the same" }));
    fireEvent.change(screen.getByLabelText("How many are reverse holo?"), { target: { value: "1" } });
    expect(screen.getByText("The other 2 are regular.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Every printing is checked")).toBeTruthy();
    expect(posts.map((p) => p[1])).toEqual([
      { variant: "reverseHolofoil", quantity: 1 },
      { variant: "normal", quantity: 2 },
    ]);
    expect(screen.getByText("Nymble: 1 reverse holo, 2 regular")).toBeTruthy();
  });

  it("skipping saves nothing, and a failed save keeps the question", async () => {
    items = [item(1, "Nymble"), item(2, "Lotad")];
    render(<PrintingCheck onDone={() => {}} />);
    fireEvent.click(await screen.findByRole("button", { name: "Not sure, skip" }));
    expect(await screen.findByText("Which Lotad do you have?")).toBeTruthy();
    expect(posts).toEqual([]);
    fail = true;
    fireEvent.click(await screen.findByRole("button", { name: /Regular/ }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("not saved"));
    expect(screen.getByText("Which Lotad do you have?")).toBeTruthy();
  });
});

describe("scanReason", () => {
  const c = (name: string, number: string) => ({ name, number });
  const why = (reason: string | null, candidates: object[] = []) =>
    scanReason({ reason, candidates } as unknown as RecognizeResponse);

  it("names the numbers to look for, and says nothing without a measured reason", () => {
    expect(why("lookalikes", [c("M Charizard-EX", "69"), c("M Charizard-EX", "108"), c("X", "1")])).toContain("69 or 108.");
    expect(why("lookalikes", [c("Pikachu", "35"), c("Pikachu", "58"), c("Pikachu", "58")])).toContain("set symbol");
    expect(why("unread", [c("Crustle", "183"), c("Dwebble", "12")])).toContain("matches Crustle");
    expect(why("blurry")).toContain("blurry");
    expect(why(null)).toBeNull();
  });
});
