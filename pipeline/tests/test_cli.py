"""End-to-end CLI checks that run without a GPU (frames stage + dry runs)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import run

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


def _make_video(path: Path, seconds: int = 24) -> None:
    # A moving test pattern; the second half is heavily blurred to exercise the filter.
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size=960x540:rate=30:duration={seconds}",
         "-vf", f"boxblur=enable='between(t,{seconds - 4},{seconds})':luma_radius=12:luma_power=3",
         "-pix_fmt", "yuv420p", str(path)],
        check=True,
    )


@needs_ffmpeg
def test_frames_stage_and_cache(tmp_path: Path) -> None:
    video = tmp_path / "clip.mp4"
    _make_video(video)
    args = ["--video", str(video), "--name", "clip", "--only", "frames",
            "--set", f"paths.results={tmp_path / 'results'}", "--set", "frames.target_frames=[40,60]"]
    assert run.main(args) == 0
    root = tmp_path / "results" / "clip"
    frames = sorted((root / "frames").glob("*.jpg"))
    report = json.loads((root / "frames_report.json").read_text())
    assert 40 <= len(frames) <= 60
    assert frames[0].name == "frame_00001.jpg"
    blurry = [f for f in report["frames"] if f["reason"] == "blurry"]
    assert blurry, "the blurred tail should be filtered out"
    state = json.loads((root / "state.json").read_text())
    assert state["frames"]["kept"] == len(frames)

    marker = root / ".stages" / "frames.json"
    stamp = marker.stat().st_mtime_ns
    assert run.main(args) == 0          # second run is cached
    assert marker.stat().st_mtime_ns == stamp


def test_dry_run_prints_full_plan(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"not really a video")
    code = run.main(["--video", str(video), "--name", "plan", "--dry-run", "--set", f"paths.results={tmp_path}"])
    out = capsys.readouterr().out
    assert code == 0
    for tool in ("ffmpeg", "ns-process-data", "ns-train", "ns-eval", "ns-export"):
        assert tool in out


def test_bad_name_is_rejected() -> None:
    assert run.main(["--name", "Bad Name!", "--dry-run"]) == 1


def test_missing_upstream_is_explained(tmp_path: Path) -> None:
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"x")
    assert run.main(["--video", str(video), "--name", "x", "--only", "export", "--set", f"paths.results={tmp_path}"]) == 1
