"""Stage 3 — optimise the Gaussians (training), plus backend-specific eval/export.

Training starts from COLMAP's sparse points and, for N iterations, renders a
training view, compares it with the photo (L1 + D-SSIM loss), and
back-propagates into every Gaussian's position, shape, opacity and colour.
Periodically it *densifies* (clones/splits Gaussians in under-reconstructed
areas) and *prunes* near-transparent ones. docs/how-3dgs-works.md explains each part.

A :class:`TrainerBackend` owns three operations — train, evaluate, export —
because all three depend on its checkpoint format. Nerfstudio's splatfacto
is the v0.1 backend; a direct gsplat backend (better for compression
research: MCMC strategy, PNG compression) plugs in the same way.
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
from ..shell import run
from .base import Stage

NO_GPU_HINTS = [
    "Training needs an NVIDIA GPU with CUDA (gsplat has no CPU/Apple-silicon kernels).",
    "No GPU? Use pipeline/notebooks/splatscape_colab.ipynb on Google Colab or Kaggle (free T4).",
    "Have a GPU? Make sure the NVIDIA driver is installed and `nvidia-smi` works in this terminal.",
]


class TrainerBackend(ABC):
    @abstractmethod
    def train(self, ctx: SceneContext) -> None: ...

    @abstractmethod
    def checkpoint(self, ctx: SceneContext) -> Path:
        """Path that proves training finished (used as the stage output)."""

    @abstractmethod
    def evaluate(self, ctx: SceneContext, out_json: Path) -> dict[str, float]: ...

    @abstractmethod
    def export_ply(self, ctx: SceneContext, out_dir: Path) -> Path: ...


class NerfstudioBackend(TrainerBackend):
    def run_dir(self, ctx: SceneContext) -> Path:
        # ns-train writes to <output-dir>/<experiment>/<method>/<timestamp>
        return ctx.train_dir / ctx.name / ctx.config.train.method / "latest"

    def checkpoint(self, ctx: SceneContext) -> Path:
        return self.run_dir(ctx) / "config.yml"

    def train(self, ctx: SceneContext) -> None:
        cfg = ctx.config.train
        if not ctx.dry_run:
            if shutil.which("nvidia-smi") is None:
                raise PipelineError("No NVIDIA GPU detected (nvidia-smi not found).", hints=NO_GPU_HINTS)
            shutil.rmtree(self.run_dir(ctx), ignore_errors=True)
        m = "--pipeline.model."
        cmd = [
            "ns-train", cfg.method,
            "--data", str(ctx.colmap_dir),
            "--output-dir", str(ctx.train_dir),
            "--experiment-name", ctx.name,
            "--timestamp", "latest",
            "--max-num-iterations", str(cfg.iterations),
            "--vis", cfg.vis,
            "--viewer.quit-on-train-completion", "True",
            f"{m}sh-degree", str(cfg.sh_degree),
            f"{m}densify-grad-thresh", str(cfg.densify_grad_thresh),
            f"{m}cull-alpha-thresh", str(cfg.cull_alpha_thresh),
            f"{m}stop-split-at", str(cfg.stop_split_at),
            "--pipeline.datamanager.cache-images", cfg.cache_images,
            *cfg.extra_args,
            # Dataparser subcommand must come last. Every eval_interval-th frame
            # is held out so PSNR/SSIM/LPIPS are measured on unseen views.
            "nerfstudio-data",
            "--load-3D-points", "True",
            "--eval-mode", "interval",
            "--eval-interval", str(cfg.eval_interval),
        ]
        run(cmd, log_file=ctx.log_file("train"), dry_run=ctx.dry_run, label=f"training {cfg.iterations} iters")

    def evaluate(self, ctx: SceneContext, out_json: Path) -> dict[str, float]:
        run(
            ["ns-eval", "--load-config", str(self.checkpoint(ctx)), "--output-path", str(out_json)],
            log_file=ctx.log_file("evaluate"), dry_run=ctx.dry_run, label="rendering held-out views",
        )
        if ctx.dry_run:
            return {}
        results = json.loads(out_json.read_text(encoding="utf-8")).get("results", {})
        keep = ("psnr", "ssim", "lpips", "psnr_std", "ssim_std", "lpips_std", "fps", "num_rays_per_sec")
        return {k: float(v) for k, v in results.items() if k in keep}

    def export_ply(self, ctx: SceneContext, out_dir: Path) -> Path:
        run(
            ["ns-export", "gaussian-splat", "--load-config", str(self.checkpoint(ctx)), "--output-dir", str(out_dir)],
            log_file=ctx.log_file("export"), dry_run=ctx.dry_run, label="exporting .ply",
        )
        return out_dir / "splat.ply"


BACKENDS: dict[str, type[TrainerBackend]] = {"nerfstudio": NerfstudioBackend}


def get_backend(ctx: SceneContext) -> TrainerBackend:
    return BACKENDS[ctx.config.train.backend]()


class TrainStage(Stage):
    name = "train"
    title = "Train Gaussian splat (splatfacto)"
    config_sections = ("train",)

    def requires(self, ctx: SceneContext) -> list[Path]:
        return [ctx.colmap_dir / "transforms.json"]

    def outputs(self, ctx: SceneContext) -> list[Path]:
        return [get_backend(ctx).checkpoint(ctx)]

    def run(self, ctx: SceneContext) -> dict[str, Any]:
        import time

        backend = get_backend(ctx)
        start = time.monotonic()
        backend.train(ctx)
        elapsed = time.monotonic() - start
        if ctx.dry_run:
            return {}
        if not backend.checkpoint(ctx).exists():
            raise PipelineError("Training finished but no checkpoint was found.", hints=[f"See {ctx.log_file(self.name)}"])
        cfg = ctx.config.train
        log.ok(f"Trained {cfg.iterations} iterations in {log.human_duration(elapsed)}")
        return {"training": {"backend": cfg.backend, "method": cfg.method, "iterations": cfg.iterations, "time_s": round(elapsed, 1)}}


class EvaluateStage(Stage):
    name = "evaluate"
    title = "Evaluate on held-out views (PSNR / SSIM / LPIPS)"
    config_sections = ("evaluate",)

    def requires(self, ctx: SceneContext) -> list[Path]:
        return [get_backend(ctx).checkpoint(ctx)]

    def outputs(self, ctx: SceneContext) -> list[Path]:
        return [ctx.root / "eval.json"] if ctx.config.evaluate.enabled else []

    def run(self, ctx: SceneContext) -> dict[str, Any]:
        if not ctx.config.evaluate.enabled:
            log.skip("evaluation disabled (evaluate.enabled=false)")
            return {}
        metrics = get_backend(ctx).evaluate(ctx, ctx.root / "eval.json")
        if metrics:
            log.ok(f"PSNR {metrics.get('psnr', float('nan')):.2f} dB · SSIM {metrics.get('ssim', float('nan')):.3f} · "
                   f"LPIPS {metrics.get('lpips', float('nan')):.3f}")
        return {"quality": metrics}
