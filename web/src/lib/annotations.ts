/**
 * Hotspots and tours created in the browser.
 *
 * v0.1 has no backend: edits live in localStorage per scene, and "Copy JSON"
 * puts them on the clipboard so you can paste them into scenes.json to share
 * them with everyone. (A real store is a later-semester feature.)
 */
import type { CameraView, Hotspot, SceneEntry, TourStop } from "./manifest";

export interface Annotations {
  hotspots: Hotspot[];
  tour: TourStop[];
  startView: CameraView | null;
}

const key = (sceneId: string) => `splatscape:annotations:${sceneId}`;

export function loadAnnotations(scene: SceneEntry): Annotations {
  const fromManifest: Annotations = { hotspots: scene.hotspots ?? [], tour: scene.tour ?? [], startView: scene.camera ?? null };
  try {
    const raw = window.localStorage.getItem(key(scene.id));
    if (!raw) return fromManifest;
    const saved = JSON.parse(raw) as Partial<Annotations>;
    return {
      hotspots: saved.hotspots ?? fromManifest.hotspots,
      tour: saved.tour ?? fromManifest.tour,
      startView: saved.startView ?? fromManifest.startView,
    };
  } catch {
    return fromManifest; // storage disabled (private mode) or corrupt JSON
  }
}

export function saveAnnotations(sceneId: string, a: Annotations): void {
  try {
    window.localStorage.setItem(key(sceneId), JSON.stringify(a));
  } catch {
    /* storage full or disabled — edits still work for this session */
  }
}

export function clearAnnotations(sceneId: string): void {
  try {
    window.localStorage.removeItem(key(sceneId));
  } catch {
    /* ignore */
  }
}

/** The JSON fragment to paste into this scene's entry in scenes.json. */
export function annotationsAsManifestPatch(a: Annotations): string {
  return JSON.stringify({ camera: a.startView, hotspots: a.hotspots, tour: a.tour }, null, 2);
}

export function newId(prefix: string): string {
  return `${prefix}-${Math.random().toString(36).slice(2, 8)}`;
}
