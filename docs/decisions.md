# Design decisions (v0.1)

Short records of the main tool choices, so they can be defended or revisited.

## 1. Web renderer: Spark (not GaussianSplats3D or PlayCanvas)

**Chosen:** [Spark](https://sparkjs.dev) `@sparkjsdev/spark@2.4.0` on Three.js r180.

- `@mkkellogg/gaussian-splats-3d` was the obvious default and is named in the original brief, but its last release (0.4.7) was in January 2025 and it's no longer actively developed. Its README points users to Spark.
- Spark is MIT-licensed and actively developed by World Labs. It plugs into a normal Three.js scene (`SplatMesh` is an `Object3D`), so hotspots, raycasting, GSAP camera tweens and any future meshes work with ordinary Three.js code. It reads PLY, SPZ, SPLAT, KSPLAT and SOG, and supports level-of-detail streaming for large scenes.
- PlayCanvas (engine + SuperSplat) is excellent and has the best compression format (SOG), but it means adopting a different engine instead of Three.js, which the brief and the team's existing skills are built around.

**Revisit if:** the compression research settles on SOG and its loader in Spark lags behind, or WebGPU becomes a requirement.

## 2. Web format: SPZ v3

**Chosen:** Niantic's [SPZ](https://github.com/nianticlabs/spz), version 3 (gzip), written by our own numpy encoder.

| Format | Size vs PLY | Keeps SH | Readers | Notes |
|---|---|---|---|---|
| `.ply` | 1× | ✓ | all | far too big for mobile |
| `.splat` (antimatter15) | ~8× | ✗ (colour only) | most | loses view-dependent colour |
| `.ksplat` | ~5–10× | ✓ | GaussianSplats3D, Spark | tied to a dormant library |
| **`.spz`** | **~10×** | **✓** | **Spark, PlayCanvas, GaussianSplats3D, Niantic tools** | open spec, tiny reference encoder |
| SOG (PlayCanvas) | ~15–20× | ✓ | PlayCanvas, Spark | best ratio; requires Node tooling (`splat-transform`) |

SPZ is the best-supported format that keeps SH, and its spec is small enough to implement in ~150 lines of numpy. That avoids a compiled dependency (painful on Windows and Colab) and makes it a good base for the compression research: `spz.py` is easy to modify. We write v3 rather than v4 (zstd) because every SPZ reader accepts v3.

**Verified:** round-trip tests against the reference constants (`tests/test_spz.py`), plus the demo scene written by our encoder renders correctly in Spark.

## 3. Trainer: Nerfstudio splatfacto (gsplat underneath)

**Chosen:** `nerfstudio==1.1.5`, method `splatfacto`, which uses `gsplat==1.4.0`.

- One toolkit gives COLMAP processing (`ns-process-data`), training, evaluation (`ns-eval` with PSNR/SSIM/LPIPS) and export (`ns-export gaussian-splat`) as CLI commands. That fits a pipeline that orchestrates stages and is friendly to someone new to CV.
- The cost is a heavy install with pinned old dependencies (torch 2.1, tyro 0.8).
- Raw gsplat (its `simple_trainer.py`) is lighter, more current, and has the MCMC densification strategy and built-in compression experiments. That's better for the research semesters. It slots in as a second `TrainerBackend` (`stages/train.py`) without touching the other stages.

## 4. Poses: COLMAP (MASt3R later)

COLMAP via `ns-process-data` with sequential matching (suited to video). Learned SfM (MASt3R-SfM, VGGT) is more robust on textureless or low-overlap captures; `poses.backend=mast3r` is reserved and documented as a stub with a defined output contract.

## 5. Frame selection: oversample + sharpest-per-window + relative blur threshold

Absolute Laplacian-variance thresholds depend heavily on scene texture (a bookshelf scores far higher than a plain room at the same blur). We oversample 2×, keep the sharpest frame per window (which keeps spacing even), then drop frames below 0.35 × median sharpness, never discarding more than 50 %. Absolute mode is still available.

## 6. Annotations: localStorage + "Copy JSON"

There's no backend in v0.1 (user accounts and an upload queue are out of scope). Hotspots and tours are edited in the browser, stored per scene in localStorage, and published by pasting JSON into `scenes.json`, which the pipeline preserves on re-publish. They're stored in scene-local coordinates, so fixing a scene's rotation later doesn't move them.

## 7. Animation: GSAP only

All UI and camera motion uses GSAP per the brief, following greensock/gsap-skills: `useGSAP` with scope + `contextSafe`, transforms/opacity only, `quickTo`/`quickSetter` for per-frame values, and tours built as timelines of camera segments. Reduced-motion users get instant cuts.
