"""Executes stages in order with caching, isolation checks and timing."""

from __future__ import annotations

import time

from . import log
from .context import SceneContext
from .errors import PipelineError
from .stages import STAGE_NAMES, STAGES, Stage


def select_stages(only: list[str] | None, start: str | None, stop: str | None) -> list[Stage]:
    for name in [*(only or []), start, stop]:
        if name and name not in STAGE_NAMES:
            raise PipelineError(f"Unknown stage {name!r}. Stages: {', '.join(STAGE_NAMES)}")
    if only:
        return [s for s in STAGES if s.name in only]
    i0 = STAGE_NAMES.index(start) if start else 0
    i1 = STAGE_NAMES.index(stop) if stop else len(STAGES) - 1
    return STAGES[i0 : i1 + 1]


def run_pipeline(ctx: SceneContext, selected: list[Stage], force: bool = False) -> None:
    ctx.load_state()
    timings: dict[str, float] = dict(ctx.state.get("timings_s", {}))
    upstream = ""
    total = len(selected)
    position = 0
    t_start = time.monotonic()

    for stage in STAGES:
        # Fingerprints chain through *all* stages, so `--only train` reuses the
        # same cache keys as a full run.
        fingerprint = stage.fingerprint(ctx, upstream)
        upstream = fingerprint
        if stage not in selected:
            continue
        position += 1
        log.stage_header(position, total, stage.title)

        if not force and not ctx.dry_run and stage.is_cached(ctx, fingerprint):
            log.skip("up to date (cached) — use --force to redo")
            continue

        missing = [p for p in stage.requires(ctx) if not p.exists()]
        if missing and not ctx.dry_run:
            producer = STAGES[max(0, STAGES.index(stage) - 1)].name
            raise PipelineError(
                f"Stage '{stage.name}' needs outputs from an earlier stage that are missing:",
                hints=[*(str(p) for p in missing), f"Run the earlier stages first, e.g. --from {producer}"],
            )

        stage.invalidate(ctx)
        started = time.monotonic()
        result = stage.run(ctx)
        duration = time.monotonic() - started
        if ctx.dry_run:
            continue
        timings[stage.name] = round(duration, 1)
        ctx.update_state({**result, "timings_s": timings})
        stage.mark_done(ctx, fingerprint, duration)

    if not ctx.dry_run:
        log.console.rule()
        log.ok(f"Done in {log.human_duration(time.monotonic() - t_start)} · results in {ctx.root}")
