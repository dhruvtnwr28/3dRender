# Troubleshooting

Every pipeline stage writes the full output of the tools it runs to `results/<name>/logs/<stage>.log`. Start there; the console shows only the last lines.

Run `python pipeline/run.py --check` first. It shows which tools are missing and whether PyTorch can see CUDA.

---

## Setup

**`'ns-train' was not found on PATH`** — the training stack isn't installed in the active environment. `conda activate splatscape` (or your venv), then follow README › Setup › 2a.

**`torch.cuda.is_available()` is False** — PyTorch was installed without CUDA (a plain `pip install torch` can do this on some platforms). Reinstall with the CUDA index URL from the README, and check `nvidia-smi` works.

**gsplat fails to compile on the first run** (`nvcc not found`, `CUDA_HOME not set`, C++ errors) — gsplat JIT-compiles CUDA code the first time. It needs the CUDA toolkit (not just the driver) matching PyTorch's CUDA version: `conda install -c nvidia/label/cuda-11.8.0 cuda-toolkit` for torch `+cu118`. On Windows you also need MSVC Build Tools; WSL2 avoids this entirely.

**`numpy` errors after installing** (`module compiled against API version…`) — torch 2.1 needs numpy 1.x. `pip install numpy==1.26.4`.

**tyro / CLI argument errors from `ns-train`** — Nerfstudio 1.1.5 predates tyro 0.9+. `pip install tyro==0.8.14` (already pinned in `requirements-train.txt`).

---

## COLMAP failures

**Symptoms:** `COLMAP did not produce camera poses`, or `Only 34 % of frames were registered`.

COLMAP registers a frame when it can match enough keypoints to frames it already placed. Low registration almost always means the capture, not the software:

1. Open `results/<name>/frames_report.json`. Many `"blurry"` entries mean re-film more slowly.
2. Look at the frames in `results/<name>/frames/`. Are there long stretches of a plain wall, or big jumps between neighbouring frames?
3. Re-film following [CAPTURE_GUIDE.md](CAPTURE_GUIDE.md).

Things worth trying before re-filming:

| Try | Command |
|---|---|
| More frames (denser sampling) | `--set frames.max_fps=4 --set "frames.target_frames=[250,400]" --force --only frames` then re-run |
| Exhaustive matching (slower, better for loops / revisits) | `--set poses.matching=exhaustive --from poses` |
| Accept a partial model | `--set poses.min_registered_ratio=0.5 --from poses` |
| COLMAP crashes with a GPU/OpenGL error (headless server, Colab) | `--set poses.gpu=false` (or `--preset colab`) |

COLMAP can also split a capture into several disconnected models; Nerfstudio keeps the largest one. That also shows up as a low registered %.

---

## Floaters and blurry patches

**Floaters** are blobs hanging in mid-air, usually near the cameras. They come from regions seen in few frames, exposure changes, or moving objects.

- Re-film with locked exposure and no moving things in view.
- Train longer (the default 30k) rather than `--preset fast`.
- Stricter culling: `--set train.cull_alpha_thresh=0.2 --from train`.
- Look at the scene from the original camera paths. Floaters are mostly visible from viewpoints the video never covered.

**Blurry or soft surfaces:** not enough close-up views. Get closer for detail, and keep `frames.max_resolution` at 1600 (`low-vram` lowers it to 1280).

**Needle-like spikes:** viewpoints far outside the captured range. That's expected 3DGS behaviour; set a start view and tour inside the captured region.

---

## CUDA errors and out-of-memory

**`CUDA out of memory`** during training:

1. `--preset low-vram` keeps images in CPU RAM, uses smaller frames and densifies less.
2. Fewer frames: `--set "frames.target_frames=[120,180]"`.
3. Fewer Gaussians: raise `train.densify_grad_thresh` (e.g. 0.0012–0.0016).
4. Close other GPU apps (browsers with many WebGL tabs count!).

After changing `frames.*` the pipeline re-runs COLMAP too, because the cache sees the change. That is intended.

**`CUDA error: no kernel image is available`** — your GPU is newer than the CUDA version PyTorch was built for (e.g. RTX 50-series with cu118). Install a newer PyTorch build (cu124 or later) and the matching CUDA toolkit, then reinstall gsplat so it recompiles.

**`illegal memory access`** mid-training — usually a too-large scene or driver issue; try `--preset low-vram` and update the driver.

---

## Viewer

**Scene is upside down, tilted or sideways.** Different tools use different "up" axes. Edit the scene's `transform.rotation` in `web/public/scenes/scenes.json` (Euler XYZ, degrees), then reload:

| Source | Usual rotation |
|---|---|
| Nerfstudio export (this pipeline) | `[-90, 0, 0]` |
| Original INRIA 3DGS / COLMAP-space `.ply`, antimatter15 `.splat` | `[180, 0, 0]` |
| Already Y-up | `[0, 0, 0]` |

Re-publishing keeps your edit.

**"The scene file couldn't be downloaded"** — the file is missing (check `url` in scenes.json), or it's on another domain that doesn't send CORS headers. For R2, apply `deploy/r2-cors.json` with your site's origin. GitHub Release assets can't be used directly.

**Black canvas / "doesn't support WebGL 2"** — update the browser; on desktop check that hardware acceleration is on (Chrome: Settings → System). Some corporate VMs have no GPU.

**Low FPS on a phone** — open Stats (`I`). The viewer lowers the render scale automatically down to 0.6×. If it's still slow, the scene is too heavy. Re-export lighter with `python run.py --name <scene> --from export --set export.max_sh_degree=1`, or train with fewer Gaussians (higher `train.densify_grad_thresh`). Aim for ≤ 30 MB and ≲ 1.5 M splats on mid-range Android.

**Camera starts inside a wall or very far away** — frame a good view, then open Tour → **Use view as start** → **Copy JSON**, and paste the `camera` field into the scene's entry.

**Hotspots/tours disappeared** — they're stored in that browser's localStorage. Publish them into scenes.json (Tour → Copy JSON) to make them permanent.

**Progress shows 0 % then jumps to 100 %** — the server didn't send `Content-Length` (common when a CDN compresses on the fly). Set `sizeBytes` in scenes.json and the viewer uses it instead.
