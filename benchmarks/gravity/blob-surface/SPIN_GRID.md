# Does the signed rotation change survive refinement of a fixed cube?

The [first rotating pair](SPIN.md) gave a 0.285% decrease in specific
axial angular momentum with gravity. Selecting cells by centre radius
changes the measured volume between grids. For the new comparison
the primary core is exactly [3/8,5/8)³, which is the same eight cells
selected by the original radius criterion at N = 8. At N = 16 it
contains 64 cells. Its six boundary planes stay fixed, and each
coarse cell is covered by eight fine cells. Retain the offset control
[1/2,3/4) × [3/8,3/4) × [1/2,3/4), also in physical coordinates.
Keep the original centre-radius mask for the driver output check.

## Three grid and clock combinations

Use the [same analytic initialization and gravity controls](SPIN.md),
including pressure, guide field, rotation ±0.5, discrete mass quadrature,
CIC gravity on the N³ mesh, fixed generators, global kicks, time
integrator, periodic boundary and unit cube. Change only N and the
number of steps over the fixed duration 1/8. At each row, use both
spin signs with and without gravity in separate workflows.

| N | Steps | Δt | Purpose |
| ---: | ---: | ---: | --- |
| 8 | 16 | 1/128 | Reproduce all four previous native streams |
| 8 | 32 | 1/256 | Change the clock alone |
| 16 | 32 | 1/256 | Change gas and force meshes together at fixed clock |

Use every cell and face of both Heun stages for each interval. Require
the [same checks](PROTOCOL.md) on inventory, initial field, magnetic
and thermal energy, displacement, integrated mass and signed angular
momentum, including gravity impulses and internal lever arms. Keep
the [rotating seed checks](SPIN.md), pressure and density positivity,
mean field, and all original global, local and region bounds. Require
identical initial gas integrals and fields under the gravity switch
and under the change in step size. At (8,16) also require SHA-256
identity of decompressed face records and solver stdout with all
four archived runs. Record each failure.

For the centred cube require absolute differences below 10⁻¹⁰
between spins for all seven original metrics, including normalized
axial angular momentum and gross transport. For each sign and gravity
choice report signed fine-minus-coarse changes under each refinement.
Keep the separate changes of core mass, axial angular momentum,
specific angular momentum and magnetic energy. Record whether the
direction of each change relative to initialization persists at all
three settings. Report the two-sided z outflow without inferring
escape. There is no acceptance threshold on refinement or flow,
and two resolutions cannot determine convergence order. Hold the
endpoint even if every comparison passes.

## Execution

Use one locked Linux release with formatting and strict Clippy, LTO
off and 16 codegen units. Reproduce the older four-case spin summary.
Require all five earlier Rust controls and nine Python controls in
[the original plan](SPIN.md#execution), plus the new grid and mask
controls. Run each exact test separately on REANA with one CPU,
one Rayon thread and 2 GiB for Rust, 1 GiB for Python. After these
preflights submit twelve independent concurrent REANA workflows
with one CPU, one Rayon thread, 6 GiB and single-threaded BLAS and
OpenMP. Give the solver and reduction 900 seconds each. NAME denotes
`plus-gravity`, `minus-gravity`, `plus-control` or `minus-control`.

    timeout 900 ./solver --spin-grid NAME N STEPS --surface record.faces > solver.txt
    timeout 900 python3 -B spin_grid.py NAME N STEPS solver.txt record.faces

Preserve solver.txt and record.faces and their digests on REANA.
Archive the per-job JSON output as N-STEPS-NAME.txt together with
its receipt and all control outputs. Replay the cross-run comparison
from this directory with `python3 -B compare_grid.py grid`.
