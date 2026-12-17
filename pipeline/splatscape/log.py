"""Console output helpers (rich) shared by every stage."""

from __future__ import annotations

from rich.console import Console
from rich.panel import Panel
from rich.theme import Theme

console = Console(
    theme=Theme(
        {
            "stage": "bold cyan",
            "ok": "bold green",
            "warn": "bold yellow",
            "err": "bold red",
            "dim": "grey58",
            "cmd": "magenta",
        }
    ),
    highlight=False,
)


def stage_header(index: int, total: int, title: str) -> None:
    console.rule(f"[stage]{index}/{total} · {title}[/stage]", align="left")


def info(msg: str) -> None:
    console.print(f"  {msg}")


def ok(msg: str) -> None:
    console.print(f"  [ok]✓[/ok] {msg}")


def warn(msg: str) -> None:
    console.print(f"  [warn]![/warn] {msg}")


def skip(msg: str) -> None:
    console.print(f"  [dim]↷ {msg}[/dim]")


def guidance(title: str, lines: list[str], style: str = "yellow") -> None:
    """A boxed block of human advice (e.g. how to recapture a video)."""
    body = "\n".join(f"• {line}" for line in lines)
    console.print(Panel(body, title=title, border_style=style, padding=(1, 2)))


def human_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if abs(n) < 1024 or unit == "GB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024
    return f"{n:.1f} GB"


def human_duration(seconds: float) -> str:
    seconds = int(round(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m:02d}m"
    if m:
        return f"{m}m {s:02d}s"
    return f"{s}s"
