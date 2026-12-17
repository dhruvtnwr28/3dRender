from __future__ import annotations

import json
from pathlib import Path

import pytest

from splatscape.config import ConfigError, load_config
from splatscape.context import SceneContext
from splatscape.manifest import load_manifest, upsert_scene
from splatscape.runner import select_stages
from splatscape.stages import STAGES


def test_defaults_load() -> None:
    cfg = load_config()
    assert cfg.train.method == "splatfacto" and cfg.frames.target_frames == [150, 300]


def test_overrides_are_typed() -> None:
    cfg = load_config(overrides=["train.iterations=7000", "poses.gpu=false", "frames.blur.relative_factor=0.2"])
    assert cfg.train.iterations == 7000 and cfg.poses.gpu is False and cfg.frames.blur.relative_factor == 0.2


def test_presets_layer() -> None:
    cfg = load_config(presets=["colab", "fast"])
    assert cfg.poses.gpu is False and cfg.train.iterations == 7000


@pytest.mark.parametrize("bad", ["train.iteratons=5", "train.method=nerfacto", "train.iterations=lots", "nope"])
def test_bad_overrides_fail_loudly(bad: str) -> None:
    with pytest.raises(ConfigError):
        load_config(overrides=[bad])


def test_upsert_preserves_hand_edits(tmp_path: Path) -> None:
    path = tmp_path / "scenes.json"
    upsert_scene(path, {"id": "a", "title": "A", "url": "scenes/a/a.spz", "sizeBytes": 1})
    data = load_manifest(path)
    data["scenes"][0]["title"] = "My Lab"
    data["scenes"][0]["hotspots"] = [{"id": "h1", "label": "Desk", "position": [0, 0, 0]}]
    path.write_text(json.dumps(data))
    upsert_scene(path, {"id": "a", "title": "A", "url": "scenes/a/a.spz", "sizeBytes": 2})
    upsert_scene(path, {"id": "b", "title": "B", "url": "scenes/b/b.spz"})
    scenes = load_manifest(path)["scenes"]
    assert [s["id"] for s in scenes] == ["b", "a"]
    assert scenes[1]["title"] == "My Lab" and scenes[1]["sizeBytes"] == 2 and len(scenes[1]["hotspots"]) == 1


def _fingerprints(ctx: SceneContext) -> dict[str, str]:
    out, upstream = {}, ""
    for stage in STAGES:
        upstream = stage.fingerprint(ctx, upstream)
        out[stage.name] = upstream
    return out


def test_fingerprint_invalidates_downstream_only(tmp_path: Path) -> None:
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x")
    base = _fingerprints(SceneContext("s", load_config(), video=video))
    changed_export = _fingerprints(SceneContext("s", load_config(overrides=["export.max_sh_degree=1"]), video=video))
    changed_frames = _fingerprints(SceneContext("s", load_config(overrides=["frames.max_resolution=1200"]), video=video))
    assert all(base[s] == changed_export[s] for s in ("frames", "poses", "train", "evaluate"))
    assert base["export"] != changed_export["export"] and base["publish"] != changed_export["publish"]
    assert all(base[s] != changed_frames[s] for s in base)


def test_stage_selection() -> None:
    assert [s.name for s in select_stages(None, "export", None)] == ["export", "report", "publish"]
    assert [s.name for s in select_stages(["train", "frames"], None, None)] == ["frames", "train"]
    assert [s.name for s in select_stages(None, None, "poses")] == ["frames", "poses"]
