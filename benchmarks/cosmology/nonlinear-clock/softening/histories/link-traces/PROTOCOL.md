# Which clocks act on the particles connecting the two halo pairs?

30 December 2026 UTC, after `92d651e9b`, for issue #66.
[Final snapshots](../bridges/RESULTS.md) show that local-only and
PM-only clock refinement connect the two pairs through different IDs.
Both are separate on coarse and joint. Moving the coarse positions
linearly by up to one PM cap at their final velocities cannot join either
pair. The [full history comparison](../RESULTS.md) still fails one
halo count. Do not repeat that validation, change a tolerance or use
the following diagnostics to qualify any solver.

## Cohort and observable

Select **all** endpoints of critical or indispensable links for any
of the four Rust clocks at ε = 0.02 in [the prior table](../bridges/margins.tsv).
Use this same fixed set of IDs at every epoch. The selection is
retrospective. It does not represent the whole population.

Add optional tracing to the synchronized 3D block integrator. Record
the *actual* bin assigned by the solver at the start of each PM step,
the start and end x, q, total g and PM g, the momenta after the opening
and before the closing PM kicks, and the changes in q at each short
force bin. Attribute each actual short kick to the bin that executed
it, including reciprocal kicks received from faster neighbours. Measure
changes after fused operations. Do not reconstruct short impulses
from a difference between two forces. With tracing off, preserve the
existing API, arithmetic, reports and file formats.

Keep the [original clock settings](../PROTOCOL.md), periodic 100
comoving Mpc/h cube, 64³ equal masses, 512³ direct-bucket Gaussian split
TSC mesh, spline ε = 0.02 comoving Mpc/h, binary64 and maximum bin 12.
Peculiar velocity is q/a in km/s and g = −∇(a Φ) in box units.
Use the same 8 workers, 20 GiB and one BLAS/OpenMP thread per run.
This is collisionless gravity with no fluid or magnetic field.

## Preflight and short replays

1. Build on the existing Linux x86-64 release profile, LTO disabled
   and 16 codegen units. On REANA run each new Rust test, the existing
   two endpoint tests and the four existing box example tests as
   separate concurrent workflows. Cover mixed bins, repeated endpoints,
   ordering, invalid IDs, failed advances, sparse impulse accounting
   and opt-in CLI output. Require bitwise equality with untraced
   trajectories on the fixtures. Use one thread per harness, one CPU
   and 2 GiB. Require all methods to pass.
2. Repeat only the [four late controls](../SHORT.md) at ε = 0.02 from
   the identical archived clustered state at a = 1 to 1.0048. Require
   exact SHA-256 agreement with **every original native file** for each
   traced run, including the two snapshots and the clock log. Verify
   sparse endpoints, assigned bins and impulse accounting before
   accepting the traces. Stop escalation on any discrepancy.
3. At each a = 0.3535533905932738 and 0.5946035575013605, restart each
   of the four original histories for exactly its next archived PM
   interval. Authenticate the full snapshot, stored momenta and clock
   log. Require an exact replay of the archived step times, bin
   populations, pair kicks per bin and finest interval count. A cold
   restart uses two PM evaluations where the uninterrupted trajectory
   reuses the start force and needs one. No archived particle output
   exists at those next steps.
4. Alongside the eight original intervals, use each **coarse** input
   and the same coarse end time with each other clock. These six
   additional cases isolate the immediate effect of the changed
   settings starting from the same material. Preserve the PM cap and
   any end clipping. Check the entire input state, the clipped end
   and complete sparse records. All these intervals are diagnostics
   on saved material. No subsequent long simulation follows.

Use a separate concurrent REANA workflow per ready case. Require the
first two stages before the intermediate restarts. Use only archived
read-only reductions, staging, build and static checks locally. Keep
the executable hash, original file and clock hashes, resource requests,
workflow receipts, compressed traces and replay commands.

## Comparison

For each ID and PM interval independently reconstruct the dyadic bin
from the starting force and registered H(a) rule. Require matching
IDs and position and q at both native snapshots, consecutive steps
to share all synchronized data exactly and all trace values to be
finite. Kicks below a particle's assigned bin must be zero. Sum
short impulses over bins against the measured change in q between
PM kicks, allowing roundoff of 10⁻¹¹ times the larger of one, the
two momentum magnitudes and the sum of absolute impulse magnitudes.
Keep all original scientific thresholds unchanged.

Report the 11 separations and signed margins at all three saved output
epochs. Compare minimum-image positions, peculiar velocities, starting
forces, physical bin widths in ln a and short contributions from
faster neighbours. For the common starts, compare changes in x,
q, short and PM impulses with coarse. State whether discrepancies are
already present before the measured kick. Separate a difference in
inputs from an error of the integrator. A few replays cannot identify
the first disagreement in an unsaved interval, establish convergence
or support changing the force or clock rule.
