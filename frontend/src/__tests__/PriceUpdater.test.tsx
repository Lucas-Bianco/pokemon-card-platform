import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import PriceUpdater from "../components/PriceUpdater";

const idle = { running: false, total: 0, done: 0, updated: 0, failed: 0 };

function stub(...answers: object[]) {
  const spy = vi.fn(async (_url: string, _init?: RequestInit) => ({
    ok: true,
    status: 200,
    json: async () => (answers.length > 1 ? answers.shift() : answers[0]),
  }));
  vi.stubGlobal("fetch", spy);
  return spy;
}
const tick = (ms: number) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)));

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("PriceUpdater", () => {
  it("shows progress, then what changed, and reloads the cards once", async () => {
    vi.useFakeTimers();
    const spy = stub(
      idle,
      { ...idle, running: true },
      { ...idle, running: true, total: 43, done: 5 },
      { ...idle, total: 43, done: 43, updated: 12, failed: 2 },
    );
    const onUpdated = vi.fn(async () => undefined);
    render(<PriceUpdater onUpdated={onUpdated} />);
    await tick(0);
    expect(spy.mock.calls.some((c) => c[1]?.method === "POST")).toBe(false);
    fireEvent.click(screen.getByText("Update prices"));
    await tick(0);
    await tick(3000);
    expect(screen.getByRole("status").textContent).toContain("5 of 43 checked");
    expect((screen.getByRole("button") as HTMLButtonElement).disabled).toBe(true);
    await tick(3000);
    expect(screen.getByRole("status").textContent).toBe(
      "12 of 43 cards got new prices. 2 could not be checked, so try again later.",
    );
    await tick(9000);
    expect(onUpdated).toHaveBeenCalledTimes(1);
  });

  it("picks up an update that was already running", async () => {
    vi.useFakeTimers();
    stub({ ...idle, running: true, total: 43, done: 20 });
    render(<PriceUpdater onUpdated={async () => undefined} />);
    await tick(0);
    expect(screen.getByRole("status").textContent).toContain("20 of 43 checked");
  });

  it("does not call an unreachable source 'nothing newer'", async () => {
    vi.useFakeTimers();
    stub(idle, { ...idle, running: true }, { ...idle, total: 3, done: 3, failed: 3 });
    render(<PriceUpdater onUpdated={async () => undefined} />);
    await tick(0);
    fireEvent.click(screen.getByText("Update prices"));
    await tick(0);
    await tick(3000);
    expect(screen.getByRole("status").textContent).toMatch(/did not answer/);
  });
});
