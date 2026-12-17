import { gsap, motion } from "./gsap";

/** Slide a side panel in from the right (or up from the bottom on phones). */
export function panelIn(el: Element): gsap.core.Tween {
  const fromBottom = window.matchMedia("(max-width: 640px)").matches;
  return gsap.fromTo(
    el,
    { autoAlpha: 0, x: fromBottom ? 0 : 28, y: fromBottom ? 40 : 0 },
    { autoAlpha: 1, x: 0, y: 0, duration: motion(0.4), ease: "power3.out" },
  );
}

export function panelOut(el: Element, onComplete?: () => void): gsap.core.Tween {
  const fromBottom = window.matchMedia("(max-width: 640px)").matches;
  return gsap.to(el, {
    autoAlpha: 0,
    x: fromBottom ? 0 : 20,
    y: fromBottom ? 30 : 0,
    duration: motion(0.25),
    ease: "power2.in",
    onComplete,
  });
}

/** Small "it worked" nudge for a button after an action (copy, save). */
export function confirmPulse(el: Element): gsap.core.Timeline {
  return gsap
    .timeline()
    .to(el, { scale: 0.94, duration: motion(0.08), ease: "power1.out" })
    .to(el, { scale: 1, duration: motion(0.35), ease: "back.out(3)" });
}
