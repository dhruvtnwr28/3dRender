"""Ordered stage registry. To add a stage, implement Stage and insert it here."""

from __future__ import annotations

from .base import Stage
from .export import ExportStage
from .frames import FramesStage
from .poses import PosesStage
from .publish import PublishStage, ReportStage
from .train import EvaluateStage, TrainStage

STAGES: list[Stage] = [
    FramesStage(),
    PosesStage(),
    TrainStage(),
    EvaluateStage(),
    ExportStage(),
    ReportStage(),
    PublishStage(),
]

STAGE_NAMES = [s.name for s in STAGES]

__all__ = ["STAGES", "STAGE_NAMES", "Stage"]
