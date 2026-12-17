from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from splatscape.gaussians import GaussianCloud  # noqa: E402


@pytest.fixture
def rng() -> np.random.Generator:
    return np.random.default_rng(1234)


def make_cloud(rng: np.random.Generator, n: int = 500, sh_k: int = 15, spread: float = 3.0) -> GaussianCloud:
    q = rng.normal(size=(n, 4)).astype(np.float32)
    return GaussianCloud(
        positions=rng.uniform(-spread, spread, (n, 3)).astype(np.float32),
        scales=rng.uniform(-7, 0, (n, 3)).astype(np.float32),
        rotations_wxyz=q,
        opacities=rng.uniform(-4, 4, n).astype(np.float32),
        sh_dc=rng.uniform(-1.5, 1.5, (n, 3)).astype(np.float32),
        sh_rest=rng.uniform(-0.9, 0.9, (n, sh_k, 3)).astype(np.float32),
    )


@pytest.fixture
def cloud(rng: np.random.Generator) -> GaussianCloud:
    return make_cloud(rng)
