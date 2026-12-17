import { useRef } from "react";
import { Link } from "react-router-dom";

import { gsap, motion, useGSAP } from "../animations/gsap";
import { formatBytes } from "../lib/format";
import type { DownloadProgress } from "../lib/fetchWithProgress";

export type LoadPhase = "manifest" | "download" | "decode" | "ready" | "error";

interface Props {
  title: string;
  thumbnail: string | null;
  phase: LoadPhase;
  progress: DownloadProgress;
  error: string | null;
  credit?: string | undefined;
  onRetry: () => void;
  onExited: () => void;
}

/**
 * The "developing print": the scene's thumbnail starts as a blurred,
 * safelight-tinted latent image and sharpens into colour as bytes arrive.
 * Progress is real (bytes read from the response stream). It is one
 * orchestrated GSAP moment: quickTo drives progress, a timeline drives the exit.
 */
export function LoadingScreen({ title, thumbnail, phase, progress, error, credit, onRetry, onExited }: Props) {
  const root = useRef<HTMLDivElement>(null);
  const setters = useRef<{ developed: gsap.QuickToFunc; safelight: gsap.QuickToFunc; fill: gsap.QuickToFunc } | null>(null);

  const fraction = progress.total ? Math.min(1, progress.loaded / progress.total) : 0;
  // Downloading is ~90% of the wait; the last 10% is Spark decoding the file.
  const shown = phase === "decode" ? 0.92 : phase === "ready" ? 1 : fraction * 0.9;

  useGSAP(
    () => {
      setters.current = {
        developed: gsap.quickTo(".print__developed", "opacity", { duration: 0.6, ease: "power2.out" }),
        safelight: gsap.quickTo(".print__safelight", "opacity", { duration: 0.6, ease: "power2.out" }),
        fill: gsap.quickTo(".loader__fill", "scaleX", { duration: 0.4, ease: "power2.out" }),
      };
      gsap.from(".loader__inner", { autoAlpha: 0, y: 14, duration: motion(0.6), ease: "power3.out" });
    },
    { scope: root },
  );

  // Progress updates (many per second) go through quickTo, not new tweens.
  useGSAP(
    () => {
      const s = setters.current;
      if (!s || phase === "ready" || phase === "error") return;
      s.developed(shown * 0.85);
      s.safelight(0.9 - shown * 0.8);
      s.fill(shown);
    },
    { dependencies: [shown, phase], scope: root },
  );

  useGSAP(
    () => {
      if (phase !== "ready") return;
      gsap
        .timeline({ onComplete: onExited })
        .to(".print__developed", { opacity: 1, duration: motion(0.35) })
        .to(".print__safelight", { opacity: 0, duration: motion(0.35) }, "<")
        .to(".loader__fill", { scaleX: 1, duration: motion(0.35) }, "<")
        .to(".print", { scale: 1.04, duration: motion(0.7), ease: "power2.inOut" }, "+=0.1")
        .to(root.current, { autoAlpha: 0, duration: motion(0.6), ease: "power2.inOut" }, "<0.15");
    },
    { dependencies: [phase], scope: root },
  );

  const status =
    phase === "manifest"
      ? "Looking up the scene"
      : phase === "download"
        ? progress.total
          ? `Downloading ${formatBytes(progress.loaded)} of ${formatBytes(progress.total)}`
          : `Downloading ${formatBytes(progress.loaded)}`
        : phase === "decode"
          ? "Preparing splats for your GPU"
          : "Ready";

  return (
    <div className="loader" ref={root} role="status" aria-live="polite">
      <div className="loader__inner">
        <div className="print" aria-hidden>
          {thumbnail ? <img className="print__latent" src={thumbnail} alt="" /> : <div className="print__latent print__plate">{title}</div>}
          {thumbnail ? <img className="print__developed" src={thumbnail} alt="" /> : <div className="print__developed print__plate">{title}</div>}
          <div className="print__safelight" />
        </div>
        <h1 className="loader__title">{title}</h1>

        {phase === "error" ? (
          <div className="loader__error" role="alert">
            <p>{error}</p>
            <div className="loader__error-actions">
              <button type="button" className="btn btn--primary" onClick={onRetry}>
                Try again
              </button>
              <Link className="btn" to="/">
                Back to gallery
              </Link>
            </div>
          </div>
        ) : (
          <>
            <div className="loader__status">
              <span>{status}</span>
              <span className="loader__pct">{Math.round(shown * 100)}%</span>
            </div>
            <div className="loader__bar">
              <div className="loader__fill" />
            </div>
          </>
        )}
        {credit && <p className="loader__credit">{credit}</p>}
      </div>
    </div>
  );
}
