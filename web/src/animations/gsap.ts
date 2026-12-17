/**
 * Single place where GSAP is configured. Import gsap/useGSAP from here so
 * plugin registration and defaults always happen first.
 *
 * Conventions (greensock/gsap-skills):
 *  - React components use useGSAP() with a `scope` ref; handlers created after
 *    mount are wrapped in contextSafe() so they're reverted on unmount.
 *  - Animate transforms and opacity (x, y, scale, autoAlpha), not layout props.
 *  - Per-frame updates (hotspot pins) use gsap.quickSetter / quickTo.
 *  - Camera moves are timelines, so tours are just timelines of camera moves.
 */
import { useGSAP } from "@gsap/react";
import gsap from "gsap";

gsap.registerPlugin(useGSAP);
gsap.defaults({ ease: "power2.out", duration: 0.45 });

export function prefersReducedMotion(): boolean {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/** Scale a duration to 0 for people who asked the OS for reduced motion. */
export function motion(seconds: number): number {
  return prefersReducedMotion() ? 0 : seconds;
}

export { gsap, useGSAP };
