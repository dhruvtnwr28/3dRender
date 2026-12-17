import { useRef } from "react";

import { gsap, motion, useGSAP } from "../animations/gsap";

/** One-line status message. Change `message` (with a new `stamp`) to show it again. */
export function Toast({ message, stamp }: { message: string | null; stamp: number }) {
  const root = useRef<HTMLDivElement>(null);

  useGSAP(
    () => {
      if (!message) return;
      gsap
        .timeline()
        .fromTo(root.current, { autoAlpha: 0, y: 10 }, { autoAlpha: 1, y: 0, duration: motion(0.3), ease: "power3.out" })
        .to(root.current, { autoAlpha: 0, y: 6, duration: motion(0.3), ease: "power2.in" }, "+=2.6");
    },
    { dependencies: [message, stamp], scope: root, revertOnUpdate: true },
  );

  return (
    <div ref={root} className="toast" role="status" aria-live="polite">
      {message}
    </div>
  );
}
