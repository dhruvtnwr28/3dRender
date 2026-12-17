import * as THREE from "three";

import type { CameraView, TourStop } from "../lib/manifest";
import type { SplatViewer } from "../viewer/SplatViewer";
import { gsap, motion } from "./gsap";

const active = new WeakMap<SplatViewer, gsap.core.Animation>();

interface SegmentOptions {
  duration?: number;
  ease?: string;
}

/**
 * One camera move as a GSAP tween. The start pose is captured when the tween
 * *starts* (not when it's built), so segments can be chained in a timeline
 * and each one departs from wherever the previous one ended.
 *
 * The camera travels on a gentle arc (lifted along world-up at the midpoint)
 * while the look-at target moves in a straight line; this reads as a camera
 * operator moving, rather than a straight-line zoom.
 */
export function cameraSegment(viewer: SplatViewer, view: CameraView, opts: SegmentOptions = {}): gsap.core.Tween {
  const from = { pos: new THREE.Vector3(), target: new THREE.Vector3(), fov: 60 };
  const to = { pos: viewer.toWorld(view.position), target: viewer.toWorld(view.target), fov: view.fov ?? viewer.camera.fov };
  const pos = new THREE.Vector3();
  const target = new THREE.Vector3();
  let lift = 0;
  const state = { t: 0 };

  const duration = opts.duration ?? autoDuration(viewer, to.pos);
  return gsap.fromTo(
    state,
    { t: 0 },
    {
      t: 1,
      duration: motion(duration),
      ease: opts.ease ?? "power3.inOut",
      immediateRender: false,
      onStart: () => {
        from.pos.copy(viewer.camera.position);
        from.target.copy(viewer.mode === "orbit" ? viewer.orbit.target : viewer.lookPoint());
        from.fov = viewer.camera.fov;
        lift = Math.min(from.pos.distanceTo(to.pos) * 0.12, viewer.radius * 0.25);
        viewer.setAnimating(true);
      },
      onUpdate: () => {
        const t = state.t;
        pos.lerpVectors(from.pos, to.pos, t);
        pos.y += Math.sin(Math.PI * t) * lift;
        target.lerpVectors(from.target, to.target, t);
        viewer.setWorldPose(pos, target, from.fov + (to.fov - from.fov) * t);
      },
      onComplete: () => viewer.setAnimating(false),
      onInterrupt: () => viewer.setAnimating(false),
    },
  );
}

function autoDuration(viewer: SplatViewer, dest: THREE.Vector3): number {
  const d = viewer.camera.position.distanceTo(dest) / Math.max(viewer.radius, 1e-6);
  return gsap.utils.clamp(0.8, 2.6, 0.9 + d * 0.45);
}

/** Smoothly fly the camera to a view. Cancels any flight already in progress. */
export function flyTo(viewer: SplatViewer, view: CameraView, opts: SegmentOptions = {}): gsap.core.Tween {
  active.get(viewer)?.kill();
  viewer.setAnimating(false);
  // With reduced motion, motion() makes the duration 0: the camera cuts instead of flying.
  const tween = cameraSegment(viewer, view, opts);
  active.set(viewer, tween);
  return tween;
}

export function stopCamera(viewer: SplatViewer): void {
  active.get(viewer)?.kill();
  active.delete(viewer);
  viewer.setAnimating(false);
}

/**
 * A guided tour is a timeline of camera segments, each followed by a hold.
 * `onStop(i)` fires on arrival at stop i (for captions / highlighting).
 */
export function buildTour(
  viewer: SplatViewer,
  stops: TourStop[],
  callbacks: { onStop?: (index: number) => void; onComplete?: () => void } = {},
): gsap.core.Timeline {
  active.get(viewer)?.kill();
  const tl = gsap.timeline({
    paused: true,
    onComplete: () => {
      viewer.setAnimating(false);
      callbacks.onComplete?.();
    },
    onInterrupt: () => viewer.setAnimating(false),
  });
  stops.forEach((stop, i) => {
    tl.add(cameraSegment(viewer, stop.view, { duration: stop.duration ?? 2.2, ease: "power2.inOut" }), `stop-${i}`);
    tl.call(() => {
      viewer.setAnimating(true); // keep controls locked while holding inside a tour
      callbacks.onStop?.(i);
    });
    tl.to({}, { duration: motion(stop.hold ?? 1.6) });
  });
  active.set(viewer, tl);
  return tl;
}
