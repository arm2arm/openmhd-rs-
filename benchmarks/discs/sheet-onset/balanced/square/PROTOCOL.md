# Full-width radial refinement with live transverse modes

Registered on 27 December 2026 UTC. The [four-row restriction](../strip/RESULTS.md)
is incompatible with the late square data. Preserve that exclusion.
Here the domain remains 8 × 8 at every resolution. Only the seed is
axisymmetric. Neighbour exchange, gravity and force balance see all
rows. Use the same binary64 physics, sliding images, periodic azimuth,
β = 20 cooling, explicit transport, SSPRK step and pressure support as
the [balanced square series](../TRAJECTORIES.md). The horizontal mesh
is N × N with spacing 8/N. Use N = 128, 192, 256 for γ = 2 and 5/3.
No projection, averaging or imposed symmetry in the evolution.

## Clocks and order of execution

A cap of 1/256 may halve on the first attempt at 256². Use 1/512 and
1/1024 throughout this study so that the starting clocks can differ.
Retain all rejections, binary halvings and the 1/65536 step floor.
Report equal accepted intervals where they occur. An identical
clock cannot demonstrate temporal convergence.

Run one REANA workflow per case, ready peers concurrently. Set one
CPU and one thread including Rust tests, Rayon, OpenMP and BLAS.
Use 1 GiB for each Python control, 2 GiB for each Rust control and
4 GiB for each history. Require formatting, strict Clippy and a
locked offline Linux release with LTO off and 16 codegen units.
Require all prior sheet driver tests on this build, both gases at
both finer sizes with restart, CLI and clock tests, independent reader
tests and replay of the archived 128² balanced results.

    timeout 28800 ./solver square GAS axis CAP END N

Release END = 6 first. Require success of all twelve histories,
archive and reader checks before END = 12. Repeat the same rule for
END = 18. Each history starts from the seed. Compare all raw records
through the preceding checkpoint byte for byte, excluding only the
header and completion. For N = 128 and CAP = 512 also require the
same records as the archived balanced square, verifying each
executable separately. Stop at 18. Preserve any failure and hold the
next group. This experiment does not authorize longer or magnetic runs.

## Checks and measurements

Use the original numerical limits and sampled windows, analytic
seeds at each N, independent trial classifications with the actual
spacing and cell count, restart witnesses and direct Fourier sums
at each saved epoch. Reconcile all unit work and lab-energy records
at area 64. Score pressure and energy at 32 and 64 samples per unit.
Keep failures at 16 separately. Record peak transverse density RMS
at the 64-sample cadence. No repeated-row test applies to a full box.

At each six-unit checkpoint measure the peak column density,
physical and cell widths at half peak and half contrast, and the
largest mass fractions in periodic bands of widths 1/8, 1/4 and
1/2. Restrict the full columns to 64 equal radial bins. Use area
means for pressure and density and mass weights for all three
peculiar velocities after removing the local shear. Report signed
changes of scalar diagnostics and mean absolute and maximum
absolute changes of each profile across adjacent resolutions or
caps. Keep the signed energy and stress contributions. These are
measurements without a new spatial tolerance. They cannot establish
statistical stationarity, disc-size independence or magnetic transport.

## Synthetic receipt correction before any trajectory

The initial reader control in group sqf27p represented the completion
with a line feed already present and declared another stripped line
feed. The reader rejected this double terminator. Preserve that error.
Set the fixture to the single native line feed and test the extra
terminator as invalid. Repeat all eight controls in sqf27q. Require
all eight successes before the first history. The reader, executable
and limits are unchanged.
