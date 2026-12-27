import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import SorterMachine from "../components/SorterMachine";
import type { MachineStatus } from "../api/sorter";

const bin = (number: number, pile: number | null, name: string | null, count = 0, full = false) => ({
  number, pile, pile_name: name, count, holds: 600, full, there: true, ask: false,
});
const status = (over: Partial<MachineStatus> = {}): MachineStatus => ({
  state: "running", reason: "", pausing: false, run: { id: 4, name: "By type", kind: "raw" },
  cards: 1310, check_me: 9, per_hour: 3204,
  bins: [bin(0, 0, "Check me", 9), bin(1, 1, "Grass", 600, true), bin(2, 2, "Fire", 41), bin(3, 3, "Water"), bin(12, 1, "Grass", 660)],
  ...over,
});

function serve(machine: MachineStatus | null, pause = 204) {
  const fetch = vi.fn(async (url: string) =>
    url.endsWith("/pause") ? new Response(null, { status: pause }) : new Response(JSON.stringify(machine), { status: 200 }));
  vi.stubGlobal("fetch", fetch);
  return fetch;
}
afterEach(() => vi.unstubAllGlobals());
const show = async () => { await act(async () => void render(<SorterMachine />)); };

test("shows nothing without a machine", async () => {
  serve(null);
  const { container } = render(<SorterMachine />);
  await act(async () => {});
  expect(container.textContent).toBe("");
});

test("adds up a pile that is in two bins and leaves empty ones out", async () => {
  serve(status());
  await show();
  expect(screen.getByText("Sorting")).toBeTruthy();
  const grass = screen.getByText("Grass").closest("li")!;
  expect(grass.textContent).toBe("Grass1,260Bin 1 (full), 12");
  expect(screen.queryByText("Water")).toBeNull();
});

test("pauses, and says to start it again at the machine", async () => {
  const fetch = serve(status());
  await show();
  await act(async () => void fireEvent.click(screen.getByText("Pause the machine")));
  expect(fetch).toHaveBeenCalledWith("/api/sorter/machine/pause", { method: "POST" });
  expect(screen.getByText("Pausing…")).toBeTruthy();
});

test("a paused machine shows why, and has no start button", async () => {
  serve(status({ state: "paused", reason: "No bin left for Fire. Empty a bin, put it back, then press Resume." }));
  await show();
  expect(screen.getByText("Needs you")).toBeTruthy();
  expect(screen.getByText(/No bin left for Fire/)).toBeTruthy();
  expect(screen.queryByRole("button")).toBeNull();
});

test("says so when the pause did not arrive", async () => {
  serve(status(), 409);
  await show();
  await act(async () => void fireEvent.click(screen.getByText("Pause the machine")));
  expect(screen.getByRole("alert").textContent).toContain("Use the buttons on the machine");
});
