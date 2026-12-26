import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { useStack } from "../lib/useStack";

afterEach(() => vi.unstubAllGlobals());

it("leaves out a photo without a card only if the camera took it by itself", async () => {
  URL.createObjectURL = vi.fn(() => "blob:photo");
  const urls: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    urls.push(String(url));
    const body = String(url).includes("/recognize")
      ? { status: "not_found", card: null, candidates: [], confidence: 0, visual_margin: 0 }
      : { id: 1 };
    return { ok: true, status: 200, json: async () => body };
  }));
  const { result } = renderHook(() => useStack());
  act(() => result.current.shoot(new Blob(["x"]), true));
  await waitFor(() => expect(result.current.missed).toBe(true));
  expect(result.current.cards).toEqual([]);
  expect(urls.some((u) => u.includes("/scans"))).toBe(false);

  act(() => result.current.shoot(new Blob(["x"])));
  expect(result.current.missed).toBe(false);
  await waitFor(() => expect(result.current.cards[0]?.state).toBe("ask"));
});
