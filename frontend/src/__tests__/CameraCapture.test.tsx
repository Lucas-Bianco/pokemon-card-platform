import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import CameraCapture from "../components/CameraCapture";
import { frameProblem, measureFrame } from "../lib/frameQuality";

// jsdom has no camera or canvas, so each frame is a flat grey with stripes: `light`
// sets how bright it is and `contrast` how sharp the edges are.
let frames: { light: number; contrast: number }[];
let sent: number[];
let drawn: number;
let readable: boolean;

function pixels(w: number, h: number, { light, contrast }: { light: number; contrast: number }) {
  const data = new Uint8ClampedArray(w * h * 4);
  for (let i = 0; i < w * h; i++) {
    data.fill(light + (i % 2 ? contrast : -contrast), i * 4, i * 4 + 4);
  }
  return data;
}

const nextFrame = () => frames[Math.min(drawn++, frames.length - 1)];

beforeEach(() => {
  vi.useFakeTimers();
  sent = [];
  drawn = 0;
  readable = true;
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value: { getUserMedia: vi.fn().mockResolvedValue({ getTracks: () => [] }) },
  });
  vi.spyOn(HTMLVideoElement.prototype, "videoWidth", "get").mockReturnValue(60);
  vi.spyOn(HTMLVideoElement.prototype, "videoHeight", "get").mockReturnValue(84);
  const held = new WeakMap<object, { light: number; contrast: number }>();
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(function (this: HTMLCanvasElement) {
    return {
      drawImage: (source: object) => held.set(this, held.get(source) ?? nextFrame()),
      getImageData: (_x: number, _y: number, w: number, h: number) => {
        if (!readable) throw new Error("blocked");
        return { data: pixels(w, h, held.get(this)!) };
      },
    } as unknown as CanvasRenderingContext2D;
  } as never);
  vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation(function (this: HTMLCanvasElement, cb) {
    sent.push(held.get(this)!.contrast);
    cb(new Blob(["x"]));
  });
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

async function open(onCapture = vi.fn()) {
  const view = render(<CameraCapture onCapture={onCapture} busy={false} />);
  await act(async () => {});
  fireEvent.loadedMetadata(view.container.querySelector("video")!);
  return { ...view, onCapture };
}

const shutter = () => screen.getByRole("button") as HTMLButtonElement;
const wait = (ms: number) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)));

it("measures light and sharpness, and light is judged first", () => {
  const flat = measureFrame(pixels(40, 40, { light: 100, contrast: 0 }), 40, 40);
  expect(flat.brightness).toBeCloseTo(100);
  expect(flat.sharpness).toBeCloseTo(0);
  expect(frameProblem(flat)).toBe("blurry");
  expect(frameProblem({ brightness: 74, sharpness: 0 })).toBe("dark");
  expect(frameProblem({ brightness: 75, sharpness: 50 })).toBeNull();
});

it("says a frame is dark or blurry before the photo is taken, and leaves the shutter on", async () => {
  frames = [{ light: 40, contrast: 20 }];
  await open();
  screen.getByText(/fill the frame/i);
  await wait(400);
  expect(screen.queryByText(/too dark/i)).toBeNull(); // one reading is not enough
  await wait(400);
  screen.getByText(/too dark/i);
  expect(shutter().disabled).toBe(false);

  frames = [{ light: 120, contrast: 0 }];
  await wait(800);
  screen.getByText(/blurry/i);

  frames = [{ light: 120, contrast: 20 }];
  await wait(800);
  screen.getByText(/fill the frame/i);
});

it("sends the sharpest frame of one tap, once", async () => {
  frames = [5, 9, 30, 12].map((contrast) => ({ light: 120, contrast }));
  const { onCapture } = await open();
  fireEvent.click(screen.getByRole("button", { name: "Scan card" }));
  expect(shutter().textContent).toBe("Scanning…");
  expect(shutter().disabled).toBe(true);
  await wait(300);
  expect(sent).toEqual([30]);
  expect(onCapture).toHaveBeenCalledTimes(1);
  expect(shutter().disabled).toBe(false);
});

it("still scans when the pixels cannot be read", async () => {
  frames = [{ light: 120, contrast: 7 }];
  const { onCapture } = await open();
  readable = false;
  fireEvent.click(screen.getByRole("button", { name: "Scan card" }));
  await wait(10);
  expect(onCapture).toHaveBeenCalledTimes(1);
});

it("sends nothing when the camera is closed during the burst", async () => {
  frames = [{ light: 120, contrast: 20 }];
  const { onCapture, unmount } = await open();
  fireEvent.click(screen.getByRole("button", { name: "Scan card" }));
  unmount();
  await wait(500);
  expect(onCapture).not.toHaveBeenCalled();
});

it("takes a photo by itself once a new card lies still, and not again until it changes", async () => {
  // Every look draws a frame; so does each photo. `light` flips cell by cell with contrast.
  frames = [{ light: 120, contrast: 20 }];
  const onCapture = vi.fn();
  const view = render(<CameraCapture onCapture={onCapture} busy={false} auto />);
  await act(async () => {});
  fireEvent.loadedMetadata(view.container.querySelector("video")!);
  await wait(300);
  expect(onCapture).not.toHaveBeenCalled(); // two looks only prove one still moment
  await wait(200);
  expect(onCapture).toHaveBeenCalledTimes(1);
  expect(onCapture.mock.calls[0][1]).toBe(true);
  await wait(3000);
  expect(onCapture).toHaveBeenCalledTimes(1); // same card, resting

  frames = [{ light: 120, contrast: 60 }];
  await wait(1000);
  expect(onCapture).toHaveBeenCalledTimes(2);

  frames = [{ light: 30, contrast: 20 }]; // a new card, but too dark to read
  await wait(2000);
  expect(onCapture).toHaveBeenCalledTimes(2);
});

it("does not take photos by itself unless asked to", async () => {
  frames = [{ light: 120, contrast: 20 }];
  const { onCapture } = await open();
  await wait(3000);
  expect(onCapture).not.toHaveBeenCalled();
});
