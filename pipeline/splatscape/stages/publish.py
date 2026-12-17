"""Stages 6–7 — write metrics.json, then publish the scene to the web app.

publish copies <name>.spz + thumb.jpg into web/public/scenes/<name>/ and
upserts the entry in scenes.json. Hand-edited fields in scenes.json (title,
hotspots, tour, camera) are preserved on re-publish.
"""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any

import cv2

from .. import log
from ..context import SceneContext
from ..manifest import upsert_scene
from .base import Stage
from .frames import imread

THUMB_WIDTH = 640


def make_thumbnail(ctx: SceneContext, out: Path) -> bool:
    """Use the sharpest frame from the middle third of the capture."""
    frames = sorted(ctx.frames_dir.glob("*.jpg"))
    if not frames:
        return False
    report_path = ctx.root / "frames_report.json"
    candidates = frames[len(frames) // 3 : max(len(frames) * 2 // 3, len(frames) // 3 + 1)]
    if report_path.exists():
        kept = [f for f in json.loads(report_path.read_text(encoding="utf-8"))["frames"] if f["kept"]]
        if len(kept) == len(frames):
            third = range(len(kept) // 3, max(len(kept) * 2 // 3, len(kept) // 3 + 1))
            best = max(third, key=lambda i: kept[i]["sharpness"])
            candidates = [frames[best]]
    img = imread(candidates[0])
    if img is None:
        return False
    h, w = img.shape[:2]
    img = cv2.resize(img, (THUMB_WIDTH, round(h * THUMB_WIDTH / w)), interpolation=cv2.INTER_AREA)
    out.parent.mkdir(parents=True, exist_ok=True)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if ok:
        buf.tofile(str(out))
    return bool(ok)


def build_metrics(ctx: SceneContext) -> dict[str, Any]:
    s = ctx.state
    poses = s.get("poses", {})
    export = s.get("export", {})
    return {
        "scene": ctx.name,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "input": s.get("input"),
        "frames": s.get("frames"),
        "poses": {**poses, "registered_pct": round(poses.get("registered_ratio", 0) * 100, 1)} if poses else None,
        "training": s.get("training"),
        "quality": s.get("quality"),
        "export": export or None,
        "gaussian_count": export.get("gaussians_exported"),
        "file_sizes": {"ply_bytes": export.get("ply_bytes"), "spz_bytes": export.get("spz_bytes")} if export else None,
        "stage_timings_s": s.get("timings_s"),
        "config": ctx.config.to_dict(),
    }


class ReportStage(Stage):
    name = "report"
    title = "Metrics report"
    config_sections = ()

    def outputs(self, ctx: SceneContext) -> list[Path]:
        return [ctx.root / "metrics.json"]

    def is_cached(self, ctx: SceneContext, fingerprint: str) -> bool:
        return False  # cheap; always refresh so timings are current

    def run(self, ctx: SceneContext) -> dict[str, Any]:
        if ctx.dry_run:
            return {}
        metrics = build_metrics(ctx)
        path = ctx.root / "metrics.json"
        path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
        log.ok(f"Wrote {path}")
        return {}


class PublishStage(Stage):
    name = "publish"
    title = "Publish to web viewer (scenes.json)"
    config_sections = ("publish", "paths")

    def requires(self, ctx: SceneContext) -> list[Path]:
        return [ctx.export_dir / f"{ctx.name}.spz"]

    def outputs(self, ctx: SceneContext) -> list[Path]:
        return [ctx.config.resolve(ctx.config.paths.manifest)]

    def is_cached(self, ctx: SceneContext, fingerprint: str) -> bool:
        return False  # always re-sync; it is fast and idempotent

    def run(self, ctx: SceneContext) -> dict[str, Any]:
        cfg = ctx.config.publish
        if not cfg.enabled:
            log.skip("publish disabled (publish.enabled=false)")
            return {}
        if ctx.dry_run:
            return {}
        return {"published": publish_scene(ctx)}


def publish_scene(ctx: SceneContext) -> dict[str, Any]:
    cfg = ctx.config.publish
    spz = ctx.export_dir / f"{ctx.name}.spz"
    thumb = ctx.export_dir / "thumb.jpg"
    if not thumb.exists():
        make_thumbnail(ctx, thumb)

    web_dir = ctx.config.resolve(ctx.config.paths.web_scenes) / ctx.name
    web_dir.mkdir(parents=True, exist_ok=True)
    if cfg.copy_to_web and not cfg.base_url:
        shutil.copy2(spz, web_dir / spz.name)
    if thumb.exists():
        shutil.copy2(thumb, web_dir / "thumb.jpg")

    export = ctx.state.get("export", {})
    quality = ctx.state.get("quality", {})
    url = f"{cfg.base_url.rstrip('/')}/{ctx.name}/{spz.name}" if cfg.base_url else f"scenes/{ctx.name}/{spz.name}"
    entry = {
        "id": ctx.name,
        "title": ctx.name.replace("-", " ").replace("_", " ").title(),
        "description": "",
        "url": url,
        "thumbnail": f"scenes/{ctx.name}/thumb.jpg" if thumb.exists() else None,
        "format": "spz",
        "sizeBytes": spz.stat().st_size,
        "gaussianCount": export.get("gaussians_exported"),
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "transform": {"rotation": cfg.rotation, "position": [0, 0, 0], "scale": 1},
        "framing": export.get("framing"),
        "metrics": {k: quality.get(k) for k in ("psnr", "ssim", "lpips") if k in quality} or None,
    }
    manifest = ctx.config.resolve(ctx.config.paths.manifest)
    upsert_scene(manifest, entry)
    log.ok(f"Published '{ctx.name}' → {manifest}")
    if cfg.base_url:
        log.warn(f"publish.base_url is set: upload {spz} to {url} (see README › Hosting large scenes)")
    return {"url": url, "manifest": str(manifest)}
