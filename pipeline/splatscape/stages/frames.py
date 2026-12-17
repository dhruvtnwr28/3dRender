"""Stage 1 — turn a phone video (or an image folder) into sharp, evenly spaced frames.

Why this matters: COLMAP matches keypoints between frames. Motion-blurred
frames have few reliable keypoints, so one blurry frame can break a chain of
sequential matches and leave a whole stretch of the video unregistered.

Approach:
  1. ffmpeg samples ``oversample × fps`` frames, capped at max_resolution.
  2. Each frame gets a sharpness score = variance of the Laplacian (a
     second-derivative edge filter). Sharp images have strong edges → high
     variance; blur smooths edges → low variance.
  3. From each window of ``oversample`` consecutive frames we keep the
     sharpest one, so spacing stays even but blur is avoided.
  4. Frames far below the median sharpness are dropped (relative mode is
     robust to scene texture; absolute thresholds are not).
  5. If more than target_frames[1] remain, subsample uniformly.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .. import log
from ..config import BlurConfig, FramesConfig
from ..context import SceneContext
from ..errors import PipelineError
from ..shell import require_tool, run
from .base import Stage

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".JPG", ".JPEG", ".PNG"}
MIN_USABLE_FRAMES = 30


# --------------------------------------------------------------------------- #
# Pure helpers (unit-tested in tests/test_frames.py)
# --------------------------------------------------------------------------- #


def imread(path: Path) -> np.ndarray | None:
    """cv2.imread that also works with non-ASCII paths on Windows."""
    data = np.fromfile(str(path), dtype=np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_COLOR) if data.size else None


def laplacian_variance(image: np.ndarray, analysis_size: int = 640) -> float:
    """Sharpness score. Images are resized first so scores are comparable across resolutions."""
    gray = image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape[:2]
    scale = analysis_size / max(h, w)
    if scale < 1.0:
        gray = cv2.resize(gray, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def choose_fps(duration_s: float | None, cfg: FramesConfig) -> float:
    lo, hi = cfg.target_frames
    if not duration_s or duration_s <= 0:
        return (cfg.min_fps + cfg.max_fps) / 2
    ideal = ((lo + hi) / 2) / duration_s
    return float(min(max(ideal, cfg.min_fps), cfg.max_fps))


@dataclass
class Selection:
    kept: list[int]
    reasons: dict[int, str]  # index → why it was dropped
    threshold: float
    median: float
    over_filtered: bool


def select_frames(scores: list[float], window: int, blur: BlurConfig, max_frames: int) -> Selection:
    n = len(scores)
    reasons: dict[int, str] = {}
    if n == 0:
        return Selection([], reasons, 0.0, 0.0, False)

    # 1) sharpest frame per window
    candidates: list[int] = []
    window = max(1, window)
    for start in range(0, n, window):
        block = list(range(start, min(start + window, n)))
        best = max(block, key=lambda i: scores[i])
        candidates.append(best)
        for i in block:
            if i != best:
                reasons[i] = "window"

    # 2) blur threshold
    cand_scores = np.array([scores[i] for i in candidates])
    median = float(np.median(cand_scores))
    threshold = 0.0
    over_filtered = False
    kept = candidates
    if blur.enabled:
        threshold = median * blur.relative_factor if blur.method == "relative" else blur.absolute_threshold
        sharp = [i for i in candidates if scores[i] >= threshold]
        max_drop = int(len(candidates) * blur.max_drop_ratio)
        if len(candidates) - len(sharp) > max_drop:
            over_filtered = True
            keep_n = len(candidates) - max_drop
            sharpest = sorted(candidates, key=lambda i: scores[i], reverse=True)[:keep_n]
            sharp = sorted(sharpest)
        for i in candidates:
            if i not in sharp:
                reasons[i] = "blurry"
        kept = sharp

    # 3) cap the count with uniform spacing
    if len(kept) > max_frames:
        picks = set(np.linspace(0, len(kept) - 1, max_frames).round().astype(int).tolist())
        for j, i in enumerate(kept):
            if j not in picks:
                reasons[i] = "subsampled"
        kept = [i for j, i in enumerate(kept) if j in picks]

    return Selection(kept, reasons, float(threshold), median, over_filtered)


# --------------------------------------------------------------------------- #
# Stage
# --------------------------------------------------------------------------- #


def probe_duration(video: Path) -> float | None:
    try:
        require_tool("ffprobe")
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(video)],
            capture_output=True, text=True, check=True, timeout=60,
        ).stdout.strip()
        return float(out) if out and out != "N/A" else None
    except (PipelineError, subprocess.SubprocessError, ValueError):
        return None


class FramesStage(Stage):
    name = "frames"
    title = "Frame extraction + blur filter"
    config_sections = ("frames",)

    def outputs(self, ctx: SceneContext) -> list[Path]:
        return [ctx.frames_dir, ctx.root / "frames_report.json"]

    def extra_fingerprint(self, ctx: SceneContext) -> dict[str, Any]:
        kind, src = ctx.input_source()
        stat = src.stat() if src.exists() else None
        return {"kind": kind, "src": str(src), "size": stat.st_size if stat else None, "mtime": int(stat.st_mtime) if stat else None}

    def run(self, ctx: SceneContext) -> dict[str, Any]:
        cfg = ctx.config.frames
        kind, src = ctx.input_source()
        if not src.exists():
            raise PipelineError(f"Input not found: {src}")

        raw_dir = ctx.root / "frames_raw"
        if not ctx.dry_run:
            shutil.rmtree(raw_dir, ignore_errors=True)
            raw_dir.mkdir(parents=True)

        fps: float | None = None
        window = 1
        if kind == "video":
            duration = probe_duration(src)
            fps = choose_fps(duration, cfg)
            window = max(1, cfg.oversample)
            dur_txt = f"{duration:.1f}s" if duration else "unknown length"
            log.info(f"Video {src.name}: {dur_txt} → sampling {fps:.2f} fps × oversample {window}")
            m = cfg.max_resolution
            # Scale the *long* side down to max_resolution; works for portrait and landscape.
            vf = f"fps={fps * window:.4f},scale='if(gte(iw,ih),min(iw,{m}),-2)':'if(gte(iw,ih),-2,min(ih,{m}))'"
            run(
                ["ffmpeg", "-hide_banner", "-loglevel", "error", "-stats", "-y", "-i", str(src),
                 "-vf", vf, "-q:v", "2", str(raw_dir / "raw_%05d.jpg")],
                log_file=ctx.log_file(self.name), dry_run=ctx.dry_run, label="ffmpeg",
            )
        else:
            log.info(f"Image folder {src}")
            if not ctx.dry_run:
                self._copy_images(src, raw_dir, cfg)

        if ctx.dry_run:
            return {}

        raw = sorted(raw_dir.glob("*.jpg"))
        if not raw:
            raise PipelineError("No frames were extracted.", hints=["Check the video plays and is not corrupted.", f"See {ctx.log_file(self.name)}"])

        scores: list[float] = []
        for path in raw:
            img = imread(path)
            scores.append(laplacian_variance(img) if img is not None else 0.0)

        use_filter = kind == "video" or cfg.filter_image_inputs
        blur_cfg = cfg.blur if use_filter else BlurConfig(enabled=False)
        sel = select_frames(scores, window, blur_cfg, cfg.target_frames[1])

        # Write kept frames with contiguous numbering (sequential matching relies on order).
        shutil.rmtree(ctx.frames_dir, ignore_errors=True)
        ctx.frames_dir.mkdir(parents=True)
        for new_idx, i in enumerate(sel.kept, start=1):
            shutil.copy2(raw[i], ctx.frames_dir / f"frame_{new_idx:05d}.jpg")

        h, w = imread(ctx.frames_dir / "frame_00001.jpg").shape[:2]  # type: ignore[union-attr]
        kept_set = set(sel.kept)
        report = {
            "source": kind,
            "fps": fps,
            "window": window,
            "threshold": sel.threshold,
            "median_sharpness": sel.median,
            "frames": [
                {"raw": raw[i].name, "sharpness": round(scores[i], 2), "kept": i in kept_set, "reason": sel.reasons.get(i)}
                for i in range(len(raw))
            ],
        }
        (ctx.root / "frames_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        shutil.rmtree(raw_dir, ignore_errors=True)

        blurry = sum(1 for r in sel.reasons.values() if r == "blurry")
        log.ok(f"Kept {len(sel.kept)} / {len(raw)} frames ({blurry} blurry dropped) at {w}×{h}")
        if sel.over_filtered:
            log.warn("More than half the frames looked blurry — kept the sharpest anyway. Consider recapturing (see CAPTURE_GUIDE.md).")
        if len(sel.kept) < MIN_USABLE_FRAMES:
            raise PipelineError(
                f"Only {len(sel.kept)} usable frames — COLMAP needs far more.",
                hints=["Record 1–2 minutes of video while walking slowly around the subject.",
                       "Or loosen the filter: --set frames.blur.relative_factor=0.2"],
                docs="CAPTURE_GUIDE.md",
            )
        if len(sel.kept) < cfg.target_frames[0]:
            log.warn(f"{len(sel.kept)} frames is below the target {cfg.target_frames[0]}; reconstruction may be patchy.")

        return {"frames": {"source": kind, "fps": fps, "extracted": len(raw), "kept": len(sel.kept),
                           "dropped_blurry": blurry, "resolution": [w, h], "median_sharpness": round(sel.median, 2)}}

    @staticmethod
    def _copy_images(src: Path, dst: Path, cfg: FramesConfig) -> None:
        files = sorted(p for p in src.iterdir() if p.suffix in IMAGE_EXTS)
        if not files:
            raise PipelineError(f"No .jpg/.png images in {src}")
        for i, path in enumerate(files, start=1):
            img = imread(path)
            if img is None:
                log.warn(f"Skipping unreadable image {path.name}")
                continue
            h, w = img.shape[:2]
            scale = cfg.max_resolution / max(h, w)
            if scale < 1.0:
                img = cv2.resize(img, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)
            ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, cfg.jpeg_quality])
            if ok:
                buf.tofile(str(dst / f"raw_{i:05d}.jpg"))
