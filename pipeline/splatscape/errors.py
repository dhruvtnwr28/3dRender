"""Pipeline errors that carry human guidance, not just a stack trace."""

from __future__ import annotations


class PipelineError(RuntimeError):
    """A failure the user can act on.

    ``hints`` are printed as a boxed checklist by run.py; keep them concrete
    ("record 1–2 min, move slowly") rather than generic ("check your input").
    """

    def __init__(self, message: str, hints: list[str] | None = None, docs: str | None = None) -> None:
        super().__init__(message)
        self.hints = hints or []
        self.docs = docs


class ToolMissingError(PipelineError):
    """An external program (ffmpeg, colmap, ns-train…) is not installed."""


class CommandError(PipelineError):
    """An external command exited with a non-zero status."""
