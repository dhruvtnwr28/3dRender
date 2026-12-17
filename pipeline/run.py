#!/usr/bin/env python3
"""SplatScape pipeline CLI.

    python run.py --video input.mp4 --name lab1            # full pipeline
    python run.py --images data/garden/images_4 --name garden
    python run.py --name lab1 --only train                 # one stage
    python run.py --name lab1 --from export                # re-run from a stage
    python run.py --video in.mp4 --name lab1 --preset fast # quick preview
    python run.py --name lab1 --set train.iterations=7000 --from train
    python run.py --video in.mp4 --name lab1 --dry-run     # print the commands only
    python run.py --check                                  # check installed tools

Stages: frames → poses → train → evaluate → export → report → publish.
Finished stages are cached in results/<name>/.stages and skipped on re-run.
"""

from __future__ import annotations

import argparse
import importlib.util
import platform
import shutil
import sys
from pathlib import Path

from splatscape import __version__, log
from splatscape.config import ConfigError, available_presets, load_config
from splatscape.context import SceneContext, validate_name
from splatscape.errors import PipelineError
from splatscape.runner import run_pipeline, select_stages
from splatscape.stages import STAGES


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="run.py",
        description="Phone video → 3D Gaussian Splat → web viewer",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="\n".join(f"  {s.name:<9} {s.title}" for s in STAGES),
    )
    src = p.add_mutually_exclusive_group()
    src.add_argument("--video", type=Path, help="input video (mp4/mov)")
    src.add_argument("--images", type=Path, help="folder of images instead of a video (e.g. a Mip-NeRF 360 scene)")
    p.add_argument("--name", help="scene id: lowercase letters, digits, - and _")
    p.add_argument("--config", type=Path, help="base YAML config (default: config/default.yaml)")
    p.add_argument("--preset", action="append", default=[], metavar="NAME",
                   help=f"preset to layer on top, repeatable ({', '.join(available_presets())})")
    p.add_argument("--set", dest="overrides", action="append", default=[], metavar="KEY=VALUE",
                   help="override a config value, e.g. --set train.iterations=7000")
    p.add_argument("--only", help="run only these stages (comma-separated)")
    p.add_argument("--from", dest="start", help="start at this stage")
    p.add_argument("--until", dest="stop", help="stop after this stage")
    p.add_argument("--force", action="store_true", help="ignore the cache for the selected stages")
    p.add_argument("--dry-run", action="store_true", help="print commands without running them")
    p.add_argument("--check", action="store_true", help="check that required tools are installed, then exit")
    p.add_argument("--version", action="version", version=f"SplatScape {__version__}")
    return p.parse_args(argv)


def check_environment() -> int:
    log.console.rule("[stage]Environment check[/stage]", align="left")
    log.info(f"Python {platform.python_version()} on {platform.system()} {platform.machine()}")
    rows = [
        ("ffmpeg", "frames", shutil.which("ffmpeg")),
        ("ffprobe", "frames", shutil.which("ffprobe")),
        ("colmap", "poses", shutil.which("colmap")),
        ("ns-process-data", "poses", shutil.which("ns-process-data")),
        ("ns-train", "train", shutil.which("ns-train")),
        ("ns-eval", "evaluate", shutil.which("ns-eval")),
        ("ns-export", "export", shutil.which("ns-export")),
        ("nvidia-smi", "train (GPU)", shutil.which("nvidia-smi")),
    ]
    missing = 0
    for name, used_by, path in rows:
        if path:
            log.ok(f"{name:<16} [dim]{path}[/dim]")
        else:
            missing += 1
            log.warn(f"{name:<16} not found (needed by {used_by})")
    torch_ok = importlib.util.find_spec("torch") is not None
    if torch_ok:
        import torch  # noqa: PLC0415

        cuda = torch.cuda.is_available()
        (log.ok if cuda else log.warn)(f"torch {torch.__version__} · CUDA available: {cuda}")
    else:
        log.warn("torch not installed (needed for training) — see README › Setup")
    if missing or not torch_ok:
        log.info("Frame extraction and export work without a GPU; training needs CUDA (or use the Colab notebook).")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.check:
        return check_environment()
    try:
        if not args.name:
            raise PipelineError("--name is required.", hints=["e.g. python run.py --video room.mp4 --name room"])
        name = validate_name(args.name)
        if args.video and not args.video.exists():
            raise PipelineError(f"Video not found: {args.video}")
        if args.images and not args.images.is_dir():
            raise PipelineError(f"Image folder not found: {args.images}")

        config = load_config(args.config, args.preset, args.overrides)
        ctx = SceneContext(name=name, config=config, video=args.video, images=args.images, dry_run=args.dry_run)
        only = [s.strip() for s in args.only.split(",")] if args.only else None
        selected = select_stages(only, args.start, args.stop)

        log.console.print(f"[stage]SplatScape {__version__}[/stage] · scene [bold]{name}[/bold] · "
                          f"stages: {', '.join(s.name for s in selected)}" + (" · [warn]DRY RUN[/warn]" if args.dry_run else ""))
        run_pipeline(ctx, selected, force=args.force)
        return 0
    except ConfigError as exc:
        log.console.print(f"[err]Config error:[/err] {exc}")
        return 2
    except PipelineError as exc:
        log.console.print(f"\n[err]✗ {exc}[/err]")
        if exc.hints:
            log.guidance("What to try", exc.hints)
        if exc.docs:
            log.info(f"More help: {exc.docs}")
        return 1
    except KeyboardInterrupt:
        log.console.print("\n[warn]Interrupted.[/warn] Finished stages are cached; re-run the same command to resume.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
