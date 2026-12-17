import { useEffect, useRef } from "react";
import * as THREE from "three";

import { gsap } from "../animations/gsap";
import type { Hotspot } from "../lib/manifest";
import type { SplatViewer } from "../viewer/SplatViewer";

interface Props {
  viewer: SplatViewer;
  hotspots: Hotspot[];
  activeId: string | null;
  onOpen: (h: Hotspot) => void;
  onRemove: (id: string) => void;
}

/**
 * HTML pins pinned to 3D points. Every frame we project each hotspot to the
 * screen and write its position with gsap.quickSetter (no React re-render,
 * no tween allocation) — the GSAP-recommended path for per-frame updates.
 */
export function HotspotLayer({ viewer, hotspots, activeId, onOpen, onRemove }: Props) {
  const pinRefs = useRef(new Map<string, HTMLDivElement>());

  useEffect(() => {
    const items = hotspots
      .map((h) => {
        const el = pinRefs.current.get(h.id);
        if (!el) return null;
        return {
          el,
          local: new THREE.Vector3(...h.position),
          setX: gsap.quickSetter(el, "x", "px") as (v: number) => void,
          setY: gsap.quickSetter(el, "y", "px") as (v: number) => void,
          visible: true,
        };
      })
      .filter((x): x is NonNullable<typeof x> => x !== null);

    const world = new THREE.Vector3();
    const screen = { x: 0, y: 0, visible: false };
    return viewer.onFrame(() => {
      for (const item of items) {
        world.copy(item.local);
        viewer.root.localToWorld(world);
        viewer.project(world, screen);
        item.setX(screen.x);
        item.setY(screen.y);
        if (screen.visible !== item.visible) {
          item.visible = screen.visible;
          gsap.set(item.el, { autoAlpha: screen.visible ? 1 : 0 });
        }
      }
    });
  }, [viewer, hotspots]);

  return (
    <div className="hotspots">
      {hotspots.map((h) => {
        const active = h.id === activeId;
        return (
          <div
            key={h.id}
            className={`pin${active ? " is-active" : ""}`}
            ref={(el) => {
              if (el) pinRefs.current.set(h.id, el);
              else pinRefs.current.delete(h.id);
            }}
          >
            <button type="button" className="pin__dot" aria-label={`Go to ${h.label}`} aria-expanded={active} onClick={() => onOpen(h)} />
            {active && (
              <div className="pin__card">
                <p className="pin__label">{h.label}</p>
                {h.description && <p className="pin__desc">{h.description}</p>}
                <button type="button" className="pin__remove" onClick={() => onRemove(h.id)}>
                  Remove hotspot
                </button>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
