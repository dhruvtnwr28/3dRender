/**
 * scenes.json — the contract between the Python pipeline and the viewer.
 * Mirror of pipeline/splatscape/manifest.py; bump MANIFEST_VERSION together.
 *
 * All 3D coordinates in `camera`, `hotspots` and `tour` are in the scene's
 * *local* space (before `transform` is applied), so fixing a scene's rotation
 * later doesn't break annotations.
 */

export const MANIFEST_VERSION = 1;

export type Vec3 = [number, number, number];

export type SplatFormat = "spz" | "ply" | "splat" | "ksplat" | "sog" | "rad";

export interface CameraView {
  position: Vec3;
  target: Vec3;
  fov?: number;
}

export interface Hotspot {
  id: string;
  label: string;
  description?: string;
  position: Vec3;
  /** Where the camera flies to when the hotspot is opened. */
  view: CameraView;
}

export interface TourStop {
  id: string;
  label?: string;
  view: CameraView;
  /** Seconds to fly here from the previous stop. */
  duration?: number;
  /** Seconds to linger before moving on. */
  hold?: number;
}

export interface SceneTransform {
  /** Euler XYZ, degrees. Nerfstudio exports are Z-up → [-90, 0, 0]. */
  rotation: Vec3;
  position: Vec3;
  scale: number;
}

export interface SceneEntry {
  id: string;
  title: string;
  description?: string;
  /** Relative to the site root (scenes/x/x.spz) or absolute https:// URL. */
  url: string;
  thumbnail?: string | null;
  format?: SplatFormat;
  sizeBytes?: number;
  gaussianCount?: number | null;
  createdAt?: string;
  transform?: SceneTransform;
  framing?: { center: Vec3; radius: number } | null;
  camera?: CameraView | null;
  hotspots?: Hotspot[];
  tour?: TourStop[];
  metrics?: { psnr?: number; ssim?: number; lpips?: number } | null;
  attribution?: string;
}

export interface Manifest {
  version: number;
  scenes: SceneEntry[];
}

export const DEFAULT_TRANSFORM: SceneTransform = { rotation: [0, 0, 0], position: [0, 0, 0], scale: 1 };

/** Resolve a manifest URL against the deployed base path (works under sub-paths too). */
export function resolveAssetUrl(url: string): string {
  if (/^(https?:)?\/\//.test(url) || url.startsWith("data:") || url.startsWith("blob:")) return url;
  const base = new URL(import.meta.env.BASE_URL, window.location.origin);
  return new URL(url.replace(/^\//, ""), base).toString();
}

export async function fetchManifest(signal?: AbortSignal): Promise<Manifest> {
  const res = await fetch(resolveAssetUrl("scenes/scenes.json"), { signal, cache: "no-cache" });
  if (!res.ok) throw new Error(`scenes.json returned ${res.status}`);
  const data = (await res.json()) as Partial<Manifest>;
  if (!Array.isArray(data.scenes)) throw new Error("scenes.json has no 'scenes' list");
  return { version: data.version ?? MANIFEST_VERSION, scenes: data.scenes };
}

export function guessFormat(entry: SceneEntry): SplatFormat {
  if (entry.format) return entry.format;
  const ext = entry.url.split("?")[0]?.split(".").pop()?.toLowerCase();
  return (["spz", "ply", "splat", "ksplat", "sog", "rad"] as const).find((f) => f === ext) ?? "spz";
}
