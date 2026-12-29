# Does the inclined-tube comparison survive the first grid doubling?

Registered 27 December 2026 UTC for [#9](https://github.com/arm2arm/openmhd-rs-/issues/9).
The [original fixed, comoving and boosted N = 16 histories](../RESULTS.md)
use a periodic 1 × 1 × 2 domain with cubic cells. The old direct
Fourier candidate requires equal counts in all three directions.
It therefore falls back to conjugate gradients in this box. Isolate
the effect of allowing different transform lengths before refining.
Keep the original [figure comparison](../FIGURE15.md), including the
fixed-grid discrepancies. No limit is taken from the plotted curves.

## Solver and observations

Use the [original physical setup](../PROTOCOL.md), binary64, γ = 5/3,
unit density and pressure, the same periodic potential at Cartesian
centroids, shared-face curl, Drift face reconstruction, two residual
passes and the same volume-based diagonal scale. Change only the
linear solver candidate via an explicit method stored in checkpoints.
Keep all older method tags and their lattice eligibility. Infer each
axis count from the uniform spacing, verify the product and require
a bijection between periodic lattice sites and owners. Use the actual
first-row symbol on this lattice. Check each direct result against
the full sparse normal operator at the original 10⁻¹¹ tolerance.
Keep the conjugate-gradient fallback. No change to the equations,
timestepping or origin convention is permitted.

Repeat the fixed, comoving and B1 joint-boost trajectories at N = 16,
then at N = 32, with N × N × 2N cells. Keep Δt = 1/(64N) and the
same physical stop t = 1/16. This is one x-cell crossing at 16
and two at 32 relative to the fixed mesh. Save the original full
cells and all three divergence diagnostics at every eighth step
at 16 and every 64th at 32, including both endpoints. Record both
stage diagnostics at every step. Report the conjugate-gradient
iteration count and maximum right-hand-side norm across the two
passes after each stage. Require an assembled Fourier plan and
at least one stage with norm above 10⁻³⁰ and zero iterations per
trajectory. Record any iterative steps. This does not measure speedup.

Apply the [original engineering checks](../PROTOCOL.md#preflight-and-reduction),
including conservation, positivity, initial gas, potential and curl
orientation, lifted positions, mean field, geometry, projection and
the joint-boost limit. Require each trajectory to start with its
own resolution's seed positions, potential and magnetic field. At
16 require the original initial data and compare all nine frames
with the archived iterative history for the same motion. Limit the
maximum absolute difference of each conserved integral per volume
and of pressure to 10⁻⁸. Limit both the maximum vector difference
in magnetic field and in potential divided by 10⁻³ to 10⁻⁷. These
are solver consistency checks for the short trajectory only.

Report the initial energy divided by its continuum value, the
terminal energy divided by the run's initial energy, the mean
absolute axial field divided by initial RMS field, the three RMS
divergences and the mean vector error against the exact integer
translation of each discrete starting field, divided by 10⁻³.
Compare the two grids at the same time. A single doubling cannot
establish an asymptotic order or general moving-mesh accuracy.
Translation relative to comoving owners is zero. Keep the magnetic
forces and do not reset any field to its translated value.

## Releases and replay

Use a formatted, strict Clippy-checked, locked offline Linux release
with LTO off and 16 codegen units. On REANA run each library, example
and independent Python control separately with one CPU and thread,
including the test harness and BLAS, 2 GiB for Rust and 1 GiB for
Python. One transform control also compares four Rayon workers,
so allocate that test four CPUs. Submit all ready peers together.
After the controls pass, submit both seeds. After both seeds pass,
submit the three 16 histories. Require the complete 16 comparison
before the three 32 histories. Use four CPU threads and 12 GiB per
seed or trajectory, one process, one BLAS and OpenMP thread, and
the 5,400 second cap. Stop on a failed prerequisite and retain the
result. Do not start a longer crossing under this registration.

    ./solver TEST --exact --nocapture
    python3 -B test_rectangular.py Rectangular.test_NAME -v
    timeout 5400 ./solver rectangular MOTION N 4
    python3 -B rectangular.py rows --through LEVEL

Use MOTION in seed, fixed, comoving, boost, and LEVEL in seed, 16, 32.
The output header is `INCLINED_RECTANGULAR_V1 MOTION N STEPS DT`.
Use the previous FRAME, C, S and END records, with a new
`F STEP STAGE ITERATIONS RHS_NORM` immediately after each S record.
Keep every workflow identity, solver and input digest and native
stdout, with lossless compression for seeds and histories. The
reader returns 0 for successful checks, 1 for missed measurement
limits and 2 for invalid evidence.

## Geometry capacity correction, before the second build

On the initial build at `17248ada24` the [19 controls and the
16 seed](capacity/provenance.json) completed. The [32 seed](capacity/seed-32.txt)
stopped at the geometry capacity check, before initialization.
The 65,536 cells exceeded the default product limit of 32,768.
No trajectory started. Keep the failed record.

Use the existing `--features moving-mesh/large-geometry-budget`
for each binary in a new release. The product limit is then
262,144. Do not edit the limits or change the grid, workflow
memory or measurement criteria. Check the requested cell count
against the compiled capacity before allocating sites. Repeat all
controls, including a new capacity control, then both seeds in
new workflows. Require the 16 seed to match the first release
byte for byte. Continue only on full prerequisite success. Use
`rct27s`, `rct27a` and `rct27b` as the three new physical groups.
