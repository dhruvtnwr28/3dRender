# How 3D Gaussian Splatting works

A plain-language explainer for preparing questions about this project. Each section ends with where it shows up in the SplatScape code.

---

## The one-paragraph version

We represent a scene as millions of tiny, soft, semi-transparent coloured blobs (3D Gaussians) floating in space. To render a view, each blob is projected onto the screen as a soft 2D ellipse, and the ellipses are blended front-to-back. Training starts from a sparse point cloud (from COLMAP) and uses gradient descent to adjust every blob's position, shape, colour and opacity until renders match the photos. Blobs are cloned or split where detail is missing and deleted where they're useless. Because rendering is just "sort and blend ellipses" (rasterization) rather than marching rays through a neural network (NeRF), it runs in real time, even in a phone browser.

---

## 1. From video to cameras: Structure-from-Motion

Training needs to know, for every photo, **where the camera was and where it pointed** (extrinsics: rotation + translation) and **its lens** (intrinsics: focal length, principal point, distortion).

**COLMAP** recovers these:
1. **Feature extraction:** finds distinctive keypoints (SIFT) in each frame.
2. **Matching:** finds the same keypoints in other frames. *Sequential* matching compares each frame with its neighbours, which suits video.
3. **Incremental reconstruction:** places two frames, triangulates matched points into 3D, then adds frames one by one. **Bundle adjustment** jointly refines all cameras and points to minimise reprojection error (the pixel distance between where a 3D point projects and where it was detected).

Output: camera poses + a **sparse point cloud**, which seeds the Gaussians.

*Why captures fail:* blur kills keypoints; glass, mirrors and blank walls give no reliable matches; big jumps between frames break the chain.

→ `pipeline/splatscape/stages/frames.py` (blur filter), `poses.py` (COLMAP + registration check).

---

## 2. What a Gaussian is

Each splat is a 3D Gaussian with:

| Parameter | Stored as | Meaning |
|---|---|---|
| mean **μ** | 3 floats | the centre (x, y, z) |
| scale **s** | 3 floats, as log(s) | size along its three axes; the log keeps it positive and well-behaved for gradients |
| rotation **q** | 4 floats, a quaternion | orientation of those axes |
| opacity **α** | 1 float, as logit(α) | how solid it is; sigmoid maps any real number into (0, 1) |
| colour | 48 floats (SH degree 3) | view-dependent colour, see §4 |

**Covariance.** The shape of a 3D Gaussian is its covariance matrix Σ (3×3). We don't optimise Σ directly, because gradient descent could make it invalid (it must be positive semi-definite, i.e. a real ellipsoid). Instead we build it from rotation and scale:

  **Σ = R S Sᵀ Rᵀ**

where R is the rotation matrix from q and S = diag(s). Any R and S give a valid ellipsoid, so optimisation is free to change them.

→ `pipeline/splatscape/gaussians.py` loads exactly these raw values from the `.ply`.

---

## 3. Opacity and blending

A splat's effect on a pixel is its opacity × the Gaussian falloff at that pixel:

  αᵢ' = αᵢ · exp(−½ dᵀ Σ'⁻¹ d)

where d is the pixel's offset from the projected centre and Σ' is the 2D covariance (§5). Splats are sorted by depth and **alpha-composited front to back**:

  C = Σᵢ cᵢ αᵢ' Πⱼ<ᵢ (1 − αⱼ')

The product term is the **transmittance**: how much light still gets through the splats in front. Once it's ~0, later splats can be skipped (early termination). This is the same compositing equation NeRF uses along a ray, but evaluated on a sorted list of splats instead of hundreds of network queries.

---

## 4. Colour and spherical harmonics

Real surfaces look different from different angles (highlights, sheen). Each splat stores colour as **spherical harmonic (SH) coefficients**: a set of basis functions on the sphere, like a Fourier series for directions.

- Degree 0: 1 coefficient per channel → constant colour (`f_dc_*` in the .ply).
- Degree 1: +3 → simple directional shading.
- Degree 3: 16 coefficients per channel → **48 floats** per splat.

To render, evaluate the SH in the viewing direction to get RGB. Training starts at degree 0 and adds a degree every 1000 iterations so the base colour settles first.

SH is about three quarters of a splat's data, which is why `export.max_sh_degree=1` is the biggest single size lever (a mobile-compression research knob).

→ `splatscape/spz.py` quantises SH to 4–5 bits; the viewer evaluates SH on the GPU (Spark).

---

## 5. Rendering: projection and tile rasterization

**Projection (EWA splatting).** A 3D Gaussian seen through a camera looks like a 2D Gaussian on screen. Its 2D covariance is approximately

  Σ' = J W Σ Wᵀ Jᵀ

where W is the world→camera transform and J is the Jacobian of the perspective projection (a local linear approximation, from Zwicker et al.'s EWA splatting, 2001).

**Tile-based rasterizer** (what made 3DGS fast):
1. Split the screen into 16×16-pixel tiles.
2. For each splat, find the tiles its ellipse touches (cull those off-screen or behind the camera).
3. Create one entry per (tile, splat) with a key = tile ID + depth, and **radix-sort** all keys on the GPU in one pass. Now every tile has its splats in depth order.
4. One GPU thread block per tile blends its splats front-to-back for all its pixels, stopping early when transmittance runs out.

It's differentiable: the backward pass replays the blending to get gradients for every splat parameter. gsplat (used by Nerfstudio's splatfacto) is an optimised open implementation.

*In the browser* Spark uses the standard GPU pipeline instead: each splat becomes a quad with its ellipse drawn in the fragment shader. Splats are sorted by depth (in a worker / on the GPU) and blended with ordinary alpha blending.

---

## 6. Training: the loss

Each iteration: pick a training photo, render the current splats from that camera, compare.

  **L = (1 − λ) · L1 + λ · (1 − SSIM)**, with λ = 0.2

- **L1:** mean absolute pixel difference. Gets colours right.
- **D-SSIM:** structural dissimilarity. Cares about local structure and contrast (edges, texture), which L1 alone blurs.

Gradients flow back through the rasterizer to every splat's μ, s, q, α and SH, and **Adam** updates them (with a decaying learning rate for positions). The default is 30,000 iterations.

→ `stages/train.py` runs `ns-train splatfacto` with these settings.

---

## 7. Adaptive density control: densification and pruning

The sparse COLMAP points are nowhere near enough. Every 100 iterations (until ~15k) the optimiser reshapes the population:

- **Clone:** a *small* splat with a large positional gradient sits in an under-reconstructed area (it keeps trying to move to cover something). Duplicate it.
- **Split:** a *large* splat with a large gradient is covering too much detail. Replace it with two smaller ones (scale ÷ 1.6) sampled from inside it.
- **Prune:** delete splats with very low opacity or that are huge.
- **Opacity reset:** every 3000 iterations all opacities are pushed down; useful splats climb back, and useless ones fall below the prune threshold. This clears floaters.

The "large gradient" test is `densify_grad_thresh` in our config. Lower means more splats (more detail, bigger files); higher means fewer.

---

## 8. Measuring quality

We hold out every 8th frame (never trained on) and compare renders from those cameras with the real photos:

| Metric | What it measures | Better | Typical good values for real scenes |
|---|---|---|---|
| **PSNR** (dB) | pixel-wise error, log scale | higher | ~25–30 |
| **SSIM** | local structure/contrast similarity, 0–1 | higher | ~0.8–0.9 |
| **LPIPS** | perceptual distance from deep-network features | lower | ~0.1–0.25 |

PSNR alone rewards blur; LPIPS matches human judgement better. Report all three, which is the standard in 3DGS papers.

→ `stages/train.py` (`EvaluateStage`) → `results/<name>/metrics.json`.

---

## 9. Getting it onto the web: compression

A trained room is often 1–3 M splats × 62 floats × 4 bytes ≈ **250–750 MB** as `.ply`. Phones can't download or hold that. SPZ (Niantic's open format) shrinks it ~10× by storing each attribute at the precision it needs:

| Attribute | .ply | SPZ |
|---|---|---|
| position | 3 × float32 | 3 × 24-bit fixed point |
| scale | 3 × float32 | 3 × 8-bit (log-encoded) |
| rotation | 4 × float32 | 32 bits ("smallest three" quaternion) |
| opacity | float32 | 8-bit |
| colour + SH | 48 × float32 | 3 + 45 bytes (SH at 4–5 bits) |

…then gzips the whole thing. Our encoder is in `pipeline/splatscape/spz.py`. Beyond that, the research directions are pruning redundant splats, vector-quantising SH, sorting splats so similar ones compress together (PlayCanvas's SOG), and level-of-detail streaming (Spark's `.rad`). See ROADMAP.md.

---

## 10. Common artifacts and why

- **Floaters:** splats placed to explain a single view (lighting change, moving object, too few views). Opacity resets and culling help; better capture helps most.
- **Needles/spikes:** very elongated splats that look fine from training angles but wrong from new ones.
- **Holes/blur:** under-observed regions. More (closer) views.
- **Glass/mirrors:** 3DGS has no concept of reflection; it builds a "world behind the mirror".
- **Aliasing when zooming out:** splats smaller than a pixel. Mip-Splatting and the antialiased rasterize mode address this.

---

## 11. Likely questions and short answers

**How is this different from NeRF?** NeRF stores the scene inside a neural network and renders by querying it hundreds of times per ray, which is slow. 3DGS stores an explicit list of primitives and rasterizes them, which is real-time. Both are trained the same way: differentiable rendering against photos.

**Why Gaussians and not points or meshes?** Points leave holes and alias; meshes need a correct topology up front. Gaussians are smooth, have a closed-form 2D projection, are differentiable everywhere, and can grow, shrink or be removed freely during optimisation.

**Why factor the covariance into rotation and scale?** To keep it a valid ellipsoid (positive semi-definite) whatever gradient descent does, and because it's intuitive to store and compress.

**Why spherical harmonics?** A compact, smooth, cheap-to-evaluate way to make colour depend on view direction. Degree 3 is the standard trade-off.

**What does COLMAP contribute, and what if it fails?** Camera poses + initial points. Without good poses nothing trains. Learned alternatives (MASt3R, VGGT) work on harder captures; there's a hook for them (`poses.backend`).

**How did you evaluate?** PSNR/SSIM/LPIPS on every 8th held-out frame (Mip-NeRF 360 protocol), plus size and phone FPS for the web goal.

**Why SPZ?** Open spec, ~10× smaller than PLY, keeps SH, supported by the major web renderers. See docs/decisions.md.

**How do you hit 30 FPS on a phone?** Cap and adapt the render resolution, keep splat count ≲ 1.5 M and file ≲ 30 MB, reduce SH degree, no MSAA.

**What's novel here / what's the research part?** Semester 1 is the engineering baseline: a reliable, measured pipeline. The research extension (compression for mobile web, SAM-based editing, or CLIP search) builds on it, and the metrics report is already the evaluation harness.

---

## Further reading

- Kerbl, Kopanas, Leimkühler, Drettakis. *3D Gaussian Splatting for Real-Time Radiance Field Rendering.* SIGGRAPH 2023.
- Zwicker et al. *EWA Splatting.* IEEE TVCG 2002.
- Schönberger & Frahm. *Structure-from-Motion Revisited* (COLMAP). CVPR 2016.
- Ye et al. *gsplat: An Open-Source Library for Gaussian Splatting.* 2024.
- Yu et al. *Mip-Splatting.* CVPR 2024.
- Leroy et al. *Grounding Image Matching in 3D with MASt3R.* 2024.
- Barron et al. *Mip-NeRF 360.* CVPR 2022 (the dataset/protocol used for evaluation).
