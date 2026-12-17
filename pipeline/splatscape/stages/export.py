"""Stage 5 — export the trained Gaussians and compress them for the web.

.ply stores 62 float32 values per Gaussian (~248 bytes at SH degree 3), so a
1M-Gaussian room is ~250 MB — far too big for a phone. SPZ quantises each
attribute to 8–24 bits and gzips the result, typically ~10x smaller with
minimal visible difference. See splatscape/spz.py for the exact encoding.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from .. import log
from ..context import SceneContext
from ..errors import PipelineError
from ..gaussians import GaussianCloud, read_gaussian_ply
from ..spz import write_spz
from .base import Stage
from .train import get_backend


def compress_cloud(cloud: GaussianCloud, max_sh_degree: int, prune_min_opacity: float) -> tuple[GaussianCloud, dict[str, int]]:
    """Drop invalid/invisible Gaussians and extra SH bands. Returns (cloud, counts)."""
    n0 = len(cloud)
    finite = cloud.finite_mask()
    visible = cloud.alphas() >= prune_min_opacity
    keep = finite & visible
    out = cloud.subset(keep).with_max_sh_degree(max_sh_degree)
    return out, {"input": n0, "non_finite": int((~finite).sum()), "transparent": int((finite & ~visible).sum()), "output": len(out)}


def ply_to_spz(ply: Path, spz: Path, max_sh_degree: int = 3, prune_min_opacity: float = 0.004) -> dict[str, Any]:
    cloud = read_gaussian_ply(ply)
    small, counts = compress_cloud(cloud, max_sh_degree, prune_min_opacity)
    if len(small) == 0:
        raise PipelineError(f"No Gaussians left after pruning {ply.name}.", hints=["Lower export.prune_min_opacity."])
    size = write_spz(spz, small)
    lo, hi = small.bounds()
    # Robust framing for the viewer's initial camera: the median ignores far-away
    # background/floater Gaussians that would blow up a plain bounding box.
    center = np.median(small.positions, axis=0)
    radius = float(np.percentile(np.linalg.norm(small.positions - center, axis=1), 80))
    return {
        "gaussians": counts["input"],
        "gaussians_exported": counts["output"],
        "pruned_transparent": counts["transparent"],
        "pruned_invalid": counts["non_finite"],
        "sh_degree": small.sh_degree,
        "ply_bytes": ply.stat().st_size,
        "spz_bytes": size,
        "compression_ratio": round(ply.stat().st_size / size, 2),
        "bounds_min": [round(v, 4) for v in lo],
        "bounds_max": [round(v, 4) for v in hi],
        "framing": {"center": [round(float(v), 4) for v in center], "radius": round(radius, 4)},
    }


class ExportStage(Stage):
    name = "export"
    title = "Export .ply → compress to .spz"
    config_sections = ("export",)

    def requires(self, ctx: SceneContext) -> list[Path]:
        return [get_backend(ctx).checkpoint(ctx)]

    def spz_path(self, ctx: SceneContext) -> Path:
        return ctx.export_dir / f"{ctx.name}.spz"

    def outputs(self, ctx: SceneContext) -> list[Path]:
        return [self.spz_path(ctx)]

    def run(self, ctx: SceneContext) -> dict[str, Any]:
        cfg = ctx.config.export
        ply = get_backend(ctx).export_ply(ctx, ctx.export_dir)
        if ctx.dry_run:
            return {}
        if not ply.exists():
            raise PipelineError("ns-export did not write splat.ply.", hints=[f"See {ctx.log_file(self.name)}"])

        stats = ply_to_spz(ply, self.spz_path(ctx), cfg.max_sh_degree, cfg.prune_min_opacity)
        log.ok(
            f"{stats['gaussians_exported']:,} Gaussians · .ply {log.human_bytes(stats['ply_bytes'])} → "
            f".spz {log.human_bytes(stats['spz_bytes'])} ({stats['compression_ratio']}× smaller)"
        )
        if stats["spz_bytes"] > 30 * 1024 * 1024:
            log.warn("Scene is over 30 MB — mobile may drop below 30 FPS. Try --set export.max_sh_degree=1 or a lower train.iterations.")
        if not cfg.keep_ply:
            ply.unlink(missing_ok=True)
        return {"export": stats}
