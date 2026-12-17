#!/usr/bin/env python3
"""Convert or inspect splat files without running the pipeline.

    python scripts/convert.py scene.ply scene.spz              # ply → spz
    python scripts/convert.py scene.ply scene.spz --sh 1       # smaller file
    python scripts/convert.py --inspect scene.spz              # header + stats

Works with any standard 3DGS .ply (Nerfstudio, the original INRIA code,
Postshot, Polycam exports…), so you can bring in scenes trained elsewhere.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from splatscape.gaussians import read_gaussian_ply  # noqa: E402
from splatscape.spz import decode_spz  # noqa: E402
from splatscape.stages.export import ply_to_spz  # noqa: E402


def inspect(path: Path) -> None:
    if path.suffix == ".spz":
        cloud, header = decode_spz(path.read_bytes())
        print(f"SPZ v{header['version']} · {header['num_points']:,} splats · SH degree {header['sh_degree']} · "
              f"fractional bits {header['fractional_bits']}")
    else:
        cloud = read_gaussian_ply(path)
        print(f"PLY · {len(cloud):,} splats · SH degree {cloud.sh_degree}")
    lo, hi = cloud.bounds()
    alpha = cloud.alphas()
    print(f"size on disk: {path.stat().st_size / 1e6:.2f} MB ({path.stat().st_size / max(len(cloud), 1):.1f} B/splat)")
    print(f"bounds: min {np.round(lo, 3).tolist()}  max {np.round(hi, 3).tolist()}")
    print(f"opacity: median {np.median(alpha):.3f}, {np.mean(alpha < 0.004) * 100:.1f}% nearly transparent")
    print(f"scale (std-dev): median {np.median(np.exp(cloud.scales)):.4f}")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("input", type=Path)
    p.add_argument("output", type=Path, nargs="?")
    p.add_argument("--sh", type=int, default=3, help="max SH degree to keep (0–3)")
    p.add_argument("--min-opacity", type=float, default=0.004)
    p.add_argument("--inspect", action="store_true")
    args = p.parse_args()

    if args.inspect or args.output is None:
        inspect(args.input)
        return 0
    stats = ply_to_spz(args.input, args.output, args.sh, args.min_opacity)
    print(f"{stats['gaussians_exported']:,} splats · {stats['ply_bytes'] / 1e6:.1f} MB → "
          f"{stats['spz_bytes'] / 1e6:.2f} MB ({stats['compression_ratio']}× smaller) → {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
