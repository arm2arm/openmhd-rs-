# Moving 100-cell molecular cloud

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

From the repository root, check out the source revision recorded in the
evidence. With REANA credentials configured in the client environment, use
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

Use the results revision for the movie renderer. It uses Python with
Matplotlib and FFmpeg with libx264, then re-reduces the input snapshots against
the saved verdict. It shows a slice through the actual rectangular Voronoi
cells at z = +0.025 pc relative to the box center, on one density scale.

```sh
python3 "$packet/render_movie.py" --preflight "$output/build/outputs/preflight.txt" \
  --verdict "$output/verdict.json" "$output/gravity/outputs/stdout.txt" \
  "$output/control/outputs/stdout.txt" "$output/comparison.mp4"
```
