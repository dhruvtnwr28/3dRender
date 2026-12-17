from __future__ import annotations

import gzip
import struct
from pathlib import Path

import numpy as np

from splatscape.gaussians import GaussianCloud, read_gaussian_ply, write_gaussian_ply
from splatscape.spz import _pack_rotations, _unpack_rotations, decode_spz, encode_spz
from splatscape.stages.export import compress_cloud, ply_to_spz

from conftest import make_cloud


def _unit(q: np.ndarray) -> np.ndarray:
    return q / np.linalg.norm(q, axis=1, keepdims=True)


def test_header_is_spz_v3(cloud: GaussianCloud) -> None:
    raw = gzip.decompress(encode_spz(cloud))
    magic, version, n, degree, frac, flags, reserved = struct.unpack_from("<IIIBBBB", raw)
    assert magic == 0x5053474E
    assert raw[:4] == b"NGSP"
    assert (version, n, degree, frac, flags, reserved) == (3, len(cloud), 3, 12, 0, 0)
    # header + positions + alpha + rgb + scales + quats + SH(degree 3)
    assert len(raw) == 16 + len(cloud) * (9 + 1 + 3 + 3 + 4 + 45)


def test_roundtrip_within_quantisation_error(cloud: GaussianCloud) -> None:
    out, header = decode_spz(encode_spz(cloud))
    assert header["num_points"] == len(cloud)
    np.testing.assert_allclose(out.positions, cloud.positions, atol=0.5 / 4096 + 1e-6)
    np.testing.assert_allclose(out.scales, cloud.scales, atol=1 / 32 + 1e-5)
    np.testing.assert_allclose(out.alphas(), cloud.alphas(), atol=0.5 / 255 + 1e-4)
    # colour: 8-bit over a ±(127.5 / (0.15·255)) ≈ ±3.33 range
    np.testing.assert_allclose(out.sh_dc, cloud.sh_dc, atol=0.5 / (0.15 * 255) + 1e-5)
    # SH: degree-1 quantised to 5 bits (bucket 8/128), others to 4 bits (16/128)
    np.testing.assert_allclose(out.sh_rest[:, :3], cloud.sh_rest[:, :3], atol=4 / 128 + 1 / 128)
    np.testing.assert_allclose(out.sh_rest[:, 3:], cloud.sh_rest[:, 3:], atol=8 / 128 + 1 / 128)
    # Rotations: same rotation up to sign (q and -q are identical)
    dots = np.abs(np.sum(_unit(out.rotations_wxyz) * _unit(cloud.rotations_wxyz), axis=1))
    assert dots.min() > 0.9995


def test_quaternion_edge_cases() -> None:
    q = np.array(
        [
            [1, 0, 0, 0],          # identity
            [-1, 0, 0, 0],         # same rotation, negative w
            [0, 0, 0, -1],         # largest component negative
            [0.5, 0.5, 0.5, 0.5],  # four-way tie
            [0, 0.7071068, 0, 0.7071068],
            [0.1, -0.2, 0.3, -0.9],
        ],
        dtype=np.float32,
    )
    back = _unpack_rotations(_pack_rotations(q))
    dots = np.abs(np.sum(_unit(back) * _unit(q), axis=1))
    assert dots.min() > 0.9995


def test_large_scene_lowers_fractional_bits(rng: np.random.Generator) -> None:
    big = make_cloud(rng, n=50, spread=5000.0)
    out, header = decode_spz(encode_spz(big))
    assert header["fractional_bits"] < 12
    np.testing.assert_allclose(out.positions, big.positions, atol=0.5 / (1 << header["fractional_bits"]) + 1e-3)


def test_sh_degree_zero(rng: np.random.Generator) -> None:
    c = make_cloud(rng, sh_k=0)
    out, header = decode_spz(encode_spz(c))
    assert header["sh_degree"] == 0 and out.sh_rest.shape == (len(c), 0, 3)


def test_ply_roundtrip_and_channel_order(tmp_path: Path, cloud: GaussianCloud) -> None:
    path = tmp_path / "s.ply"
    write_gaussian_ply(path, cloud)
    back = read_gaussian_ply(path)
    np.testing.assert_array_equal(back.sh_rest, cloud.sh_rest)
    np.testing.assert_array_equal(back.rotations_wxyz, cloud.rotations_wxyz)
    # f_rest is channel-major on disk: f_rest_0 is red coef 0, f_rest_15 is green coef 0
    header_len = path.read_bytes().index(b"end_header\n") + len(b"end_header\n")
    first = np.frombuffer(path.read_bytes()[header_len:], dtype="<f4", count=9 + 45)
    assert first[9] == cloud.sh_rest[0, 0, 0] and first[9 + 15] == cloud.sh_rest[0, 0, 1]


def test_compress_prunes_and_limits_sh(cloud: GaussianCloud) -> None:
    cloud.opacities[:10] = -12.0          # invisible
    cloud.positions[10, 0] = np.nan       # broken
    small, counts = compress_cloud(cloud, max_sh_degree=1, prune_min_opacity=0.004)
    assert counts["transparent"] == 10 and counts["non_finite"] == 1
    assert len(small) == len(cloud) - 11 and small.sh_degree == 1


def test_ply_to_spz_reports_sizes(tmp_path: Path, cloud: GaussianCloud) -> None:
    write_gaussian_ply(tmp_path / "s.ply", cloud)
    stats = ply_to_spz(tmp_path / "s.ply", tmp_path / "s.spz")
    assert stats["spz_bytes"] < stats["ply_bytes"] / 3
    assert stats["framing"]["radius"] > 0
