from __future__ import annotations

import cv2
import numpy as np

from splatscape.config import BlurConfig, FramesConfig
from splatscape.stages.frames import choose_fps, laplacian_variance, select_frames


def _texture(rng: np.random.Generator) -> np.ndarray:
    return (rng.random((480, 640)) * 255).astype(np.uint8)


def test_blur_lowers_sharpness(rng: np.random.Generator) -> None:
    img = _texture(rng)
    sharp = laplacian_variance(img)
    blurred = laplacian_variance(cv2.GaussianBlur(img, (0, 0), 3))
    assert blurred < sharp * 0.1


def test_sharpness_is_resolution_independent(rng: np.random.Generator) -> None:
    img = cv2.resize(_texture(rng), (320, 240), interpolation=cv2.INTER_NEAREST)
    big = cv2.resize(img, (1280, 960), interpolation=cv2.INTER_NEAREST)
    a, b = laplacian_variance(img), laplacian_variance(big)
    assert 0.2 < a / b < 5


def test_choose_fps_targets_middle_and_clamps() -> None:
    cfg = FramesConfig()
    assert abs(choose_fps(90, cfg) - 2.5) < 1e-9   # 225 frames / 90 s
    assert choose_fps(10, cfg) == cfg.max_fps       # short clip → max fps
    assert choose_fps(600, cfg) == cfg.min_fps      # long clip → min fps
    assert choose_fps(None, cfg) == 2.5


def test_window_keeps_sharpest() -> None:
    scores = [1, 9, 5, 2, 8, 8, 3]
    sel = select_frames(scores, window=2, blur=BlurConfig(enabled=False), max_frames=100)
    assert sel.kept == [1, 2, 4, 6]
    assert sel.reasons[0] == "window"


def test_relative_blur_filter_drops_outliers() -> None:
    scores = [100.0] * 20 + [5.0, 6.0]
    sel = select_frames(scores, window=1, blur=BlurConfig(relative_factor=0.35), max_frames=100)
    assert sel.kept == list(range(20))
    assert sel.reasons[20] == "blurry" and not sel.over_filtered


def test_max_drop_ratio_keeps_sharpest_half() -> None:
    scores = [100.0, 1.0, 1.0, 1.0, 2.0, 1.0, 1.0, 1.0]
    sel = select_frames(scores, window=1, blur=BlurConfig(method="absolute", absolute_threshold=50, max_drop_ratio=0.5), max_frames=100)
    assert sel.over_filtered and len(sel.kept) == 4 and 0 in sel.kept and 4 in sel.kept


def test_cap_subsamples_uniformly() -> None:
    sel = select_frames([10.0] * 1000, window=1, blur=BlurConfig(enabled=False), max_frames=300)
    assert len(sel.kept) == 300 and sel.kept[0] == 0 and sel.kept[-1] == 999
