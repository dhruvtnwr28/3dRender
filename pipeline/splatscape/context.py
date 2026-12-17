"""Per-scene working directory layout and persistent state.

results/<name>/
├── frames/              filtered frames fed to COLMAP
├── frames_report.json   sharpness score + keep/drop reason per frame
├── colmap/              ns-process-data output (transforms.json, sparse model)
├── train/               ns-train output (<name>/<method>/latest/config.yml)
├── eval.json            ns-eval output (PSNR / SSIM / LPIPS)
├── export/              splat.ply, <name>.spz, thumb.jpg
├── logs/<stage>.log     full stdout/stderr of every external command
├── state.json           values stages hand to each other (counts, timings…)
├── metrics.json         final report
└── .stages/<stage>.json cache markers (fingerprint + outputs)
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import Config
from .errors import PipelineError

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


def validate_name(name: str) -> str:
    if not NAME_RE.match(name):
        raise PipelineError(
            f"Invalid scene name {name!r}.",
            hints=["Use lowercase letters, digits, '-' or '_' (max 64 chars), e.g. lab1 or my-room."],
        )
    return name


@dataclass
class SceneContext:
    name: str
    config: Config
    video: Path | None = None
    images: Path | None = None
    dry_run: bool = False
    state: dict[str, Any] = field(default_factory=dict)

    # ---- directories ---------------------------------------------------- #
    @property
    def root(self) -> Path:
        return self.config.resolve(self.config.paths.results) / self.name

    @property
    def frames_dir(self) -> Path:
        return self.root / "frames"

    @property
    def colmap_dir(self) -> Path:
        return self.root / "colmap"

    @property
    def train_dir(self) -> Path:
        return self.root / "train"

    @property
    def export_dir(self) -> Path:
        return self.root / "export"

    @property
    def logs_dir(self) -> Path:
        return self.root / "logs"

    @property
    def markers_dir(self) -> Path:
        return self.root / ".stages"

    def log_file(self, stage: str) -> Path:
        return self.logs_dir / f"{stage}.log"

    # ---- state ---------------------------------------------------------- #
    @property
    def state_file(self) -> Path:
        return self.root / "state.json"

    def load_state(self) -> None:
        if self.state_file.exists():
            self.state = json.loads(self.state_file.read_text(encoding="utf-8"))
        # Remember inputs so later runs (e.g. --only train) don't need them again.
        if self.video:
            self.state["input"] = {"type": "video", "path": str(self.video.resolve())}
        elif self.images:
            self.state["input"] = {"type": "images", "path": str(self.images.resolve())}

    def update_state(self, values: dict[str, Any]) -> None:
        self.state.update(values)
        if self.dry_run:
            return
        self.root.mkdir(parents=True, exist_ok=True)
        tmp = self.state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=2, sort_keys=True), encoding="utf-8")
        tmp.replace(self.state_file)

    def input_source(self) -> tuple[str, Path]:
        """('video'|'images', path), from CLI args or a previous run's state."""
        if self.video:
            return "video", self.video
        if self.images:
            return "images", self.images
        saved = self.state.get("input")
        if saved:
            return saved["type"], Path(saved["path"])
        raise PipelineError(
            "No input given for this scene.",
            hints=["Pass --video path/to/clip.mp4 or --images path/to/folder on the first run."],
        )
