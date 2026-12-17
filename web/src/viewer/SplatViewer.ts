import { SparkRenderer, SplatMesh } from "@sparkjsdev/spark";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

import type { CameraView, SceneEntry, SceneTransform, Vec3 } from "../lib/manifest";
import { DEFAULT_TRANSFORM, guessFormat } from "../lib/manifest";
import { WalkControls } from "./WalkControls";

export type NavMode = "orbit" | "walk";

export interface ViewerStats {
  fps: number;
  pixelRatio: number;
  splats: number;
}

type FrameListener = (dt: number) => void;

const BACKGROUND = 0x120e0c;

/**
 * Framework-agnostic core: owns the WebGL renderer, Three.js scene, camera,
 * Spark splat renderer and both navigation modes. React components talk to
 * it through this small API, so the UI can change without touching rendering
 * (and research features — e.g. a compressed-format loader or SAM-based
 * selection — can hook in here without touching React).
 *
 * Coordinate spaces: `root` holds the splat and carries the per-scene
 * transform from scenes.json. Annotations are stored in root-local space;
 * use toWorld()/toLocal() to convert.
 */
export class SplatViewer {
  readonly renderer: THREE.WebGLRenderer;
  readonly scene = new THREE.Scene();
  readonly camera = new THREE.PerspectiveCamera(60, 1, 0.01, 1000);
  readonly root = new THREE.Group();
  readonly orbit: OrbitControls;
  readonly walk: WalkControls;
  readonly spark: SparkRenderer;

  mesh: SplatMesh | null = null;
  mode: NavMode = "orbit";
  private homeFraming: { center: Vec3; radius: number } = { center: [0, 0, 0], radius: 1 };
  /** Characteristic scene size in world units (drives speeds and clip planes). */
  radius = 1;
  /** True while a GSAP camera animation owns the camera. */
  animating = false;

  readonly stats: ViewerStats = { fps: 0, pixelRatio: 1, splats: 0 };

  private readonly container: HTMLElement;
  private readonly listeners = new Set<FrameListener>();
  private readonly resizeObserver: ResizeObserver;
  private readonly timer = new THREE.Clock();
  private readonly raycaster = new THREE.Raycaster();
  private fpsFrames = 0;
  private fpsTime = 0;
  private lastDprChange = 0;
  private readonly maxPixelRatio: number;
  private readonly minPixelRatio = 0.6;
  private disposed = false;

  constructor(container: HTMLElement) {
    if (!supportsWebGL2()) {
      throw new Error("This browser doesn't support WebGL 2, which is needed to render splats. Try a recent Chrome, Edge, Firefox or Safari.");
    }
    this.container = container;
    // Splats are alpha-blended soft ellipses; MSAA adds cost and no quality.
    this.renderer = new THREE.WebGLRenderer({ antialias: false, powerPreference: "high-performance" });
    const mobile = window.matchMedia("(pointer: coarse)").matches;
    this.maxPixelRatio = Math.min(window.devicePixelRatio || 1, mobile ? 1.5 : 2);
    this.stats.pixelRatio = Math.min(this.maxPixelRatio, mobile ? 1.25 : this.maxPixelRatio);
    this.renderer.setPixelRatio(this.stats.pixelRatio);
    this.renderer.setClearColor(BACKGROUND, 1);
    this.renderer.domElement.className = "viewer-canvas";
    this.renderer.domElement.setAttribute("tabindex", "0");
    this.renderer.domElement.setAttribute("aria-label", "3D scene. Drag to look around.");
    container.appendChild(this.renderer.domElement);

    this.spark = new SparkRenderer({ renderer: this.renderer });
    this.scene.add(this.spark);
    this.scene.add(this.root);
    this.scene.background = new THREE.Color(BACKGROUND);

    this.orbit = new OrbitControls(this.camera, this.renderer.domElement);
    this.orbit.enableDamping = true;
    this.orbit.dampingFactor = 0.08;
    this.orbit.screenSpacePanning = true;
    this.walk = new WalkControls(this.camera, this.renderer.domElement);

    this.resizeObserver = new ResizeObserver(() => this.resize());
    this.resizeObserver.observe(container);
    this.resize();
    this.renderer.setAnimationLoop(this.tick);
  }

  // ---- loading -------------------------------------------------------- //

  async load(entry: SceneEntry, bytes: Uint8Array): Promise<void> {
    this.clearScene();
    const mesh = new SplatMesh({ fileBytes: bytes, fileName: `scene.${guessFormat(entry)}` });
    this.root.add(mesh);
    this.mesh = mesh;
    await mesh.initialized;
    if (this.disposed) return;
    this.applyTransform(entry.transform ?? DEFAULT_TRANSFORM);
    this.stats.splats = mesh.numSplats;

    const { center, radius } = this.framing(entry);
    this.radius = radius * (entry.transform?.scale ?? 1);
    this.camera.near = Math.max(this.radius * 0.002, 0.001);
    this.camera.far = this.radius * 400;
    this.camera.updateProjectionMatrix();
    this.walk.speed = this.radius * 0.5;
    this.orbit.minDistance = this.radius * 0.02;
    this.orbit.maxDistance = this.radius * 20;
    this.homeFraming = { center, radius };
  }

  /**
   * Pull a view back on narrow (portrait) screens. Views are authored on
   * landscape monitors; with the same vertical FOV a phone sees a much
   * narrower slice, so the start view would crop the scene.
   */
  fitToAspect(view: CameraView): CameraView {
    const k = THREE.MathUtils.clamp(1 / this.camera.aspect, 1, 1.9);
    return k === 1 ? view : pullBack(view, k);
  }

  /** Default view: outside the scene, slightly above, looking at its centre. */
  defaultView(): CameraView {
    const { center } = this.homeFraming;
    const target = this.toWorld(center);
    const offset = new THREE.Vector3(0, 0.35, 1).normalize().multiplyScalar(this.radius * 1.8);
    return { position: this.toLocal(target.clone().add(offset)), target: center };
  }

  private framing(entry: SceneEntry): { center: Vec3; radius: number } {
    if (entry.framing && entry.framing.radius > 0) return entry.framing;
    const box = this.mesh?.getBoundingBox(true) ?? new THREE.Box3();
    if (box.isEmpty()) return { center: [0, 0, 0], radius: 1 };
    const c = box.getCenter(new THREE.Vector3());
    const size = box.getSize(new THREE.Vector3());
    return { center: [c.x, c.y, c.z], radius: Math.max(size.length() * 0.3, 1e-3) };
  }

  applyTransform(t: SceneTransform): void {
    const [rx, ry, rz] = t.rotation.map(THREE.MathUtils.degToRad) as [number, number, number];
    this.root.rotation.set(rx, ry, rz, "XYZ");
    this.root.position.set(...t.position);
    this.root.scale.setScalar(t.scale);
    this.root.updateMatrixWorld(true);
  }

  private clearScene(): void {
    if (this.mesh) {
      this.root.remove(this.mesh);
      this.mesh.dispose();
      this.mesh = null;
    }
  }

  // ---- camera --------------------------------------------------------- //

  toWorld(v: Vec3): THREE.Vector3 {
    return this.root.localToWorld(new THREE.Vector3(...v));
  }

  toLocal(v: THREE.Vector3): Vec3 {
    const p = this.root.worldToLocal(v.clone());
    return [round(p.x), round(p.y), round(p.z)];
  }

  /** Current camera as a root-local view (what hotspots and tours store). */
  getView(): CameraView {
    const target = this.mode === "orbit" ? this.orbit.target.clone() : this.lookPoint();
    return { position: this.toLocal(this.camera.position), target: this.toLocal(target), fov: round(this.camera.fov) };
  }

  /** Set the camera from world-space position/target (used by GSAP tweens each frame). */
  setWorldPose(position: THREE.Vector3, target: THREE.Vector3, fov?: number): void {
    this.camera.position.copy(position);
    this.camera.lookAt(target);
    this.orbit.target.copy(target);
    if (fov && fov !== this.camera.fov) {
      this.camera.fov = fov;
      this.camera.updateProjectionMatrix();
    }
    this.walk.syncFromCamera();
  }

  setView(view: CameraView): void {
    this.setWorldPose(this.toWorld(view.position), this.toWorld(view.target), view.fov);
    this.orbit.update();
  }

  /** A point in front of the camera at a sensible distance (walk-mode "target"). */
  lookPoint(distance = this.orbit.target.distanceTo(this.camera.position) || this.radius): THREE.Vector3 {
    const dir = this.camera.getWorldDirection(new THREE.Vector3());
    return this.camera.position.clone().addScaledVector(dir, distance);
  }

  setMode(mode: NavMode): void {
    if (mode === this.mode) return;
    if (mode === "orbit") {
      // Orbit around whatever is in front of us, at the previous orbit distance.
      this.orbit.target.copy(this.lookPoint(Math.max(this.radius * 0.5, this.camera.near * 10)));
      this.orbit.update();
    } else {
      this.walk.syncFromCamera();
    }
    this.mode = mode;
    this.syncControls();
  }

  setAnimating(on: boolean): void {
    this.animating = on;
    this.syncControls();
    if (!on) {
      this.walk.syncFromCamera();
      this.orbit.update();
    }
  }

  private syncControls(): void {
    this.orbit.enabled = this.mode === "orbit" && !this.animating;
    this.walk.enabled = this.mode === "walk" && !this.animating;
  }

  // ---- picking & projection ------------------------------------------ //

  /** World point under a screen position: the splat surface if hit, else the orbit depth. */
  pick(clientX: number, clientY: number): THREE.Vector3 | null {
    const rect = this.renderer.domElement.getBoundingClientRect();
    const ndc = new THREE.Vector2(((clientX - rect.left) / rect.width) * 2 - 1, -((clientY - rect.top) / rect.height) * 2 + 1);
    this.raycaster.setFromCamera(ndc, this.camera);
    if (this.mesh) {
      const hits = this.raycaster.intersectObject(this.mesh, false);
      if (hits[0]) return hits[0].point.clone();
    }
    const depth = this.orbit.target.distanceTo(this.camera.position) || this.radius;
    return this.raycaster.ray.at(depth, new THREE.Vector3());
  }

  /** Screen position (CSS px, relative to the canvas) of a world point. */
  project(world: THREE.Vector3, out: { x: number; y: number; visible: boolean }): void {
    const v = world.clone().project(this.camera);
    const rect = this.renderer.domElement.getBoundingClientRect();
    out.x = ((v.x + 1) / 2) * rect.width;
    out.y = ((1 - v.y) / 2) * rect.height;
    out.visible = v.z > -1 && v.z < 1 && Math.abs(v.x) <= 1.1 && Math.abs(v.y) <= 1.1;
  }

  onFrame(fn: FrameListener): () => void {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  // ---- loop ----------------------------------------------------------- //

  private readonly tick = (): void => {
    const dt = Math.min(this.timer.getDelta(), 0.1);
    if (this.mode === "orbit" && !this.animating) this.orbit.update();
    this.walk.update(dt);
    for (const fn of this.listeners) fn(dt);
    this.renderer.render(this.scene, this.camera);
    this.measure(dt);
  };

  /**
   * FPS counter + adaptive resolution: if we stay under ~30 FPS, render fewer
   * pixels; climb back up when there's headroom. This is the main lever for
   * hitting 30 FPS on mid-range phones.
   */
  private measure(dt: number): void {
    this.fpsFrames += 1;
    this.fpsTime += dt;
    if (this.fpsTime < 0.5) return;
    this.stats.fps = Math.round(this.fpsFrames / this.fpsTime);
    this.fpsFrames = 0;
    this.fpsTime = 0;
    const now = performance.now();
    if (!this.mesh || now - this.lastDprChange < 2000) return;
    let next = this.stats.pixelRatio;
    if (this.stats.fps < 30) next = Math.max(this.minPixelRatio, next - 0.15);
    else if (this.stats.fps > 55) next = Math.min(this.maxPixelRatio, next + 0.1);
    if (Math.abs(next - this.stats.pixelRatio) > 0.01) {
      this.stats.pixelRatio = Math.round(next * 100) / 100;
      this.renderer.setPixelRatio(this.stats.pixelRatio);
      this.resize();
      this.lastDprChange = now;
    }
  }

  private resize(): void {
    const w = Math.max(1, this.container.clientWidth);
    const h = Math.max(1, this.container.clientHeight);
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
  }

  dispose(): void {
    this.disposed = true;
    this.renderer.setAnimationLoop(null);
    this.resizeObserver.disconnect();
    this.listeners.clear();
    this.clearScene();
    this.orbit.dispose();
    this.walk.dispose();
    this.spark.dispose();
    this.renderer.dispose();
    this.renderer.domElement.remove();
  }
}

/** Same view direction, camera moved away from the target by `factor`. */
export function pullBack(view: CameraView, factor: number): CameraView {
  const [px, py, pz] = view.position;
  const [tx, ty, tz] = view.target;
  return { ...view, position: [tx + (px - tx) * factor, ty + (py - ty) * factor, tz + (pz - tz) * factor] };
}

function round(n: number): number {
  return Math.round(n * 1e4) / 1e4;
}

function supportsWebGL2(): boolean {
  try {
    return !!document.createElement("canvas").getContext("webgl2");
  } catch {
    return false;
  }
}
