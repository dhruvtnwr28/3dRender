"""Running external tools with live progress and a full log on disk."""

from __future__ import annotations

import io
import os
import shlex
import shutil
import subprocess
import time
from collections import deque
from pathlib import Path
from typing import cast

from .errors import CommandError, ToolMissingError
from .log import console

INSTALL_HINTS: dict[str, list[str]] = {
    "ffmpeg": [
        "Ubuntu/Colab: sudo apt-get install -y ffmpeg",
        "macOS: brew install ffmpeg",
        "Windows: winget install Gyan.FFmpeg (then reopen the terminal)",
    ],
    "ffprobe": ["ffprobe ships with ffmpeg — install ffmpeg (see above)."],
    "colmap": [
        "Ubuntu/Colab: sudo apt-get install -y colmap   (CPU build → use --preset colab)",
        "conda: conda install -c conda-forge colmap",
        "Windows: download the CUDA build from github.com/colmap/colmap/releases and add it to PATH",
    ],
    "ns-process-data": ["pip install -r pipeline/requirements-train.txt  (see README › Setup)"],
    "ns-train": ["pip install -r pipeline/requirements-train.txt  (see README › Setup)"],
    "ns-eval": ["pip install -r pipeline/requirements-train.txt  (see README › Setup)"],
    "ns-export": ["pip install -r pipeline/requirements-train.txt  (see README › Setup)"],
}


def require_tool(name: str) -> str:
    path = shutil.which(name)
    if path is None:
        raise ToolMissingError(
            f"'{name}' was not found on PATH.",
            hints=INSTALL_HINTS.get(name, [f"Install {name} and make sure it is on PATH."]),
            docs="TROUBLESHOOTING.md",
        )
    return path


def _quote(arg: str) -> str:
    # Prefer "..." for args that contain single quotes (ffmpeg filter expressions)
    # so the printed command stays copy-pasteable and readable.
    if "'" in arg and not any(c in arg for c in '"$`\\'):
        return f'"{arg}"'
    return shlex.quote(arg)


def format_cmd(cmd: list[str]) -> str:
    return " ".join(_quote(str(c)) for c in cmd)


def run(
    cmd: list[str],
    *,
    log_file: Path,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    dry_run: bool = False,
    label: str | None = None,
) -> float:
    """Run ``cmd``, stream output to ``log_file`` and a one-line live status.

    Returns the wall-clock duration in seconds. Raises CommandError with the
    last lines of output if the process fails.
    """
    printable = format_cmd(cmd)
    console.print(f"  [cmd]$ {printable}[/cmd]")
    if dry_run:
        return 0.0

    require_tool(cmd[0])
    log_file.parent.mkdir(parents=True, exist_ok=True)
    tail: deque[str] = deque(maxlen=40)
    start = time.monotonic()
    merged_env = {**os.environ, **(env or {}), "PYTHONUNBUFFERED": "1"}

    with log_file.open("ab") as log, console.status(label or "running…", spinner="dots") as status:
        log.write(f"\n$ {printable}\n".encode())
        proc = subprocess.Popen(
            [str(c) for c in cmd],
            cwd=str(cwd) if cwd else None,
            env=merged_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        assert proc.stdout is not None
        stream = cast(io.BufferedReader, proc.stdout)  # unbuffered-ish reads keep the live status responsive
        buf = b""
        # Progress bars (tqdm/rich) redraw with \r, so split on both \r and \n.
        while True:
            chunk = stream.read1(4096)
            if not chunk:
                break
            log.write(chunk)
            buf += chunk
            parts = buf.replace(b"\r", b"\n").split(b"\n")
            buf = parts.pop()
            for raw in parts:
                line = raw.decode(errors="replace").strip()
                if line:
                    tail.append(line)
                    elapsed = time.monotonic() - start
                    status.update(f"[dim]{elapsed:5.0f}s[/dim] {(label + ' · ') if label else ''}{line[:110]}")
        code = proc.wait()

    duration = time.monotonic() - start
    if code != 0:
        last = "\n".join(list(tail)[-15:])
        raise CommandError(
            f"Command failed with exit code {code}: {cmd[0]}\n--- last output ---\n{last}",
            hints=[f"Full log: {log_file}", "See TROUBLESHOOTING.md for common fixes."],
        )
    return duration
