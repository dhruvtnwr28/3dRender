"""Typed configuration loading.

The YAML files in ``pipeline/config`` map 1:1 onto the dataclasses below.
Unknown keys are rejected, so a typo like ``iteratons`` fails loudly instead
of silently using the default.

Load order (later wins):
    config/default.yaml  →  --preset files  →  --set key=value overrides
"""

from __future__ import annotations

import dataclasses
import typing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml

PIPELINE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = PIPELINE_DIR.parent
CONFIG_DIR = PIPELINE_DIR / "config"
DEFAULT_CONFIG = CONFIG_DIR / "default.yaml"
PRESET_DIR = CONFIG_DIR / "presets"


class ConfigError(ValueError):
    """Raised for invalid configuration files or overrides."""


@dataclass
class PathsConfig:
    results: str = "results"
    web_scenes: str = "web/public/scenes"
    manifest: str = "web/public/scenes/scenes.json"


@dataclass
class BlurConfig:
    enabled: bool = True
    method: Literal["relative", "absolute"] = "relative"
    relative_factor: float = 0.35
    absolute_threshold: float = 100.0
    max_drop_ratio: float = 0.5


@dataclass
class FramesConfig:
    min_fps: float = 2.0
    max_fps: float = 3.0
    target_frames: list[int] = field(default_factory=lambda: [150, 300])
    oversample: int = 2
    max_resolution: int = 1600
    jpeg_quality: int = 95
    blur: BlurConfig = field(default_factory=BlurConfig)
    filter_image_inputs: bool = False


@dataclass
class PosesConfig:
    backend: Literal["colmap", "mast3r"] = "colmap"
    matching: Literal["sequential", "exhaustive", "vocab_tree"] = "sequential"
    sfm_tool: Literal["colmap", "hloc"] = "colmap"
    gpu: bool = True
    num_downscales: int = 2
    min_registered_ratio: float = 0.7
    extra_args: list[str] = field(default_factory=list)


@dataclass
class TrainConfig:
    backend: Literal["nerfstudio"] = "nerfstudio"
    method: Literal["splatfacto", "splatfacto-big"] = "splatfacto"
    iterations: int = 30000
    sh_degree: int = 3
    densify_grad_thresh: float = 0.0008
    cull_alpha_thresh: float = 0.1
    stop_split_at: int = 15000
    eval_interval: int = 8
    cache_images: Literal["gpu", "cpu"] = "gpu"
    vis: Literal["tensorboard", "viewer", "wandb"] = "tensorboard"
    extra_args: list[str] = field(default_factory=list)


@dataclass
class EvaluateConfig:
    enabled: bool = True


@dataclass
class ExportConfig:
    format: Literal["spz"] = "spz"
    max_sh_degree: int = 3
    prune_min_opacity: float = 0.004
    keep_ply: bool = True


@dataclass
class PublishConfig:
    enabled: bool = True
    copy_to_web: bool = True
    rotation: list[float] = field(default_factory=lambda: [-90.0, 0.0, 0.0])
    base_url: str | None = None


@dataclass
class Config:
    paths: PathsConfig = field(default_factory=PathsConfig)
    frames: FramesConfig = field(default_factory=FramesConfig)
    poses: PosesConfig = field(default_factory=PosesConfig)
    train: TrainConfig = field(default_factory=TrainConfig)
    evaluate: EvaluateConfig = field(default_factory=EvaluateConfig)
    export: ExportConfig = field(default_factory=ExportConfig)
    publish: PublishConfig = field(default_factory=PublishConfig)

    def resolve(self, relative: str) -> Path:
        """Resolve a config path against the repository root."""
        p = Path(relative).expanduser()
        return p if p.is_absolute() else (REPO_ROOT / p).resolve()

    def section(self, name: str) -> dict[str, Any]:
        """A plain-dict view of one section (used for cache fingerprints)."""
        return dataclasses.asdict(getattr(self, name))

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


# --------------------------------------------------------------------------- #
# Building dataclasses from dicts
# --------------------------------------------------------------------------- #


def _build(cls: type, data: dict[str, Any], where: str) -> Any:
    if not isinstance(data, dict):
        raise ConfigError(f"{where or 'config'}: expected a mapping, got {type(data).__name__}")
    hints = typing.get_type_hints(cls)
    known = {f.name for f in dataclasses.fields(cls)}
    unknown = set(data) - known
    if unknown:
        raise ConfigError(f"{where or 'config'}: unknown key(s) {sorted(unknown)}; valid keys: {sorted(known)}")
    kwargs: dict[str, Any] = {}
    for name, value in data.items():
        hint = hints[name]
        path = f"{where}.{name}" if where else name
        if dataclasses.is_dataclass(hint):
            kwargs[name] = _build(hint, value or {}, path)  # type: ignore[arg-type]
        else:
            kwargs[name] = _check_value(hint, value, path)
    return cls(**kwargs)


def _check_value(hint: Any, value: Any, where: str) -> Any:
    origin = typing.get_origin(hint)
    args = typing.get_args(hint)
    if origin is Literal:
        if value not in args:
            raise ConfigError(f"{where}: {value!r} is not one of {list(args)}")
        return value
    if origin in (typing.Union, getattr(__import__("types"), "UnionType", None)):
        if value is None and type(None) in args:
            return None
        inner = [a for a in args if a is not type(None)]
        return _check_value(inner[0], value, where)
    if origin is list:
        if not isinstance(value, list):
            raise ConfigError(f"{where}: expected a list, got {value!r}")
        return [_check_value(args[0], v, where) for v in value] if args else value
    if hint is float and isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if hint is int and isinstance(value, int) and not isinstance(value, bool):
        return value
    if hint is bool and isinstance(value, bool):
        return value
    if hint is str and isinstance(value, str):
        return value
    if hint in (float, int, bool, str):
        raise ConfigError(f"{where}: expected {hint.__name__}, got {value!r}")
    return value


# --------------------------------------------------------------------------- #
# Loading & merging
# --------------------------------------------------------------------------- #


def _deep_merge(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise ConfigError(f"Config file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: top level must be a mapping")
    return data


def _apply_override(data: dict[str, Any], expr: str) -> None:
    if "=" not in expr:
        raise ConfigError(f"--set expects key=value, got {expr!r}")
    dotted, raw = expr.split("=", 1)
    keys = dotted.strip().split(".")
    value = yaml.safe_load(raw)  # "7000" → int, "false" → bool, "[1,2]" → list
    node = data
    for key in keys[:-1]:
        node = node.setdefault(key, {})
        if not isinstance(node, dict):
            raise ConfigError(f"--set {dotted}: {key} is not a section")
    node[keys[-1]] = value


def available_presets() -> list[str]:
    return sorted(p.stem for p in PRESET_DIR.glob("*.yaml"))


def load_config(
    config_path: Path | None = None,
    presets: list[str] | None = None,
    overrides: list[str] | None = None,
) -> Config:
    data = _read_yaml(config_path or DEFAULT_CONFIG)
    for preset in presets or []:
        preset_path = Path(preset)
        if not preset_path.suffix:
            preset_path = PRESET_DIR / f"{preset}.yaml"
        if not preset_path.exists():
            raise ConfigError(f"Unknown preset {preset!r}. Available: {', '.join(available_presets())}")
        data = _deep_merge(data, _read_yaml(preset_path))
    for expr in overrides or []:
        _apply_override(data, expr)
    config: Config = _build(Config, data, "")
    return config
