import { useRef } from "react";

import { gsap, motion, useGSAP } from "../animations/gsap";
import type { NavMode } from "../viewer/SplatViewer";
import { Icon } from "./Icon";

interface Props {
  mode: NavMode;
  onMode: (m: NavMode) => void;
  placing: boolean;
  onTogglePlacing: () => void;
  tourOpen: boolean;
  onToggleTour: () => void;
  statsOpen: boolean;
  onToggleStats: () => void;
  helpOpen: boolean;
  onToggleHelp: () => void;
  onHome: () => void;
}

const MODES: { id: NavMode; label: string; icon: "orbit" | "walk"; key: string }[] = [
  { id: "orbit", label: "Orbit", icon: "orbit", key: "1" },
  { id: "walk", label: "Walk", icon: "walk", key: "2" },
];

export function Toolbar(p: Props) {
  const root = useRef<HTMLDivElement>(null);

  // The amber thumb slides under the active mode (x + width from the button's box).
  useGSAP(
    () => {
      const active = root.current?.querySelector<HTMLElement>(`[data-mode="${p.mode}"]`);
      if (!active) return;
      gsap.to(".segmented__thumb", {
        x: active.offsetLeft,
        width: active.offsetWidth,
        duration: motion(0.35),
        ease: "power3.out",
        overwrite: true,
      });
    },
    { dependencies: [p.mode], scope: root },
  );

  return (
    <div className="toolbar" ref={root} role="toolbar" aria-label="Viewer controls">
      <div className="segmented" role="radiogroup" aria-label="Navigation mode">
        <span className="segmented__thumb" aria-hidden />
        {MODES.map((m) => (
          <button
            key={m.id}
            type="button"
            className="tool"
            role="radio"
            aria-checked={p.mode === m.id}
            data-mode={m.id}
            title={`${m.label} (${m.key})`}
            aria-label={m.label}
            onClick={() => p.onMode(m.id)}
          >
            <Icon name={m.icon} />
            <span className="tool__label--mode">{m.label}</span>
          </button>
        ))}
      </div>
      <span className="toolbar__sep" aria-hidden />
      <button type="button" className="tool" aria-pressed={p.placing} title="Add hotspot (H)" onClick={p.onTogglePlacing}>
        <Icon name="pin" />
        <span className="tool__label--optional">Add hotspot</span>
      </button>
      <button type="button" className="tool" aria-pressed={p.tourOpen} title="Guided tour (T)" onClick={p.onToggleTour}>
        <Icon name="tour" />
        <span className="tool__label--optional">Tour</span>
      </button>
      <button type="button" className="tool" title="Back to start view (R)" aria-label="Back to start view" onClick={p.onHome}>
        <Icon name="home" />
      </button>
      <button type="button" className="tool" aria-pressed={p.statsOpen} title="Stats (I)" aria-label="Show stats" onClick={p.onToggleStats}>
        <Icon name="stats" />
      </button>
      <button type="button" className="tool" aria-pressed={p.helpOpen} title="Controls (?)" aria-label="Show controls" onClick={p.onToggleHelp}>
        <Icon name="help" />
      </button>
    </div>
  );
}
