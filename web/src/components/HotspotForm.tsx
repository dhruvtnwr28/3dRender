import { useRef, useState } from "react";

import { gsap, motion, useGSAP } from "../animations/gsap";

interface Props {
  x: number;
  y: number;
  onSave: (label: string, description: string) => void;
  onCancel: () => void;
}

/** Small popover where a new hotspot gets its name. */
export function HotspotForm({ x, y, onSave, onCancel }: Props) {
  const root = useRef<HTMLFormElement>(null);
  const [label, setLabel] = useState("");
  const [description, setDescription] = useState("");

  useGSAP(
    () => {
      gsap.from(root.current, { autoAlpha: 0, scale: 0.94, transformOrigin: "0% 0%", duration: motion(0.25), ease: "power3.out" });
      root.current?.querySelector("input")?.focus();
    },
    { scope: root },
  );

  // Keep the popover on screen.
  const left = Math.min(Math.max(12, x + 14), window.innerWidth - 272);
  const top = Math.min(Math.max(12, y + 14), window.innerHeight - 220);

  return (
    <form
      ref={root}
      className="hotspot-form"
      style={{ left, top }}
      onSubmit={(e) => {
        e.preventDefault();
        if (label.trim()) onSave(label.trim(), description.trim());
      }}
      onKeyDown={(e) => e.key === "Escape" && onCancel()}
    >
      <label htmlFor="hotspot-label">Hotspot name</label>
      <input id="hotspot-label" className="field" value={label} maxLength={60} onChange={(e) => setLabel(e.target.value)} placeholder="e.g. Workbench" />
      <input
        aria-label="Description (optional)"
        className="field"
        value={description}
        maxLength={200}
        onChange={(e) => setDescription(e.target.value)}
        placeholder="Description (optional)"
      />
      <div className="hotspot-form__row">
        <button type="button" className="btn btn--quiet" onClick={onCancel}>
          Cancel
        </button>
        <button type="submit" className="btn btn--primary" disabled={!label.trim()}>
          Save hotspot
        </button>
      </div>
    </form>
  );
}
