#!/usr/bin/env python3
"""Generate a procedural demo splat so the web viewer works with zero training.

It also exercises the exact export path real scenes use
(3DGS .ply → GaussianCloud → .spz) and publishes it to scenes.json.

    python scripts/make_demo_scene.py            # → web/public/scenes/demo/
    python scripts/make_demo_scene.py --count 300000
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from splatscape.config import load_config  # noqa: E402
from splatscape.gaussians import GaussianCloud, write_gaussian_ply  # noqa: E402
from splatscape.manifest import upsert_scene  # noqa: E402
from splatscape.stages.export import ply_to_spz  # noqa: E402

SH_C0 = 0.28209479177387814  # colour = 0.5 + SH_C0 * f_dc


def rgb_to_dc(rgb: np.ndarray) -> np.ndarray:
    return (rgb - 0.5) / SH_C0


def logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def random_quats(rng: np.random.Generator, n: int) -> np.ndarray:
    q = rng.normal(size=(n, 4))
    return (q / np.linalg.norm(q, axis=1, keepdims=True)).astype(np.float32)


def galaxy(rng: np.random.Generator, n: int) -> GaussianCloud:
    """A three-armed spiral galaxy in the XZ plane (Y up), plus a core and a star shell."""
    n_core, n_stars = n // 8, n // 12
    n_arm = n - n_core - n_stars

    # Arms: logarithmic-ish spiral with scatter that shrinks towards the edge.
    r = rng.exponential(0.55, n_arm).clip(0.05, 2.6)
    arm = rng.integers(0, 3, n_arm)
    theta = arm * (2 * np.pi / 3) + r * 2.6 + rng.normal(0, 0.28 / (0.6 + r), n_arm)
    x, z = r * np.cos(theta), r * np.sin(theta)
    y = rng.normal(0, 0.05 * np.exp(-r * 0.8), n_arm)
    arm_pos = np.stack([x, y, z], 1) + rng.normal(0, 0.035, (n_arm, 3)) * np.array([1, 0.3, 1])
    t = (r / 2.6)[:, None]
    inner, outer = np.array([1.0, 0.72, 0.42]), np.array([0.35, 0.5, 1.0])
    arm_rgb = inner * (1 - t) + outer * t
    hii = rng.random(n_arm) < 0.06  # pink star-forming knots
    arm_rgb[hii] = np.array([1.0, 0.35, 0.62])
    arm_rgb = np.clip(arm_rgb + rng.normal(0, 0.06, arm_rgb.shape), 0, 1)
    arm_scale = np.log(rng.uniform(0.006, 0.026, (n_arm, 3)))
    arm_alpha = rng.uniform(0.25, 0.85, n_arm)

    # Core: dense warm ellipsoid.
    core_pos = rng.normal(0, 1, (n_core, 3)) * np.array([0.22, 0.09, 0.22])
    core_rgb = np.clip(np.array([1.0, 0.86, 0.62]) + rng.normal(0, 0.05, (n_core, 3)), 0, 1)
    core_scale = np.log(rng.uniform(0.008, 0.03, (n_core, 3)))
    core_alpha = rng.uniform(0.3, 0.9, n_core)

    # Background stars on a large shell.
    d = rng.normal(size=(n_stars, 3))
    star_pos = d / np.linalg.norm(d, axis=1, keepdims=True) * rng.uniform(16, 24, (n_stars, 1))
    star_rgb = np.clip(rng.uniform(0.75, 1.0, (n_stars, 3)) * np.array([0.95, 0.97, 1.0]), 0, 1)
    star_scale = np.log(np.repeat(rng.uniform(0.02, 0.045, (n_stars, 1)), 3, 1))
    star_alpha = rng.uniform(0.5, 1.0, n_stars)

    pos = np.concatenate([arm_pos, core_pos, star_pos]).astype(np.float32)
    rgb = np.concatenate([arm_rgb, core_rgb, star_rgb])
    scales = np.concatenate([arm_scale, core_scale, star_scale]).astype(np.float32)
    alpha = np.concatenate([arm_alpha, core_alpha, star_alpha])

    # A little degree-1 spherical harmonic so colour shifts with view angle,
    # which also exercises the SH path in the encoder and the viewer.
    sh_rest = rng.normal(0, 0.06, (len(pos), 3, 3)).astype(np.float32)

    return GaussianCloud(
        positions=pos,
        scales=scales,
        rotations_wxyz=random_quats(rng, len(pos)),
        opacities=logit(alpha).astype(np.float32),
        sh_dc=rgb_to_dc(rgb).astype(np.float32),
        sh_rest=sh_rest,
    )


def render_thumbnail(cloud: GaussianCloud, out: Path, size: tuple[int, int] = (640, 400)) -> None:
    """Cheap point-splat preview: perspective projection + additive glow."""
    w, h = size
    eye, target = np.array([0.0, 1.45, 3.1]), np.zeros(3)
    fwd = target - eye
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, [0, 1, 0])
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    rel = cloud.positions - eye
    cam = np.stack([rel @ right, rel @ up, rel @ fwd], 1)
    vis = cam[:, 2] > 0.1
    f = 0.5 * h / np.tan(np.radians(55) / 2)
    u = (w / 2 + f * cam[vis, 0] / cam[vis, 2]).astype(int)
    v = (h / 2 - f * cam[vis, 1] / cam[vis, 2]).astype(int)
    inside = (u >= 0) & (u < w) & (v >= 0) & (v < h)
    rgb = np.clip(0.5 + SH_C0 * cloud.sh_dc[vis][inside], 0, 1)
    a = (1 / (1 + np.exp(-cloud.opacities[vis][inside])))[:, None]
    acc = np.zeros((h, w, 3), np.float32)
    np.add.at(acc, (v[inside], u[inside]), (rgb * a * 0.55)[:, ::-1])  # BGR
    sharp = np.clip(acc, 0, 1)
    glow = cv2.GaussianBlur(cv2.resize(sharp, (w // 4, h // 4), interpolation=cv2.INTER_AREA), (0, 0), 3)
    glow = cv2.resize(glow, (w, h), interpolation=cv2.INTER_LINEAR)
    img = np.clip((sharp * 0.9 + glow * 2.2) * 255, 0, 255).astype(np.uint8)
    bg = np.full_like(img, (18, 12, 10))  # deep blue-black, BGR
    img = cv2.add(img, bg)
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), img, [cv2.IMWRITE_JPEG_QUALITY, 88])


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--count", type=int, default=160_000)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--id", default="demo")
    args = p.parse_args()

    cfg = load_config()
    out_dir = cfg.resolve(cfg.paths.web_scenes) / args.id
    work = cfg.resolve(cfg.paths.results) / args.id / "export"

    cloud = galaxy(np.random.default_rng(args.seed), args.count)
    ply = work / "splat.ply"
    write_gaussian_ply(ply, cloud)
    stats = ply_to_spz(ply, out_dir / f"{args.id}.spz", max_sh_degree=1, prune_min_opacity=0.004)
    render_thumbnail(cloud, out_dir / "thumb.jpg")

    upsert_scene(
        cfg.resolve(cfg.paths.manifest),
        {
            "id": args.id,
            "title": "Spiral Nebula (procedural demo)",
            "description": "Generated by scripts/make_demo_scene.py — no training needed. Use it to test the viewer.",
            "url": f"scenes/{args.id}/{args.id}.spz",
            "thumbnail": f"scenes/{args.id}/thumb.jpg",
            "format": "spz",
            "sizeBytes": stats["spz_bytes"],
            "gaussianCount": stats["gaussians_exported"],
            "createdAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "transform": {"rotation": [0, 0, 0], "position": [0, 0, 0], "scale": 1},
            "framing": stats["framing"],
            "camera": {"position": [0, 1.45, 3.1], "target": [0, 0, 0], "fov": 55},
            "metrics": None,
        },
    )
    print(f"demo: {stats['gaussians_exported']:,} Gaussians · ply {stats['ply_bytes'] / 1e6:.1f} MB → "
          f"spz {stats['spz_bytes'] / 1e6:.2f} MB ({stats['compression_ratio']}×) → {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
