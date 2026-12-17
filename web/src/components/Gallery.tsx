import { useEffect, useState } from "react";

import { fetchManifest, type SceneEntry } from "../lib/manifest";
import { SceneCard } from "./SceneCard";

type State = { kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; scenes: SceneEntry[] };

export function Gallery() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    const ctrl = new AbortController();
    document.title = "SplatScape";
    fetchManifest(ctrl.signal)
      .then((m) => setState({ kind: "ready", scenes: m.scenes }))
      .catch((err: unknown) => {
        if (!ctrl.signal.aborted) setState({ kind: "error", message: err instanceof Error ? err.message : String(err) });
      });
    return () => ctrl.abort();
  }, []);

  return (
    <main className="gallery">
      <header className="gallery__head">
        <h1 className="wordmark">SplatScape</h1>
        <p className="gallery__lede">
          Rooms and objects rebuilt from a short phone video as 3D Gaussian splats. Pick one to walk through it in your browser.
        </p>
      </header>

      {state.kind === "loading" && <p className="gallery__status">Loading scenes…</p>}

      {state.kind === "error" && (
        <div className="gallery__status" role="alert">
          The scene list couldn't be loaded ({state.message}). Check that web/public/scenes/scenes.json exists, or create it with:
          <code>python pipeline/scripts/make_demo_scene.py</code>
        </div>
      )}

      {state.kind === "ready" && state.scenes.length === 0 && (
        <div className="gallery__status">
          No scenes yet. Reconstruct one from a video, or generate the demo scene:
          <code>python pipeline/run.py --video room.mp4 --name room</code>
          <code>python pipeline/scripts/make_demo_scene.py</code>
        </div>
      )}

      {state.kind === "ready" && state.scenes.length > 0 && (
        <ul className="scene-grid">
          {state.scenes.map((scene) => (
            <li key={scene.id}>
              <SceneCard scene={scene} />
            </li>
          ))}
        </ul>
      )}

      <ol className="how" aria-label="How a scene is made">
        <li>
          <strong>Film</strong>
          Walk slowly around a room or object for one to two minutes with your phone.
        </li>
        <li>
          <strong>Reconstruct</strong>
          COLMAP recovers where each frame was taken; training fits millions of soft 3D Gaussians to the frames.
        </li>
        <li>
          <strong>Explore</strong>
          The splat is compressed to SPZ and rendered here in real time, on desktop or phone.
        </li>
      </ol>
    </main>
  );
}
