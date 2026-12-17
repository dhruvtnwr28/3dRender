"""The Stage contract and its on-disk cache.

A stage is skipped on re-run when:
  1. its marker file exists,
  2. the fingerprint stored in the marker matches the current one, and
  3. every declared output still exists.

The fingerprint hashes the stage's config section *and* the fingerprint of
the stage before it, so changing e.g. ``frames.max_resolution`` invalidates
frames → poses → train → … automatically, while changing only
``export.max_sh_degree`` re-runs just export / report / publish.
"""

from __future__ import annotations

import hashlib
import json
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, ClassVar

from ..context import SceneContext

CACHE_VERSION = 1


class Stage(ABC):
    #: short id used on the CLI (--only frames)
    name: ClassVar[str]
    #: human title for logs
    title: ClassVar[str]
    #: config sections whose values affect this stage's output
    config_sections: ClassVar[tuple[str, ...]] = ()

    # ---- to implement --------------------------------------------------- #
    @abstractmethod
    def outputs(self, ctx: SceneContext) -> list[Path]:
        """Files/dirs that must exist for the stage to count as done."""

    @abstractmethod
    def run(self, ctx: SceneContext) -> dict[str, Any]:
        """Do the work. Return values to merge into ``state.json``."""

    def requires(self, ctx: SceneContext) -> list[Path]:
        """Inputs from earlier stages; checked before running in isolation."""
        return []

    def extra_fingerprint(self, ctx: SceneContext) -> dict[str, Any]:
        """Anything besides config that should invalidate the cache (e.g. input file)."""
        return {}

    # ---- cache ---------------------------------------------------------- #
    def marker(self, ctx: SceneContext) -> Path:
        return ctx.markers_dir / f"{self.name}.json"

    def fingerprint(self, ctx: SceneContext, upstream: str) -> str:
        payload = {
            "v": CACHE_VERSION,
            "stage": self.name,
            "upstream": upstream,
            "config": {s: ctx.config.section(s) for s in self.config_sections},
            "extra": self.extra_fingerprint(ctx),
        }
        blob = json.dumps(payload, sort_keys=True, default=str).encode()
        return hashlib.sha256(blob).hexdigest()[:16]

    def is_cached(self, ctx: SceneContext, fingerprint: str) -> bool:
        marker = self.marker(ctx)
        if not marker.exists():
            return False
        try:
            saved = json.loads(marker.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return False
        return saved.get("fingerprint") == fingerprint and all(p.exists() for p in self.outputs(ctx))

    def mark_done(self, ctx: SceneContext, fingerprint: str, duration_s: float) -> None:
        marker = self.marker(ctx)
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(
            json.dumps(
                {
                    "fingerprint": fingerprint,
                    "completed_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                    "duration_s": round(duration_s, 2),
                    "outputs": [str(p) for p in self.outputs(ctx)],
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    def invalidate(self, ctx: SceneContext) -> None:
        self.marker(ctx).unlink(missing_ok=True)
