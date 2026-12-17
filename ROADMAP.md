# Roadmap

v0.1 is a deliberately small, working base. This file lists what's intentionally missing and where each upgrade plugs in.

## v0.1 — now

- [x] CLI pipeline with cached, independently runnable stages and typed config
- [x] Frame extraction with blur filtering
- [x] COLMAP poses with registration check and recapture guidance
- [x] splatfacto training, held-out PSNR/SSIM/LPIPS, PLY export
- [x] SPZ compression (own encoder) and metrics.json
- [x] scenes.json publishing + sync script + demo scene
- [x] Viewer: gallery, orbit/walk, touch, real progress, hotspots, tours, stats, adaptive resolution
- [x] Docs: capture guide, troubleshooting, 3DGS explainer, decisions
- [ ] **First real GPU run** (Mip-NeRF 360 garden, then your own capture) — the integration test for train/eval/export
- [ ] **Colab notebook verified** on a current Colab image

## v0.2 — polish (rest of Semester 1)

| Item | Where |
|---|---|
| Start the viewer at the first training camera instead of a generic orbit view (export camera poses into scenes.json) | `stages/publish.py`, `SplatViewer.defaultView` |
| Reuse a dataset's own COLMAP model (`--images` with `sparse/0` → skip COLMAP) | new `PoseEstimator` "existing" |
| Faster PLY export (Nerfstudio's exporter writes one value at a time in Python) | `NerfstudioBackend.export_ply` → read the checkpoint directly |
| Thumbnails rendered from the splat, not a video frame | `stages/publish.py` |
| Virtual joystick for walk mode on phones | `viewer/WalkControls.ts` |
| SPZ v4 (zstd) output | `splatscape/spz.py` |
| Prebuilt LoD (`.rad`) for scenes > 2 M splats, using Spark's `build-lod` | new export format |
| CI: GitHub Actions running `pytest` + `npm run build` | `.github/workflows/` |
| Shareable deep links to a hotspot (`/view?scene=x&hotspot=y`) | `ViewerPage.tsx` |

## Research extensions (Semesters 2–3)

Pick one as the BTP's research contribution. The metrics report is already the evaluation harness (quality vs size vs FPS).

### A. Compression for mobile web

*Question:* how small can a scene get before quality drops noticeably, and what runs at 30 FPS on a mid-range phone?

- Add a `GsplatBackend` (`stages/train.py`) to get gsplat's MCMC strategy (a fixed Gaussian budget) and its compression experiments.
- Make `export` pluggable by format (`spz`, `sog` via `@playcanvas/splat-transform`, `rad`), and try pruning by contribution, SH distillation or quantisation, and codebooks.
- Measure rate–distortion: PSNR/LPIPS vs MB, plus phone FPS (log from the viewer's Stats overlay or a benchmark page).

### B. Object editing with SAM

*Question:* can a user tap an object and move/delete/recolour it?

- New stage `segment` after `train`: run SAM on training frames, then lift the 2D masks to per-Gaussian labels (vote across views via projection).
- Ship labels alongside the splat (an extra file or an SPZ extension).
- Viewer: Spark's `SplatEdit` / per-splat RGBA to highlight, hide or transform a labelled group; tap → raycast → label.

### C. Semantic search with CLIP

*Question:* can a user type "the red chair" and fly to it?

- Distil CLIP (or SigLIP) features into per-Gaussian low-dimensional embeddings (LangSplat / Feature-3DGS style).
- Precompute per-object embeddings server-side; the viewer embeds the text query (small model, or an API) and highlights or flies to the best match using the existing `flyTo`.

## Pose estimation contract (for MASt3R / VGGT)

Implement `PoseEstimator.run(ctx)` in `stages/poses.py` so that `ctx.colmap_dir` contains:

- `transforms.json` in Nerfstudio format (OpenGL camera convention, `frames[].file_path` + `transform_matrix`, intrinsics `fl_x, fl_y, cx, cy, w, h`)
- `sparse_pc.ply` with initial points (xyz + rgb)
- `images/` with the frames

Then `--set poses.backend=mast3r`. Nothing downstream changes.
