import { useCallback, useEffect, useRef, useState } from "react";
import type { ChangeEvent } from "react";

import { guideCropRect } from "../lib/cameraCrop";
import type { CropRect } from "../lib/cameraCrop";
import { MEASURE_WIDTH, frameProblem, measureFrame } from "../lib/frameQuality";
import type { FrameProblem, FrameQuality } from "../lib/frameQuality";
import { LOOK_EVERY_MS, LOOK_HEIGHT, LOOK_WIDTH, glance, newCardWatch } from "../lib/newCard";

interface Props {
  /** `byItself`: the camera took this one without a tap. */
  onCapture: (image: Blob, byItself: boolean) => void;
  busy: boolean;
  /** Take a photo whenever a new card lies still. */
  auto?: boolean;
}

// A real card is 2.5 x 3.5in. The guide matches that ratio so a card lined up inside
// it arrives at the server already close to the shape rectification expects.
const CARD_ASPECT = 2.5 / 3.5;

const CHECK_EVERY_MS = 400;
// One tap takes a few frames and keeps the sharpest: the tap itself shakes the phone.
const BURST_FRAMES = 4;
const BURST_GAP_MS = 70;

const HINTS = {
  dark: "Too dark. Move to better light.",
  blurry: "Blurry. Hold still, or move back a little.",
};

/** The part of the video inside the on-screen guide, or the whole frame when the
 *  layout cannot be measured. */
function guideArea(video: HTMLVideoElement, frame: HTMLElement | null, guide: HTMLElement | null): CropRect {
  const whole = { sx: 0, sy: 0, sw: video.videoWidth, sh: video.videoHeight };
  if (!frame || !guide) return whole;
  const frameRect = frame.getBoundingClientRect();
  const guideRect = guide.getBoundingClientRect();
  if (frameRect.width <= 0 || guideRect.width <= 0) return whole;
  const crop = guideCropRect(
    { width: frameRect.width, height: frameRect.height },
    {
      left: guideRect.left - frameRect.left,
      top: guideRect.top - frameRect.top,
      width: guideRect.width,
      height: guideRect.height,
    },
    video.videoWidth,
    video.videoHeight,
  );
  return crop.sw > 0 && crop.sh > 0 ? crop : whole;
}

function draw(video: HTMLVideoElement, area: CropRect): HTMLCanvasElement | null {
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(area.sw);
  canvas.height = Math.round(area.sh);
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  ctx.drawImage(video, area.sx, area.sy, area.sw, area.sh, 0, 0, canvas.width, canvas.height);
  return canvas;
}

/** Null when the browser will not hand over the pixels; a scan must still work then. */
function quality(source: CanvasImageSource, area: CropRect, scratch: HTMLCanvasElement): FrameQuality | null {
  const width = MEASURE_WIDTH;
  const height = Math.round((width * area.sh) / area.sw);
  if (scratch.width !== width) scratch.width = width;
  if (scratch.height !== height) scratch.height = height;
  const ctx = scratch.getContext("2d", { willReadFrequently: true });
  if (!ctx) return null;
  try {
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(source, area.sx, area.sy, area.sw, area.sh, 0, 0, width, height);
    return measureFrame(ctx.getImageData(0, 0, width, height).data, width, height);
  } catch {
    return null;
  }
}

function glanceAt(video: HTMLVideoElement, area: CropRect, small: HTMLCanvasElement): Float32Array | null {
  if (small.width !== LOOK_WIDTH) small.width = LOOK_WIDTH;
  if (small.height !== LOOK_HEIGHT) small.height = LOOK_HEIGHT;
  const ctx = small.getContext("2d", { willReadFrequently: true });
  if (!ctx) return null;
  try {
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(video, area.sx, area.sy, area.sw, area.sh, 0, 0, LOOK_WIDTH, LOOK_HEIGHT);
    return glance(ctx.getImageData(0, 0, LOOK_WIDTH, LOOK_HEIGHT).data);
  } catch {
    return null;
  }
}

export default function CameraCapture({ onCapture, busy, auto = false }: Props) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const frameRef = useRef<HTMLDivElement>(null);
  const guideRef = useRef<HTMLDivElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const flashTimer = useRef<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  // Camera-ready gate: the shutter stays disabled and a "warming up" state is
  // shown until the video element has loaded metadata (videoWidth > 0). Without
  // this, tapping the shutter before the feed produced its first frame silently
  // no-ops because capture() bailed on the zero-dimension guard.
  const [ready, setReady] = useState(false);
  const [flash, setFlash] = useState(false);
  const [taking, setTaking] = useState(false);
  const [problem, setProblem] = useState<FrameProblem>(null);
  const scratchRef = useRef<HTMLCanvasElement | null>(null);
  const smallRef = useRef<HTMLCanvasElement | null>(null);
  const watchRef = useRef(newCardWatch());
  const goneRef = useRef(false);

  useEffect(() => {
    let cancelled = false;
    goneRef.current = false;

    async function start() {
      if (!navigator.mediaDevices?.getUserMedia) {
        // The overwhelmingly common cause is a non-secure context: getUserMedia is
        // simply absent over plain HTTP. Say so, rather than "camera unavailable".
        setError(
          window.isSecureContext
            ? "This browser has no camera API."
            : "Camera needs HTTPS. Open the https:// address, not http://.",
        );
        return;
      }
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: "environment", width: { ideal: 1920 } },
          audio: false,
        });
        if (cancelled) {
          stream.getTracks().forEach((track) => track.stop());
          return;
        }
        streamRef.current = stream;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not open the camera.");
      }
    }

    void start();
    return () => {
      cancelled = true;
      goneRef.current = true;
      if (flashTimer.current !== null) window.clearTimeout(flashTimer.current);
      streamRef.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  const scratch = () => (scratchRef.current ??= document.createElement("canvas"));

  // Say what is wrong while it can still be fixed. The same reading twice in a row is
  // needed before the hint changes, so it does not flicker while the phone settles.
  // It never blocks the shutter: the limits are a guide, not a rule.
  useEffect(() => {
    if (!ready || busy || taking) return;
    let last: FrameProblem | undefined;
    const timer = window.setInterval(() => {
      const video = videoRef.current;
      if (!video?.videoWidth || document.hidden) return;
      const area = guideArea(video, frameRef.current, guideRef.current);
      const seen = quality(video, area, scratch());
      const now = seen && frameProblem(seen);
      if (now === last) setProblem(now);
      last = now;
    }, CHECK_EVERY_MS);
    return () => window.clearInterval(timer);
  }, [ready, busy, taking]);

  // Capture flash — a brief white fade over the frame so the user gets the
  // shutter feedback they expect from a native camera app.
  const showFlash = useCallback(() => {
    setFlash(true);
    if (flashTimer.current !== null) window.clearTimeout(flashTimer.current);
    flashTimer.current = window.setTimeout(() => setFlash(false), 180);
  }, []);

  const send = useCallback(
    (canvas: HTMLCanvasElement, byItself: boolean) => {
      canvas.toBlob(
        (blob) => {
          setTaking(false);
          if (blob && !goneRef.current) onCapture(blob, byItself);
        },
        "image/jpeg",
        0.92,
      );
    },
    [onCapture],
  );

  useEffect(() => {
    if (!auto) watchRef.current = newCardWatch();
  }, [auto]);

  // On a stand nobody touches the phone, so it would switch its screen off.
  useEffect(() => {
    if (!auto) return;
    let lock: WakeLockSentinel | null = null;
    let over = false;
    const hold = () => {
      if (document.hidden) return;
      navigator.wakeLock
        ?.request("screen")
        .then((got) => (over ? void got.release() : void (lock = got)))
        .catch(() => undefined);
    };
    hold();
    document.addEventListener("visibilitychange", hold);
    return () => {
      over = true;
      document.removeEventListener("visibilitychange", hold);
      void lock?.release();
    };
  }, [auto]);

  // Nothing is shaking the phone here, so one good frame will do.
  useEffect(() => {
    if (!auto || !ready || busy || taking) return;
    const timer = window.setInterval(() => {
      const video = videoRef.current;
      if (!video?.videoWidth || document.hidden) return;
      const area = guideArea(video, frameRef.current, guideRef.current);
      const seen = glanceAt(video, area, (smallRef.current ??= document.createElement("canvas")));
      if (!seen || !watchRef.current.look(seen)) return;
      const canvas = draw(video, area);
      if (!canvas) return;
      const good = quality(canvas, { sx: 0, sy: 0, sw: canvas.width, sh: canvas.height }, scratch());
      if (!good || frameProblem(good)) return;
      watchRef.current.took();
      setTaking(true);
      showFlash();
      send(canvas, true);
    }, LOOK_EVERY_MS);
    return () => window.clearInterval(timer);
  }, [auto, ready, busy, taking, send, showFlash]);

  const capture = useCallback(async () => {
    const video = videoRef.current;
    if (!video || !video.videoWidth || !video.videoHeight) return;
    // Only the guide area is sent: the card the user lined up.
    const area = guideArea(video, frameRef.current, guideRef.current);
    let canvas = draw(video, area);
    if (!canvas) return;

    // A tap counts as the photo of this card, so the camera does not take it again.
    watchRef.current.took();
    showFlash();
    setTaking(true);
    const whole = { sx: 0, sy: 0, sw: canvas.width, sh: canvas.height };
    let best = quality(canvas, whole, scratch())?.sharpness;
    // With no reading there is nothing to compare, so the first frame is used.
    for (let i = 1; best !== undefined && i < BURST_FRAMES; i++) {
      await new Promise((done) => window.setTimeout(done, BURST_GAP_MS));
      if (goneRef.current) return;
      const next = draw(video, area);
      const sharpness = next ? quality(next, whole, scratch())?.sharpness : undefined;
      if (next && sharpness !== undefined && sharpness > best) {
        canvas = next;
        best = sharpness;
      }
    }

    send(canvas, false);
  }, [send, showFlash]);

  const pickFile = useCallback(
    (event: ChangeEvent<HTMLInputElement>) => {
      const file = event.target.files?.[0];
      if (file) onCapture(file, false);
    },
    [onCapture],
  );

  if (error) {
    return (
      <div className="camera-error">
        <p>{error}</p>
        <p className="hint">You can use a photo of the card instead.</p>
        <label className="file-button">
          {busy ? "Scanning…" : "Choose a photo"}
          <input type="file" accept="image/*" onChange={pickFile} disabled={busy} />
        </label>
      </div>
    );
  }

  const warming = !ready;

  return (
    <div className="camera">
      <div className="camera-frame" ref={frameRef}>
        <video
          ref={videoRef}
          autoPlay
          playsInline
          muted
          onLoadedMetadata={() => setReady(true)}
        />
        <div
          className="guide"
          ref={guideRef}
          style={{ aspectRatio: String(CARD_ASPECT) }}
        />
        <div className="guide-corners" aria-hidden="true" />
        <p className={`guide-hint${problem ? " is-warning" : ""}`} aria-live="polite">
          {problem
            ? HINTS[problem]
            : auto
              ? "Lay down a card and hold still."
              : "Fill the frame. A dark background works best."}
        </p>
        {warming && (
          <div className="camera-warming" aria-live="polite">
            <span className="warming-dot" />
            <span>Warming up camera…</span>
          </div>
        )}
        <div className={`camera-flash${flash ? " is-on" : ""}`} aria-hidden="true" />
      </div>
      <button
        className="shutter"
        onClick={() => void capture()}
        disabled={busy || taking || warming}
        aria-busy={busy || taking}
      >
        {warming ? "Warming up…" : busy || taking ? "Scanning…" : "Scan card"}
      </button>
    </div>
  );
}