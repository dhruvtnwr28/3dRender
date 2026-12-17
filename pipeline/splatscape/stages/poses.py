"""Stage 2 — camera pose estimation (Structure-from-Motion).

3DGS needs to know, for every frame, where the camera was and which way it
pointed (extrinsics) plus its focal length (intrinsics). COLMAP recovers
these by matching keypoints across frames and solving a bundle adjustment.
It also produces a sparse point cloud we use to initialise the Gaussians.

Backends implement :class:`PoseEstimator`. Each must leave a Nerfstudio-style
dataset in ``ctx.colmap_dir``: ``transforms.json`` (+ ``sparse_pc.ply``
for point initialisation) and ``images/``. That is the only contract the
training stage relies on, so MASt3R / VGGT / ARKit poses can drop in later.
"""

from __future__ import annotations

import json
import shutil
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from .. import log
from ..context import SceneContext
from ..errors import PipelineError
from ..gaussians import ply_vertex_count
from ..shell import run
from .base import Stage

RECAPTURE_HINTS = [
    "Move slowly — every part of the scene should appear in many consecutive frames.",
    "Walk around the subject (arc / orbit); avoid rotating in place from one spot.",
    "Avoid glass, mirrors, screens, and large plain walls — they have no stable features.",
    "Use even lighting and lock exposure/focus (long-press on the phone camera).",
    "Record 1–2 minutes at 1080p or 4K; see CAPTURE_GUIDE.md.",
    "To accept a partial reconstruction anyway: --set poses.min_registered_ratio=0.5",
]


class PoseEstimator(ABC):
    name: str

    @abstractmethod
    def run(self, ctx: SceneContext) -> None:
        """Populate ctx.colmap_dir with transforms.json, sparse_pc.ply, images/."""


class ColmapEstimator(PoseEstimator):
    """COLMAP via Nerfstudio's ns-process-data (handles undistortion + format)."""

    name = "colmap"

    def run(self, ctx: SceneContext) -> None:
        cfg = ctx.config.poses
        if not ctx.dry_run:
            shutil.rmtree(ctx.colmap_dir, ignore_errors=True)
        cmd = [
            "ns-process-data", "images",
            "--data", str(ctx.frames_dir),
            "--output-dir", str(ctx.colmap_dir),
            "--matching-method", cfg.matching,
            "--sfm-tool", cfg.sfm_tool,
            "--num-downscales", str(cfg.num_downscales),
            "--gpu" if cfg.gpu else "--no-gpu",
            "--verbose",
            *cfg.extra_args,
        ]
        run(cmd, log_file=ctx.log_file("poses"), dry_run=ctx.dry_run, label="COLMAP")


class Mast3rEstimator(PoseEstimator):
    """Placeholder for a learned SfM backend (MASt3R-SfM / VGGT).

    These succeed on textureless or low-overlap captures where COLMAP fails.
    To implement: run the model on ctx.frames_dir, convert its cameras to
    Nerfstudio's transforms.json (OpenGL camera convention) and write its
    point cloud as sparse_pc.ply. See ROADMAP.md.
    """

    name = "mast3r"

    def run(self, ctx: SceneContext) -> None:
        raise PipelineError(
            "The MASt3R pose backend is not implemented yet (it is a planned extension).",
            hints=["Use the default: --set poses.backend=colmap", "See ROADMAP.md › Pose estimation for the contract to implement."],
        )


ESTIMATORS: dict[str, type[PoseEstimator]] = {"colmap": ColmapEstimator, "mast3r": Mast3rEstimator}


def registration_stats(transforms: Path, n_input: int) -> dict[str, Any]:
    data = json.loads(transforms.read_text(encoding="utf-8"))
    registered = len(data.get("frames", []))
    ratio = registered / n_input if n_input else 0.0
    return {"registered": registered, "total": n_input, "registered_ratio": round(ratio, 4)}


class PosesStage(Stage):
    name = "poses"
    title = "Camera poses (COLMAP)"
    config_sections = ("poses",)

    def requires(self, ctx: SceneContext) -> list[Path]:
        return [ctx.frames_dir]

    def outputs(self, ctx: SceneContext) -> list[Path]:
        return [ctx.colmap_dir / "transforms.json"]

    def run(self, ctx: SceneContext) -> dict[str, Any]:
        cfg = ctx.config.poses
        estimator = ESTIMATORS[cfg.backend]()
        estimator.run(ctx)
        if ctx.dry_run:
            return {}

        transforms = ctx.colmap_dir / "transforms.json"
        if not transforms.exists():
            raise PipelineError(
                "COLMAP did not produce camera poses (no transforms.json).",
                hints=[f"Full log: {ctx.log_file(self.name)}", *RECAPTURE_HINTS],
                docs="TROUBLESHOOTING.md#colmap-failures",
            )

        n_input = len(list(ctx.frames_dir.glob("*.jpg")))
        stats = registration_stats(transforms, n_input)
        sparse = ctx.colmap_dir / "sparse_pc.ply"
        stats["sparse_points"] = ply_vertex_count(sparse) if sparse.exists() else None
        pct = stats["registered_ratio"] * 100
        log.info(f"Registered {stats['registered']}/{n_input} frames ({pct:.0f}%), "
                 f"{stats['sparse_points'] or '?'} sparse points")

        if stats["registered_ratio"] < cfg.min_registered_ratio:
            ctx.update_state({"poses": stats})
            raise PipelineError(
                f"Only {pct:.0f}% of frames were registered (need ≥ {cfg.min_registered_ratio * 100:.0f}%). "
                "The reconstruction would have holes or drift.",
                hints=RECAPTURE_HINTS,
                docs="CAPTURE_GUIDE.md",
            )
        log.ok("Poses look healthy")
        return {"poses": stats}
