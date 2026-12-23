import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { PortfolioItem } from "../api/types";
import PrintingPicker from "../components/PrintingPicker";

const item = {
  id: 7, card_id: "sv9-19", card_name: "Nymble", variant: "normal", printing: "normal", quantity: 2,
} as PortfolioItem;
const price = (variant: string, market: number, source = "tcgplayer") => ({
  source, variant, market, low: null, mid: null, high: null, source_updated_at: "2026/10/15",
});

function stub(prices: object[], save: { ok: boolean; status: number; body: object } = { ok: true, status: 200, body: {} }) {
  const spy = vi.fn(async (_url: string, init?: RequestInit) =>
    init?.method === "POST"
      ? { ok: save.ok, status: save.status, json: async () => save.body }
      : { ok: true, status: 200, json: async () => prices },
  );
  vi.stubGlobal("fetch", spy);
  return () => spy.mock.calls.filter((c) => c[1]?.method === "POST").map((c) => JSON.parse(String(c[1]!.body)));
}
afterEach(() => vi.unstubAllGlobals());

const two = [price("normal", 0.05), price("reverseHolofoil", 0.21), price("aggregate", 0.03, "cardmarket")];

describe("PrintingPicker", () => {
  it("changes only as many copies as you say", async () => {
    const posts = stub(two);
    const onChanged = vi.fn(async () => undefined);
    render(<PrintingPicker item={item} onChanged={onChanged} />);
    const select = (await screen.findByLabelText("Printing")) as HTMLSelectElement;
    expect([...select.options].map((o) => o.textContent)).toEqual(["Regular, $0.05", "Reverse holo, $0.21"]);
    expect(screen.queryByText("Save printing")).toBeNull();
    fireEvent.change(select, { target: { value: "reverseHolofoil" } });
    fireEvent.change(screen.getByLabelText("How many"), { target: { value: "1" } });
    expect(posts()).toEqual([]);
    fireEvent.click(screen.getByText("Save printing"));
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
    expect(posts()).toEqual([{ variant: "reverseHolofoil", quantity: 1 }]);
  });

  it("does not ask when the card has one printing", async () => {
    stub([price("holofoil", 954.65)]);
    const { container } = render(
      <PrintingPicker item={{ ...item, printing: "holofoil" }} onChanged={async () => undefined} />,
    );
    await new Promise((r) => setTimeout(r, 20));
    expect(container.textContent).toBe("");
  });

  it("shows why a change was refused", async () => {
    stub(two, { ok: false, status: 409, body: { detail: "Make them match first." } });
    render(<PrintingPicker item={item} onChanged={async () => undefined} />);
    fireEvent.change(await screen.findByLabelText("Printing"), { target: { value: "reverseHolofoil" } });
    fireEvent.click(screen.getByText("Save printing"));
    expect(await screen.findByText("Make them match first.")).toBeDefined();
  });
});
