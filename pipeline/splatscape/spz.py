"""Pure-numpy writer/reader for Niantic's SPZ format (version 3, gzip).

Why SPZ (see docs/decisions.md): it is ~10x smaller than .ply, keeps
spherical harmonics, is an open spec (github.com/nianticlabs/spz) and is
read natively by Spark, PlayCanvas/SuperSplat and GaussianSplats3D.

We write version 3 (single gzip stream) rather than version 4 (zstd, 2025)
because every SPZ reader understands v3; Spark also reads v4.

Layout after gunzip — a 16-byte header, then attribute blocks back to back:

    header      magic "NGSP" (0x5053474e), version=3, numPoints,
                shDegree u8, fractionalBits u8, flags u8, reserved u8
    positions   N × 3 × 24-bit signed fixed point (value × 2^fractionalBits)
    alphas      N × u8   sigmoid(opacity) × 255
    colors      N × 3 u8 dc × (0.15 × 255) + 127.5
    scales      N × 3 u8 (log_scale + 10) × 16
    rotations   N × u32  "smallest three": index of the largest |component|
                (2 bits) + three 10-bit values (sign bit + 9-bit magnitude
                scaled by 1/sqrt(2)); the largest is rebuilt from unit length
    sh          N × K × 3 u8, coefficient-major, quantised to 5 bits (degree 1)
                and 4 bits (degree 2–3) to help gzip

Every constant mirrors nianticlabs/spz src/cc/load-spz.cc so files decode
identically in the reference library and in Spark's Rust decoder.

Coordinates are stored as-is (no axis conversion), the same as Spark's own
ply→spz converter; the viewer applies the per-scene rotation from
scenes.json, so .ply and .spz versions of a scene look identical.
"""

from __future__ import annotations

import gzip
import struct
from pathlib import Path

import numpy as np

from .gaussians import SH_REST_PER_DEGREE, GaussianCloud

MAGIC = 0x5053474E
VERSION = 3
COLOR_SCALE = 0.15
SQRT1_2 = 0.707106781186547524401
FLAG_ANTIALIASED = 0x1
HEADER = struct.Struct("<IIIBBBB")


def _to_u8(x: np.ndarray) -> np.ndarray:
    return np.clip(np.round(x), 0, 255).astype(np.uint8)


def _quantize_sh(x: np.ndarray, bits: int) -> np.ndarray:
    bucket = 1 << (8 - bits)
    q = np.round(x * 128.0).astype(np.int32) + 128
    q = (q + bucket // 2) // bucket * bucket
    return np.clip(q, 0, 255).astype(np.uint8)


def _pick_fractional_bits(positions: np.ndarray, preferred: int = 12) -> int:
    """12 bits ≈ 0.25 mm at metre scale; lower it if the scene is very large."""
    max_abs = float(np.abs(positions).max()) if positions.size else 0.0
    bits = preferred
    while bits > 0 and max_abs * (1 << bits) >= (1 << 23) - 1:
        bits -= 1
    return bits


def _pack_rotations(rot_wxyz: np.ndarray) -> np.ndarray:
    q = rot_wxyz[:, [1, 2, 3, 0]].astype(np.float64)  # SPZ uses x y z w
    norm = np.linalg.norm(q, axis=1, keepdims=True)
    norm[norm == 0] = 1.0
    q = q / norm
    n = q.shape[0]
    largest = np.argmax(np.abs(q), axis=1)
    negate = q[np.arange(n), largest] < 0
    comp = largest.astype(np.uint32)
    for i in range(4):
        use = largest != i
        negbit = ((q[:, i] < 0) ^ negate).astype(np.uint32)
        mag = np.minimum((511.0 * (np.abs(q[:, i]) / SQRT1_2) + 0.5).astype(np.uint32), 511)
        packed = (comp << 10) | (negbit << 9) | mag
        comp = np.where(use, packed, comp)
    return comp.astype("<u4")


def _unpack_rotations(comp: np.ndarray) -> np.ndarray:
    comp = comp.astype(np.uint32)
    n = comp.shape[0]
    largest = (comp >> 30).astype(np.int64)
    q = np.zeros((n, 4), np.float64)
    rem = comp.copy()
    for j in range(3, -1, -1):
        use = largest != j
        mag = (rem & 511).astype(np.float64)
        sign = ((rem >> 9) & 1).astype(bool)
        v = SQRT1_2 * mag / 511.0
        v = np.where(sign, -v, v)
        q[:, j] = np.where(use, v, 0.0)
        rem = np.where(use, rem >> 10, rem)
    q[np.arange(n), largest] = np.sqrt(np.maximum(0.0, 1.0 - np.sum(q * q, axis=1)))
    return q[:, [3, 0, 1, 2]].astype(np.float32)  # back to w x y z


def encode_spz(cloud: GaussianCloud, antialiased: bool = False, sh1_bits: int = 5, sh_rest_bits: int = 4) -> bytes:
    n = len(cloud)
    degree = cloud.sh_degree
    if degree > 3:
        raise ValueError("SPZ v3 supports SH degree ≤ 3")
    frac = _pick_fractional_bits(cloud.positions)

    fixed = np.round(cloud.positions.astype(np.float64) * (1 << frac)).astype("<i4")
    positions = fixed.view(np.uint8).reshape(n, 3, 4)[:, :, :3]  # low 3 bytes, little-endian

    alphas = _to_u8(cloud.alphas() * 255.0)
    colors = _to_u8(cloud.sh_dc.astype(np.float64) * (COLOR_SCALE * 255.0) + 0.5 * 255.0)
    scales = _to_u8((cloud.scales.astype(np.float64) + 10.0) * 16.0)
    rotations = _pack_rotations(cloud.rotations_wxyz)

    parts = [
        HEADER.pack(MAGIC, VERSION, n, degree, frac, FLAG_ANTIALIASED if antialiased else 0, 0),
        np.ascontiguousarray(positions).tobytes(),
        alphas.tobytes(),
        colors.tobytes(),
        scales.tobytes(),
        rotations.tobytes(),
    ]
    if degree > 0:
        sh = cloud.sh_rest.astype(np.float64)  # (N, K, 3)
        out = np.empty(sh.shape, np.uint8)
        out[:, :3, :] = _quantize_sh(sh[:, :3, :], sh1_bits)
        if sh.shape[1] > 3:
            out[:, 3:, :] = _quantize_sh(sh[:, 3:, :], sh_rest_bits)
        parts.append(out.tobytes())

    return gzip.compress(b"".join(parts), compresslevel=9, mtime=0)


def decode_spz(blob: bytes) -> tuple[GaussianCloud, dict[str, int]]:
    """Decode a v2/v3 SPZ (used by tests and `inspect`; the browser uses Spark)."""
    raw = gzip.decompress(blob)
    magic, version, n, degree, frac, flags, _ = HEADER.unpack_from(raw, 0)
    if magic != MAGIC:
        raise ValueError("Not an SPZ file (bad magic)")
    if version not in (2, 3):
        raise ValueError(f"decode_spz supports versions 2–3, got {version}")
    off = HEADER.size

    def take(size: int) -> np.ndarray:
        nonlocal off
        chunk = np.frombuffer(raw, dtype=np.uint8, count=size, offset=off)
        off += size
        return chunk

    pos_bytes = take(n * 9).reshape(n, 3, 3).astype(np.int32)
    fixed = pos_bytes[:, :, 0] | (pos_bytes[:, :, 1] << 8) | (pos_bytes[:, :, 2] << 16)
    fixed = np.where(fixed & 0x800000, fixed - (1 << 24), fixed)
    positions = (fixed / float(1 << frac)).astype(np.float32)

    alphas = take(n).astype(np.float64) / 255.0
    alphas = np.clip(alphas, 1e-6, 1 - 1e-6)
    opacities = np.log(alphas / (1 - alphas)).astype(np.float32)
    colors = ((take(n * 3).reshape(n, 3) / 255.0 - 0.5) / COLOR_SCALE).astype(np.float32)
    scales = (take(n * 3).reshape(n, 3) / 16.0 - 10.0).astype(np.float32)

    if version >= 3:
        rot = _unpack_rotations(take(n * 4).view("<u4"))
    else:
        xyz = take(n * 3).reshape(n, 3) / 127.5 - 1.0
        w = np.sqrt(np.maximum(0.0, 1.0 - np.sum(xyz * xyz, axis=1)))
        rot = np.concatenate([w[:, None], xyz], axis=1).astype(np.float32)

    k = SH_REST_PER_DEGREE[degree]
    sh_rest = ((take(n * k * 3).reshape(n, k, 3).astype(np.float32) - 128.0) / 128.0) if k else np.zeros((n, 0, 3), np.float32)

    cloud = GaussianCloud(positions, scales, rot, opacities, colors, sh_rest)
    return cloud, {"version": version, "num_points": n, "sh_degree": degree, "fractional_bits": frac, "flags": flags}


def write_spz(path: Path, cloud: GaussianCloud, antialiased: bool = False) -> int:
    blob = encode_spz(cloud, antialiased=antialiased)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(blob)
    return len(blob)
