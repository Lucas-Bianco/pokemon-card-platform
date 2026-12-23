// Live camera advice. The limits come from the 115 saved scans, measured on the raw
// frame in a browser (2026-12-23). None of the 70 confident scans falls below either
// one; 7 of the 41 unsure scans (5 different photos) are under the sharpness limit and
// 2 of the 4 "no card found" scans under the light limit.
// Do not share them with the server's advice.py: that measures the straightened card,
// and its brightness limit would nag on 38 of the 70 good scans here. Do not tune them
// from Python either: a browser shrinks pictures softer and reads about 15% lower.
export const MIN_BRIGHTNESS = 75;
export const MIN_SHARPNESS = 50;
/** Sharpness depends on size, so every frame is measured at this width. */
export const MEASURE_WIDTH = 600;

export type FrameProblem = "dark" | "blurry" | null;

export interface FrameQuality {
  brightness: number;
  sharpness: number;
}

/** Light and sharpness of the middle 80% of an RGBA frame, which is mostly card. */
export function measureFrame(rgba: ArrayLike<number>, width: number, height: number): FrameQuality {
  const gray = new Float32Array(width * height);
  for (let i = 0, p = 0; i < gray.length; i++, p += 4) {
    gray[i] = 0.299 * rgba[p] + 0.587 * rgba[p + 1] + 0.114 * rgba[p + 2];
  }
  const x0 = Math.max(1, Math.round(width * 0.1));
  const y0 = Math.max(1, Math.round(height * 0.1));
  let n = 0;
  let light = 0;
  let sum = 0;
  let squares = 0;
  for (let y = y0; y < height - y0; y++) {
    for (let x = x0; x < width - x0; x++) {
      const i = y * width + x;
      const edge = gray[i - 1] + gray[i + 1] + gray[i - width] + gray[i + width] - 4 * gray[i];
      light += gray[i];
      sum += edge;
      squares += edge * edge;
      n++;
    }
  }
  if (n === 0) return { brightness: 0, sharpness: 0 };
  const mean = sum / n;
  return { brightness: light / n, sharpness: squares / n - mean * mean };
}

export function frameProblem({ brightness, sharpness }: FrameQuality): FrameProblem {
  if (brightness < MIN_BRIGHTNESS) return "dark";
  if (sharpness < MIN_SHARPNESS) return "blurry";
  return null;
}
