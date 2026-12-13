# Moving 100-cell molecular cloud

> **Historical experiment.** See [archive scope and source recovery](ARCHIVE.md) before using these scripts. Both half-time density failures are retained.

The [frozen registration](registration.json) defines a short pre-stellar
contraction experiment and a matched gravity-off control. Both use a
non-crossing 5 × 5 × 4 product of moving planes in a periodic cube. Squared
distance to a generator separates into three one-dimensional minimizations,
so the exact Voronoi cells on this path are rectangular. The planes are
initially clustered around the cloud. Each plane moves at the mass-weighted
average gas velocity component of the cells on that plane, sampled at the
start of an accepted step before its first gravity kick. The speed is held
for both stages of that ALE step. Stable IDs identify the cells throughout.
This exercises separable deformation with fixed connectivity and global
synchronized timesteps.

Use physical code units with G = M_cloud = R_cloud = 1 and scale factor 1.
The cube is 0.6 pc on a side, the cloud radius is 0.1 pc, and the cloud
excess is 1000 solar masses. The ambient density is 10⁻⁴ M_cloud/R_cloud³,
or 21.6 solar masses across the cube. Center a compact cloud of density
proportional to max(0, 1 − (r/R_cloud)²)³ on the cube center. Compute the
excess integrals with a 24³ composite midpoint rule in each cell's
intersection with the bounding cube of the cloud. Normalize their discrete
sum to one cloud mass. Cell averages include the uniform ambient gas.

Initialize at rest with exactly zero vector potential, cleaning scalar and
magnetic field. Use the ideal-gas total-energy equation with γ = 7/5 and
mean molecular weight 2.33. Set p = ρ k_B T/(μ m_H) at 1000 K. For
isentropic adiabatic motion this gives the polytropic relation p/ρ^γ =
constant along a parcel. The initial temperature is uniform, so the
initial entropy varies with density. The energy equation evolves
temperature, including compressional heating, and there is no cooling,
isothermal reset, imposed uniform entropy, sink or stellar feedback.
Use SI constants G = 6.67430e-11, M_sun = 1.98847e30,
pc = 3.085677581491367e16, k_B = 1.380649e-23 and
m_H = 1.6735575e-27. The isothermal speed is about 1.882 km/s and the
uniform-sphere thermal virial estimate 5 c_iso² R_cloud/(G M_cloud) is
about 0.412. The estimate provides a reference for the compact profile.

Use the default limited-linear face method and Heun ALE fluxes with the
topological moving curl. Use the existing periodic 24³ PM FFT with
matched CIC and zero-mode omission for evolving total cell masses
deposited at current Voronoi centroids. Gravity brackets each hydro step
with two conservative half-kicks. Reevaluate the force after hydro on
the new mesh. The timestep is the smallest of half the current solver
CFL limit, a quarter of the earliest cyclic plane-closing time, the
global minimum of 0.2 sqrt(local minimum width / |g|) over accelerated
cells, and the remainder to the next output time. The gravity-off case
uses the same rules with zero acceleration. The solver's own stage CFL,
positive-state and smooth-motion checks apply throughout. End at
half the uniform mean-cloud free-fall time, using
t_ff = π/√8 sqrt(R_cloud³/(G M_cloud)), and save 13 equally timed
snapshots including both endpoints. Deformation and the changing width
of each core cell measure physical resolution at a fixed cell count.

## Frozen measurements

- Require identical initial state in both cases and exact persistent
  sets of 100 IDs with positive finite geometry and gas states. Record
  volume closure and geometric conservation residuals, plus zero magnetic
  state and positive density and pressure at accepted and predictor states.
  The preflight checks all 100 initial temperatures and normalized cloud
  mass and requires positive inward PM acceleration in the core.
- Normalize box mass drift by initial box mass, momentum drift by
  initial box mass times sqrt(γ) c_iso, and energy drift after subtracting
  independently integrated gravity work by initial gas energy. Apply the
  same normalization to the maximum per-kick cellwise L1 work residual.
  Compute work as h Σ m g · (v_before + v_after)/2.
- Define the core cohort by initial centroid radius less than 0.75 code
  units. Use the same IDs in both evolutions. Require absolute inward
  flow in gravity and stronger inward flow than the control, using
  the mass-weighted inward radial speed at the moving centroids.
  Require a rise in core mass-weighted density and a reduction in mean
  physical core cell volume, both from initial values and relative to
  the matched control. The floors separate contraction and a spatial
  resolution gain from roundoff and passive motion. Record initial and
  final per-axis width and temperature ranges and accepted step counts.

This short periodic, coarse, unmagnetized experiment measures early
contraction and mesh response. Its scope excludes isolated-cloud
convergence, Jeans-scale resolution, general topology changes and star
formation. Its energy diagnostic accounts for applied gas work and does
not estimate a total periodic gravitational energy.

## Reproduce

From a clean checkout of this results branch with REANA credentials
configured in the client environment, use
a fresh output directory and unique workflow prefix. The runner waits for
the pinned Rust build and initial-state preflight, then submits gravity,
control, and the historical fixed-gas kick regression as independent
one-CPU, 2 GiB workflows. The gravity and control use the same executable.

```sh
packet=benchmarks/gravity/gas-blob-moving-100
output=results/moving-cloud/replay
python3 "$packet/reana.py" "$output" "gas-blob-moving100-$(date -u +%Y%m%d%H%M%S)"
python3 "$packet/check.py" --preflight "$output/build/outputs/preflight.txt" \
  "$output/gravity/outputs/stdout.txt" "$output/control/outputs/stdout.txt" > "$output/verdict.json"
```

After a passing replay, use the results revision for the movie renderer. It uses Python with
Matplotlib and FFmpeg with libx264, then re-reduces the input snapshots against
the saved verdict. It shows a slice through the actual rectangular Voronoi
cells at z = +0.025 pc relative to the box center, on one density scale.

```sh
python3 "$packet/render_movie.py" --preflight "$output/build/outputs/preflight.txt" \
  --verdict "$output/verdict.json" "$output/gravity/outputs/stdout.txt" \
  "$output/control/outputs/stdout.txt" "$output/comparison.mp4"
```

## REANA result on 2026-12-11

The paired result **failed the frozen density increase from initial state**.
The gravity case passed the inward-flow, relative-to-control density and
core-volume gates. Both evolutions reached 0.5553603673 code time
(8.280 kyr, half an initial free-fall time), each in 36 accepted steps.
The gravity timesteps ranged from 0.00770 to 0.01929 code units and the
control timesteps from 0.00446 to 0.02097.
The preflight passed all seven checks, including a maximum initial
temperature error of 3.41 × 10⁻¹³ K and an initial inward PM acceleration
of 0.720153 in code units. The fixed-gas kick regression passed unchanged.
[All 32 paired gate verdicts](evidence/20261211/verdict.json) ·
[Preflight results](evidence/20261211/build/preflight.json)

| Measurement | Initial | Gravity endpoint | Gravity-off endpoint |
| --- | ---: | ---: | ---: |
| Mass-weighted core inward speed (km/s) | 0 | 1.300 | −0.521 |
| Mass-weighted core density (code units) | 0.532999 | 0.392929 | 0.285780 |
| Mean core cell volume (10⁻⁴ pc³) | 1.44580 | 1.34516 | 1.79561 |
| Core cohort mass (solar masses) | 683.39 | 475.64 | 477.78 |
| Core x and y widths (pc) | 0.03750–0.05625 | 0.03353–0.05880 | 0.04013–0.06090 |
| Core z width (pc) | 0.07344 | 0.07463 | 0.07884 |
| Box x and y widths (pc) | 0.03750–0.22500 | 0.03353–0.22443 | 0.04013–0.21903 |
| Box z widths (pc) | 0.07344–0.22656 | 0.07463–0.22537 | 0.07884–0.22116 |
| Core temperature range (K) | 1000 | 1138–1195 | 945–957 |
| Box temperature range (K) | 1000 | 863–1195 | 841–1007 |

Gravity made the core cells 6.96% smaller by mean volume than initially
and 25.09% smaller than the control. The narrowest core widths shrank in
x and y while the z width grew. The core density exceeded the matched
control by 37.49% and fell 26.28% from its own initial value, against the
registered floor of a 0.5% increase. The box retained all 100 IDs, positive
finite gas, and zero magnetic field. The largest relative mass,
momentum, work-corrected energy, and GCL residuals across the pair were
1.96 × 10⁻¹⁵, 1.13 × 10⁻¹⁶, 1.94 × 10⁻¹⁵, and 8.00 × 10⁻¹⁵, respectively.

The core cohort lost 30.40% of its initial mass in the gravity run. Its
mass declined at every sampled time in both cases. Because the kicks
preserve cell mass, the mass change comes from net ALE transport across
the cohort boundary. All 34 boundary faces start with a nominal HLL
weight above 0.99999989 under the existing pressure-dependent blend.
Strong pressure gradients on this coarse layout produce a nearly pure
HLL interface flux there. The snapshots diagnose net mass transport
and the dominance of the dissipative blend. They cannot resolve the
separate contributions of physical pressure-driven transport and
numerical diffusion. This audit found no defect in the source, moving
geometry, or work budget that would justify changing the frozen run.
[Per-snapshot mass and flux-blend diagnostics](evidence/20261211/snapshot-diagnostics.json)

| Workflow | REANA name | REANA UUID |
| --- | --- | --- |
| Build and preflight | `gas-blob-moving100-v1-20261211-build.1` | `d74f6aaf-06c1-423b-bb2f-be97d4ed20be` |
| Gravity | `gas-blob-moving100-v1-20261211-gravity.1` | `199a2318-a817-480b-988a-6a9c9b880d78` |
| Gravity off | `gas-blob-moving100-v1-20261211-control.1` | `39c77262-9767-4fea-941f-96c331484ce0` |
| Fixed-gas kick regression | `gas-blob-moving100-v1-20261211-fixed-kick.1` | `630c2922-1b1f-483b-97f1-9f4f1aadbbed` |

The numerical source was `c4ec25ec7575be12f4f59b72127759551055710d`
with the freeze at `6334fbe0`. Both evolutions used the same pinned
Linux x86-64 release binary with Rust 1.85.1. The build declared two CPUs
and 4 GiB. Three independent 1-CPU, 2 GiB leaves ran concurrently. The
collector initially downloaded the output directory using a pattern that
matched no files. The collector fix resumed the original finished build
by listing explicit outputs. Both evolutions and the regression ran once.
Build receipt (site record held locally) ·
[Source manifest](evidence/20261211/build/snapshot.json)

The archive retains all 13 density and Voronoi snapshots per case,
adaptive clock records, logs, receipts, and gate outcomes. Movie delivery
was conditional on a fully passing pair. Verify and re-reduce from the
repository root with the archived streams below.

```sh
packet=benchmarks/gravity/gas-blob-moving-100
evidence="$packet/evidence/20261211"
(cd "$evidence" && shasum -a 256 -c sha256.txt)
replay=$(mktemp -d)
gzip -dc "$evidence/build/preflight.txt.gz" > "$replay/preflight.txt"
gzip -dc "$evidence/gravity/stdout.txt.gz" > "$replay/gravity.txt"
gzip -dc "$evidence/control/stdout.txt.gz" > "$replay/control.txt"
rc=0
python3 "$packet/check.py" --preflight "$replay/preflight.txt" \
  "$replay/gravity.txt" "$replay/control.txt" > "$replay/verdict.json" || rc=$?
test "$rc" -eq 1
cmp "$evidence/verdict.json" "$replay/verdict.json"
python3 "$packet/diagnose.py" "$replay/gravity.txt" "$replay/control.txt" \
  | cmp "$evidence/snapshot-diagnostics.json" -
```
