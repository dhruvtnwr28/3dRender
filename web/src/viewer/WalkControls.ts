import * as THREE from "three";

/**
 * First-person "walk" navigation.
 *
 * Desktop: drag to look, WASD / arrows to move, Q/E down/up, Shift to sprint,
 *          mouse wheel to step forward/back.
 * Touch:   one finger drags to look, two-finger pinch moves forward/back.
 *
 * Movement is horizontal (world Y is up), which feels like walking through a
 * room rather than flying. Speed is set from the scene's size.
 */
export class WalkControls {
  enabled = false;
  /** Units per second; SplatViewer sets this from the scene radius. */
  speed = 1;
  lookSensitivity = 0.0035;

  private readonly keys = new Set<string>();
  private yaw = 0;
  private pitch = 0;
  private readonly pointers = new Map<number, { x: number; y: number }>();
  private pinchDistance = 0;
  private readonly euler = new THREE.Euler(0, 0, 0, "YXZ");
  private readonly forward = new THREE.Vector3();
  private readonly right = new THREE.Vector3();
  private readonly move = new THREE.Vector3();

  constructor(
    private readonly camera: THREE.PerspectiveCamera,
    private readonly dom: HTMLElement,
  ) {
    dom.addEventListener("pointerdown", this.onPointerDown);
    dom.addEventListener("pointermove", this.onPointerMove);
    dom.addEventListener("pointerup", this.onPointerUp);
    dom.addEventListener("pointercancel", this.onPointerUp);
    dom.addEventListener("wheel", this.onWheel, { passive: false });
    window.addEventListener("keydown", this.onKeyDown);
    window.addEventListener("keyup", this.onKeyUp);
    window.addEventListener("blur", this.onBlur);
  }

  /** Adopt the camera's current orientation (call after any external camera change). */
  syncFromCamera(): void {
    this.euler.setFromQuaternion(this.camera.quaternion, "YXZ");
    this.yaw = this.euler.y;
    this.pitch = this.euler.x;
  }

  update(dt: number): void {
    if (!this.enabled) return;
    const k = this.keys;
    const fwd = (k.has("KeyW") || k.has("ArrowUp") ? 1 : 0) - (k.has("KeyS") || k.has("ArrowDown") ? 1 : 0);
    const strafe = (k.has("KeyD") || k.has("ArrowRight") ? 1 : 0) - (k.has("KeyA") || k.has("ArrowLeft") ? 1 : 0);
    const lift = (k.has("KeyE") ? 1 : 0) - (k.has("KeyQ") ? 1 : 0);
    if (!fwd && !strafe && !lift) return;

    this.camera.getWorldDirection(this.forward);
    this.forward.y = 0;
    if (this.forward.lengthSq() < 1e-8) this.forward.set(0, 0, -1);
    this.forward.normalize();
    this.right.crossVectors(this.forward, this.camera.up).normalize();

    const sprint = k.has("ShiftLeft") || k.has("ShiftRight") ? 3 : 1;
    this.move
      .set(0, 0, 0)
      .addScaledVector(this.forward, fwd)
      .addScaledVector(this.right, strafe)
      .addScaledVector(this.camera.up, lift);
    if (this.move.lengthSq() > 0) {
      this.move.normalize().multiplyScalar(this.speed * sprint * dt);
      this.camera.position.add(this.move);
    }
  }

  dispose(): void {
    this.dom.removeEventListener("pointerdown", this.onPointerDown);
    this.dom.removeEventListener("pointermove", this.onPointerMove);
    this.dom.removeEventListener("pointerup", this.onPointerUp);
    this.dom.removeEventListener("pointercancel", this.onPointerUp);
    this.dom.removeEventListener("wheel", this.onWheel);
    window.removeEventListener("keydown", this.onKeyDown);
    window.removeEventListener("keyup", this.onKeyUp);
    window.removeEventListener("blur", this.onBlur);
  }

  // ---- input ---------------------------------------------------------- //

  private applyLook(dx: number, dy: number): void {
    this.yaw -= dx * this.lookSensitivity;
    this.pitch = THREE.MathUtils.clamp(this.pitch - dy * this.lookSensitivity, -1.48, 1.48);
    this.euler.set(this.pitch, this.yaw, 0, "YXZ");
    this.camera.quaternion.setFromEuler(this.euler);
  }

  private stepForward(amount: number): void {
    this.camera.getWorldDirection(this.forward);
    this.camera.position.addScaledVector(this.forward, amount);
  }

  private readonly onPointerDown = (e: PointerEvent): void => {
    if (!this.enabled) return;
    this.dom.setPointerCapture(e.pointerId);
    this.pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (this.pointers.size === 2) this.pinchDistance = this.currentPinch();
  };

  private readonly onPointerMove = (e: PointerEvent): void => {
    if (!this.enabled) return;
    const prev = this.pointers.get(e.pointerId);
    if (!prev) return;
    const next = { x: e.clientX, y: e.clientY };
    this.pointers.set(e.pointerId, next);
    if (this.pointers.size === 1) {
      this.applyLook(next.x - prev.x, next.y - prev.y);
    } else if (this.pointers.size === 2) {
      const d = this.currentPinch();
      this.stepForward((d - this.pinchDistance) * 0.004 * this.speed);
      this.pinchDistance = d;
    }
  };

  private readonly onPointerUp = (e: PointerEvent): void => {
    this.pointers.delete(e.pointerId);
    if (this.pointers.size === 2) this.pinchDistance = this.currentPinch();
  };

  private readonly onWheel = (e: WheelEvent): void => {
    if (!this.enabled) return;
    e.preventDefault();
    this.stepForward(-Math.sign(e.deltaY) * this.speed * 0.25);
  };

  private readonly onKeyDown = (e: KeyboardEvent): void => {
    if (!this.enabled || isTyping(e)) return;
    this.keys.add(e.code);
    if (e.code.startsWith("Arrow")) e.preventDefault();
  };

  private readonly onKeyUp = (e: KeyboardEvent): void => {
    this.keys.delete(e.code);
  };

  private readonly onBlur = (): void => {
    this.keys.clear();
    this.pointers.clear();
  };

  private currentPinch(): number {
    const [a, b] = [...this.pointers.values()];
    return a && b ? Math.hypot(a.x - b.x, a.y - b.y) : 0;
  }
}

function isTyping(e: KeyboardEvent): boolean {
  const t = e.target as HTMLElement | null;
  return !!t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.isContentEditable);
}
