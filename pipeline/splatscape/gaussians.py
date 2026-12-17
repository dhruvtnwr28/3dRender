"""In-memory Gaussian cloud + reading/writing the standard 3DGS .ply layout.

The 3DGS .ply (Kerbl et al. 2023, also what Nerfstudio's `ns-export
gaussian-splat` writes) stores one vertex per Gaussian with properties:

    x y z                 centre
    nx ny nz              unused normals (zeros)
    f_dc_0..2             SH degree-0 colour coefficient per RGB channel
    f_rest_0..(3K-1)      higher SH coefficients, *channel-major*:
                          all K red coefs, then K green, then K blue
    opacity               logit(alpha)      → alpha = sigmoid(opacity)
    scale_0..2            log(std-dev)      → size  = exp(scale)
    rot_0..3              quaternion, w x y z (not normalised)

We keep exactly these "raw" (pre-activation) values in memory, because
that is what both training code and the SPZ format expect.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

# Number of non-DC SH coefficients per channel for each degree.
SH_REST_PER_DEGREE = {0: 0, 1: 3, 2: 8, 3: 15, 4: 24}
DEGREE_FOR_REST = {v: k for k, v in SH_REST_PER_DEGREE.items()}

PLY_TYPES: dict[str, str] = {
    "char": "i1", "int8": "i1",
    "uchar": "u1", "uint8": "u1",
    "short": "i2", "int16": "i2",
    "ushort": "u2", "uint16": "u2",
    "int": "i4", "int32": "i4",
    "uint": "u4", "uint32": "u4",
    "float": "f4", "float32": "f4",
    "double": "f8", "float64": "f8",
}


class PlyError(ValueError):
    pass


@dataclass
class GaussianCloud:
    positions: np.ndarray       # (N, 3) float32
    scales: np.ndarray          # (N, 3) float32, log scale
    rotations_wxyz: np.ndarray  # (N, 4) float32, unnormalised OK
    opacities: np.ndarray       # (N,)  float32, logit
    sh_dc: np.ndarray           # (N, 3) float32
    sh_rest: np.ndarray         # (N, K, 3) float32, coefficient-major / channel-minor

    def __len__(self) -> int:
        return int(self.positions.shape[0])

    @property
    def sh_degree(self) -> int:
        k = self.sh_rest.shape[1]
        if k not in DEGREE_FOR_REST:
            raise PlyError(f"Unsupported number of SH coefficients per channel: {k}")
        return DEGREE_FOR_REST[k]

    def subset(self, mask: np.ndarray) -> "GaussianCloud":
        return GaussianCloud(
            positions=self.positions[mask],
            scales=self.scales[mask],
            rotations_wxyz=self.rotations_wxyz[mask],
            opacities=self.opacities[mask],
            sh_dc=self.sh_dc[mask],
            sh_rest=self.sh_rest[mask],
        )

    def with_max_sh_degree(self, degree: int) -> "GaussianCloud":
        degree = max(0, min(degree, self.sh_degree))
        k = SH_REST_PER_DEGREE[degree]
        return GaussianCloud(
            self.positions, self.scales, self.rotations_wxyz, self.opacities, self.sh_dc,
            np.ascontiguousarray(self.sh_rest[:, :k, :]),
        )

    def alphas(self) -> np.ndarray:
        return 1.0 / (1.0 + np.exp(-self.opacities.astype(np.float64)))

    def finite_mask(self) -> np.ndarray:
        parts = [self.positions, self.scales, self.rotations_wxyz, self.sh_dc,
                 self.opacities[:, None], self.sh_rest.reshape(len(self), -1)]
        return np.all(np.concatenate([np.isfinite(p) for p in parts], axis=1), axis=1)

    def bounds(self) -> tuple[list[float], list[float]]:
        return self.positions.min(axis=0).tolist(), self.positions.max(axis=0).tolist()


# --------------------------------------------------------------------------- #
# PLY I/O
# --------------------------------------------------------------------------- #


def read_ply_header(path: Path) -> tuple[int, list[tuple[str, str]], int, str]:
    """Return (vertex_count, [(prop, numpy_type)], header_bytes, format)."""
    with path.open("rb") as fh:
        first = fh.readline()
        if first.strip() != b"ply":
            raise PlyError(f"{path} is not a PLY file")
        count = -1
        props: list[tuple[str, str]] = []
        fmt = ""
        in_vertex = False
        while True:
            line = fh.readline()
            if not line:
                raise PlyError(f"{path}: unexpected end of header")
            tokens = line.decode("ascii", errors="replace").split()
            if not tokens:
                continue
            if tokens[0] == "format":
                fmt = tokens[1]
            elif tokens[0] == "element":
                in_vertex = tokens[1] == "vertex"
                if in_vertex:
                    count = int(tokens[2])
                elif count >= 0:
                    # A non-vertex element after the vertices is fine (ignored);
                    # one *before* them would shift our byte offset.
                    pass
                else:
                    raise PlyError(f"{path}: elements before 'vertex' are not supported")
            elif tokens[0] == "property" and in_vertex:
                if tokens[1] == "list":
                    raise PlyError(f"{path}: list properties are not supported on vertices")
                if tokens[1] not in PLY_TYPES:
                    raise PlyError(f"{path}: unknown property type {tokens[1]}")
                props.append((tokens[2], PLY_TYPES[tokens[1]]))
            elif tokens[0] == "end_header":
                return count, props, fh.tell(), fmt


def ply_vertex_count(path: Path) -> int:
    return read_ply_header(path)[0]


def read_gaussian_ply(path: Path) -> GaussianCloud:
    count, props, offset, fmt = read_ply_header(path)
    if fmt != "binary_little_endian":
        raise PlyError(f"{path}: only binary_little_endian PLY is supported (got {fmt})")
    dtype = np.dtype([(name, "<" + t) for name, t in props])
    data = np.fromfile(path, dtype=dtype, count=count, offset=offset)
    names = set(dtype.names or ())

    def cols(prefix: str, n: int) -> np.ndarray:
        missing = [f"{prefix}{i}" for i in range(n) if f"{prefix}{i}" not in names]
        if missing:
            raise PlyError(f"{path}: missing properties {missing[:4]}… — is this a 3DGS splat PLY?")
        return np.stack([data[f"{prefix}{i}"].astype(np.float32) for i in range(n)], axis=1)

    for required in ("x", "y", "z", "opacity"):
        if required not in names:
            raise PlyError(f"{path}: missing '{required}' — is this a 3DGS splat PLY?")

    n_rest = sum(1 for n in names if n.startswith("f_rest_"))
    if n_rest % 3:
        raise PlyError(f"{path}: f_rest count {n_rest} is not divisible by 3")
    k = n_rest // 3
    rest = cols("f_rest_", n_rest) if n_rest else np.zeros((count, 0), np.float32)
    sh_rest = rest.reshape(count, 3, k).transpose(0, 2, 1)  # channel-major → (N, K, 3)

    return GaussianCloud(
        positions=np.stack([data[c].astype(np.float32) for c in ("x", "y", "z")], axis=1),
        scales=cols("scale_", 3),
        rotations_wxyz=cols("rot_", 4),
        opacities=data["opacity"].astype(np.float32),
        sh_dc=cols("f_dc_", 3),
        sh_rest=np.ascontiguousarray(sh_rest),
    )


def write_gaussian_ply(path: Path, cloud: GaussianCloud) -> None:
    n = len(cloud)
    k = cloud.sh_rest.shape[1]
    names = ["x", "y", "z", "nx", "ny", "nz", "f_dc_0", "f_dc_1", "f_dc_2"]
    names += [f"f_rest_{i}" for i in range(3 * k)]
    names += ["opacity", "scale_0", "scale_1", "scale_2", "rot_0", "rot_1", "rot_2", "rot_3"]
    rest = cloud.sh_rest.transpose(0, 2, 1).reshape(n, 3 * k)  # back to channel-major
    columns = np.concatenate(
        [
            cloud.positions,
            np.zeros((n, 3), np.float32),
            cloud.sh_dc,
            rest,
            cloud.opacities[:, None],
            cloud.scales,
            cloud.rotations_wxyz,
        ],
        axis=1,
    ).astype("<f4")
    header = "ply\nformat binary_little_endian 1.0\n"
    header += "comment Generated by SplatScape\n"
    header += f"element vertex {n}\n"
    header += "".join(f"property float {name}\n" for name in names)
    header += "end_header\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as fh:
        fh.write(header.encode("ascii"))
        fh.write(np.ascontiguousarray(columns).tobytes())
