# Joint self-gravity of gas and dust

Registered before the first run, 26 December 2026 UTC. These are project
limits for the [nonmagnetic disc solver](../../../crates/galaxy-sim/src/disc.rs).
The [tests](../../../crates/galaxy-sim/tests/joint_gravity.rs) exercise
the production Voronoi mesh, paired fluid deposit and acceleration.

## Domain and solver

Use binary64, Ω = G = 1, q = 3/2, γ = 5/3 and pressure equal to gas
density initially. Length is in units of the Gaussian height and time
in Ω⁻¹. The reference central total density is one. The stellar vertical
tide and cooling are off. Dust is pressureless, with stopping time 0.5
and no diffusion. Use a cube of side six with sliding radial images,
periodic y and closed gas faces at z = ±3. Gravity has vacuum boundaries
there. The code stores z + 3.

Each Voronoi cell supplies its gas and dust masses at the same wrapped
centroid. The [layer solver](../../../crates/galaxy-sim/src/layer.rs)
uses the same three-node cloud weights along each axis for deposition
and interpolation. It unshears along y, convolves in padded z and adds
near pairs. Both fluids receive the resulting acceleration. Use N³ cells
and N³ physical grid nodes, h = 6/N, Gaussian softening 4h/15, split
length 1.2h and cutoff 5.1 times this length, between lattice shells.
The new constructor performs one joint solve in place of solving first
for gas alone and then for both fluids. The kernel, kicks, defaults and
checkpoint format stay the same.

## Exact columns

Compare [Rendon Restrepo & Gressel, Eqs. 16 and 20](https://arxiv.org/html/2510.10070v2)
on 16³ and 32³ cells. Set k = 2π/6 and v = k(y + s x). Use a varying
dust fraction 0.3 + 0.1 z/3 + 0.05 sin(v) in each realization. The
total density is exp(−(z−z₀)²/2) [1 + A cos(kx) cos(v)]. Sample both
densities at cell centroids and multiply by the actual Voronoi volumes.

| Test | z₀ | s | A |
| --- | ---: | ---: | --- |
| `centred_column` | 0 | 0 | 0 |
| `displaced_column` | 2 | 0 | 0 |
| `horizontal_product` | 0 | 0 | +0.5 and −0.5 |
| `sheared_product` | 0 | 0.25 | +0.5 and −0.5 |

Subtract the two positive realizations to isolate the signed product.
The last case extends Eq. 20 to tilted waves with horizontal wavevectors
k(s ± 1, 1). In the continuum reference integrate the truncated Gaussian
against 2πG |z−z′| for the horizontal mean and −2πG exp(−K|z−z′|)/K
for horizontal wavenumber K > 0. Complete the square separately above
and below the target, then evaluate the error functions and the analytic
acceleration. Keep the potential convention fixed without fitting an
additive offset. The continuum reference includes no force softening.

Report the peak absolute discrepancy divided by the peak absolute
reference for potential and each nonzero force component. Require each
to decrease with refinement. For the mean columns require each error
below 0.01 and 0.004 respectively and absolute horizontal acceleration
below 2e−12 on both grids. For the products require each error below
0.12 and 0.03. For every positive realization require the norm of the
total internal force divided by the sum of force magnitudes below 1e−10.

## Joint force and input controls

- `both_fluids_receive_the_same_acceleration` uses 8³ gas cells, a 16³
  force grid, s = 0.21, A = 0.5 and z₀ = 0. Demand identical potential
  and acceleration arrays from the two initialization paths. Difference
  the velocities after one full moving-mesh step of 1e−6 with and
  without gravity, retaining pressure, drag and rotation in both.
  Divide by the step length and compare each species with the initial
  gravity. Require peak vector error below 1e−4 of peak acceleration.
- `invalid_deposits_are_rejected_on_every_peer` uses two local peer
  threads. Corrupt only the second peer. Both must reject a short dust
  array, a negative component hidden in a positive total (each species),
  an infinite mass and disagreement over the presence of dust.

Run each test name in its own REANA workflow with one Rayon worker,
two CPU cores, 4 GiB memory and no nested thread teams. Record the
source hash, toolchain, command, status and complete stdout. Use
`cargo test --release --locked -p galaxy-sim --test joint_gravity -- NAME --exact --nocapture`.
These controls cover static fields, short-time kicks and local peer
rejection. They do not measure secular energy drift, turbulent settling,
magnetic coupling or distributed scaling.

## Replay

Save each test log as `<test_name>.txt` under one directory. Run
`python3 -B benchmarks/discs/joint-gravity/check.py DIRECTORY` to check
the case identities, successful test exits, complete resolution pairs,
finite errors, refinement and force bounds. Horizontal force errors for
the mean columns are absolute. The replay uses the reported field
errors. Recomputing them from the solver requires the Rust tests.

## Local construction regression

After the first joint controls, code review identified a risk of waiting
for other ranks when constructing a purely local, unpartitioned box
without self-gravity. In the revised implementation, require construction
and rejection of bad dust to complete under a peer whose communication
methods fail immediately. Repeat the six earlier controls and run
`local_boxes_do_not_exchange_without_distributed_work` on the same
locked release in a separate REANA job. Use two CPUs and 4 GiB per
test, one Rayon thread and single-threaded BLAS. A passing result says
nothing about turbulent equilibrium or the MPI scaling limit.
