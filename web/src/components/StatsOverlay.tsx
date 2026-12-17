import { useEffect, useState } from "react";

import { formatBytes } from "../lib/format";
import type { SplatViewer, ViewerStats } from "../viewer/SplatViewer";

export function StatsOverlay({ viewer, fileBytes }: { viewer: SplatViewer; fileBytes: number }) {
  const [s, setS] = useState<ViewerStats>({ ...viewer.stats });

  useEffect(() => {
    const id = window.setInterval(() => setS({ ...viewer.stats }), 500);
    return () => window.clearInterval(id);
  }, [viewer]);

  return (
    <dl className="stats" aria-label="Rendering stats">
      <dt>FPS</dt>
      <dd className={s.fps < 30 ? "is-low" : s.fps >= 55 ? "is-good" : undefined}>{s.fps}</dd>
      <dt>Gaussians</dt>
      <dd>{s.splats.toLocaleString()}</dd>
      <dt>File size</dt>
      <dd>{formatBytes(fileBytes)}</dd>
      <dt>Render scale</dt>
      <dd>{s.pixelRatio.toFixed(2)}×</dd>
    </dl>
  );
}
