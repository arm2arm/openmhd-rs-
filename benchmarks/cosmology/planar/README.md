# C1 planar collapse check

Pre-run plan, 12 December 2026 UTC. This is a reduced collisionless
experiment. The new `cosmology-box --planar-pm` selects just the z-invariant
modes of the usual cosmological PM equations. Each particle represents a
column, uniform along z, with its mass integrated over the periodic length L.
The emitted z and q_z are zero. With the FFT normalization of the Rust
solver the mass coefficient remains 4πG/L³. Use the existing three-dimensional
expansion law and synchronized kick–drift–kick step. This models neither a
razor-thin sheet in vacuum nor a projected realization of 3D initial conditions.
See [Bagla et al.](https://arxiv.org/abs/astro-ph/9707330) for the
distinction between possible 2D cosmologies.

* Periodic 50 × 50 comoving Mpc/h, 64² equal-mass columns initially on
  a half-cell lattice, 64² cloud-in-cell (CIC) force mesh, f64. Set Ωm = 0.3,
  ΩΛ = 0.7, H0 = G = 1 in code units. The time unit is H0⁻¹, the velocity
  unit is 100 km/s and the mass unit is H0² (Mpc/h)³ / G. Box mass
  3 Ωm L³ / (8π). There is no gas component.
* Start at z = 49. Use Zel'dovich displacements s with −div s = δ_linear
  at z = 0. Set x = Q + D s and v_pec = a H f D s where D(1) = 1,
  f = d ln D / d ln a from the [matter-plus-Λ growth integral](https://academic.oup.com/mnras/article/322/2/419/963632).
  Evolve to z = 0 with self-gravity recomputed at every step.
* Uniform control, longitudinal fundamental with final linear amplitude
  0.01, and a synthetic Gaussian field with seed 20261212. For the latter
  use integer wavevectors of norm 1–16 and power proportional to
  (1 + n²)^−0.65 exp[−(n/12)⁴], normalized to final linear RMS 2.4.
  This spectrum deliberately drives shell crossing. No transfer function,
  observational normalization, magnetic field, adaptive gas mesh, tree
  correction or individual timesteps enter this test.
* Compare three runs of the identical random field at maximum Δ ln a
  of 0.02, 0.01 and 0.005. Show the finest run. Include a separate 128²
  particle and mesh resolution check with the same modes, phases and
  epochs at 0.005. Deposit each final snapshot onto a common 64² mesh
  for comparison. Report resolution sensitivity even if it is large.
* Require agreement between planar forces and explicitly stacked 3D
  layers on 7, 8 and 32 meshes, zero out-of-plane motion, stable IDs,
  periodic coordinates, finite values, relative mass error ≤ 10⁻¹² and
  mean specific canonical momentum / (L H0) ≤ 10⁻¹². Uniform drift
  must stay below 10⁻¹¹ L. Require the fundamental amplitude at z = 0
  within 2% of linear theory. For the random field require no initial
  folds, final folds, a final peak above 5 times the mean, and a change
  in density modes 0 < |n| ≤ 8 below 1% (relative L2, finer two clocks)
  that decreases with timestep. These are demonstration checks only.
* A fold is a triangle of the initially oriented particle lattice with
  negative final signed area, using shortest periodic edge differences.
  Report a count out of 8192 triangles, not a halo count or collapsed
  mass fraction. Check edge lengths for periodic ambiguity. Report CIC
  density peaks at their measurement scale.

Run each case in a separate REANA workflow after the Rust preflight.
Keep all outcomes, initial conditions, code revision and receipts.

## Results on REANA

The [six recorded runs](../../../tests/reference/c1_planar_collapse/877f9ecfa5/report.json)
passed the registered demonstration checks. All shared one Rust release
at `877f9ecfa5`, with the [driver](run_case.py) frozen in `dae8b8e57f`.
The build used eight CPUs and 12 GiB. Each independent simulation requested
one CPU and 2 GiB. The finest 64² solver run took 4.73 s including CSV output
for 73 epochs and 820 synchronized steps. Workflow setup, initial conditions,
compression and download are outside that timing.

![Particle positions and unsmoothed CIC density across four epochs](../../../docs/images/c1_planar_20261212/collapse.png)

[Movie of the 73 saved epochs](../../../docs/images/c1_planar_20261212/collapse.mp4).
The initial and final frames are held. Spacing in physical time varies.
The lower panels show density at the CIC nodes separated by 0.78125 Mpc/h.
Each pixel represents the same density scale in all snapshots.

| Redshift | Peak / mean | RMS density contrast | Reversed triangles out of 8192 |
| ---: | ---: | ---: | ---: |
| 49 | 1.24 | 0.061 | 0 |
| 9 | 4.49 | 0.324 | 0 |
| 3 | 35.43 | 1.225 | 207 |
| 1 | 73.70 | 3.099 | 1790 |
| 0 | 113.93 | 3.982 | 3290 |

The first saved reversed triangles appear at z ≈ 4.86. Initial neighboring
particles have passed each other in at least one direction. The initial
particle lattice is only a diagnostic here. Its triangles carry no
hydrodynamic forces. The uniform control stayed fixed. The growing-wave
control reached 0.00996845 against 0.01 in linear theory, a relative
difference of 0.3155%. Across the six cases the maximum relative mass
residual was 2.23 × 10⁻¹⁶ or less. The mean canonical momentum divided by
L H0 remained below 1.44 × 10⁻¹⁶. A separate unit test compared forces
with explicit uniform stacks of 7, 8 and 32 three-dimensional layers,
including unequal masses and a periodic seam.

![Resolution comparison and independent linear control](../../../docs/images/c1_planar_20261212/resolution.png)

The relative L2 change of complex final density modes 0 < |n| ≤ 8
(wavelengths ≥ 6.25 Mpc/h) fell from **0.02656% to 0.00673%** when
the log-step cap halved twice. Doubling particle and mesh resolution
together changed these modes by **2.732%** with coherence 0.99970.
The main knots and filaments persist. Stripes in low-density regions
change substantially. The peak on the common measurement grid moves
from 113.93 to 118.48 times the mean. These measurements do not establish
convergence of small scales or halo abundances. The old 3D matched-box
failures remain open.

## Reproduction

The registered initial modes, cosmology and epoch list are in
[run_case.py](run_case.py). Build the pinned source with
`cargo build --locked --release -p cosmology --example cosmology-box`.
The [receipts](../../../tests/reference/c1_planar_collapse/877f9ecfa5/receipts.json.gz)
give command arguments, configuration, IC and snapshot hashes, driver
revision and binary identity per case. In each isolated working directory
provide the corresponding receipt's `spec` as `case.json`, the pinned
driver as `case.py` and the gzip-compressed release as `box.gz`.
Run `python3 -B case.py` on REANA. For different compilers or builds,
use a new binary digest and separate provenance. The native output
`states.gz` stores four little-endian f64 values (x, y, q_x, q_y) per
particle, in increasing ID order, then by epoch. The runner checks all
implicit fields against the CSV before packing.

[review.py](review.py) verifies the full staged REANA workflows and
reduces their lossless streams using NumPy and SciPy. It calculates the
independent growing solution with a hypergeometric function. To repeat
the reduction from those workspace folders run
`python3 benchmarks/cosmology/planar/review.py results/877f9ecfa5 OUT`.
The committed [samples](../../../tests/reference/c1_planar_collapse/877f9ecfa5/samples.npz)
include all fine positions, the initial and final specific momenta,
each final density grid and the measured and predicted growing wave.
Figures and movie can be rebuilt with NumPy, Matplotlib and ffmpeg from
the repository root without access to the full workspace.

```sh
python3 benchmarks/cosmology/planar/plot.py \
  tests/reference/c1_planar_collapse/877f9ecfa5 OUT --movie
```

The [REANA code checks](../../../tests/reference/c1_planar_collapse/877f9ecfa5/checks.json)
passed formatting, strict workspace Clippy with all targets and features,
seven focused release tests and 830 workspace tests. Ten mesh tests were
marked ignored. The workspace run used test optimization level 1 with
debug assertions and overflow checks enabled.
