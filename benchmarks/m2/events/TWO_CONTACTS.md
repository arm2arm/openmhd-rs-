# Two transient Voronoi contacts in nonlinear ideal MHD

15 December 2026 UTC. Registration before the first measurements.
This is a separate M2 experiment. Retain the 69-cell S20 decisions,
including the registered area, clock, fluid and field tolerances.

## Geometry and fields

Use 128 generators in a periodic unit cube. Keep the 64 stationary
quarter-grid centres and add 54 asymmetric stationary points with
dyadic displacements. Use two groups of five sites with the S20
geometry at (¼, ¼, ¼) and (¾, ¾, ¾). Their depth exponent is 28.
The first moves along x, the second along y. The nominal times of
closest approach differ by one part in 1,024 of the macro interval.
Use the exact represented inputs for all contact decisions.

Use code units, binary64, magnetic permeability one, ideal gas γ = 5/3,
unit pressure and density with harmonic amplitudes 0.1, 0.07, 0.03.
Set the centroid potential amplitude to 0.001, initial φ to zero, gas
velocity to (0.2, −0.1, 0.05) and imposed B to (0.2, 0.1, −0.3).
Initialize the total energy with the stored field on each actual
cell. Use the periodic metric shared-face curl, resolved limiters and
the default screened induction correction. Specify zero uniform mesh
translation separately from the site deformation velocities. Fix the two affine motions
over a macro interval of 0.1. Use the existing guarded event clock.

## Order and failure conditions

1. Build with locked dependencies and Rust 1.85.1. Compare the original
   initialization against an explicit default and check nonuniform
   pressure closure, magnetic mean and restart on the metric profile.
2. Independently bound both positive transient intervals, exclude every
   competing image over each triangle and enclose both area integrals.
   Require disjoint contacts, relative interval width ≤ 0.001 and root
   uncertainty ≤ 0.0001 of the positive lower area integral. Recompute
   the complete set of face components by rational clipping of the
   stationary cells. Reject any cell reachable by both moving sites.
3. Before any fluid evolution, independently check the complete clock,
   its positive rounded witnesses, every face window and all three
   nested schedules. Check all 128 initial states and physical box sums.
   Reject any change in the initial words, mesh, times or executable.
4. Only after these checks pass, run levels 8, 9 and 10 separately.
   Preserve physical stages and reconstruct signed and absolute exchanges
   on common bins for the eight flux channels. Apply the original
   positivity, geometric, mean, conservation, energy and exposure checks
   on both contacts. Require the finest relative area error ≤ 1% on
   each, and both adjacent flux and state comparisons ≤ 1e−4. Report
   the actual differences on both pairs. Passing the tolerance alone
   cannot show a decreasing error. Require decreasing gas and magnetic
   endpoint differences for a convergence claim.

Each reference check has one CPU and 4 GiB. Each native case uses four
threads and 16 GiB. Allow 30 minutes for the clock and 12 hours per
physical branch. Keep each release conditional on prior checks. This
experiment makes no claim about an arbitrary number of moving sites,
state-dependent motion, the full-period waves or MPI.

## Preflight history

At `75e92216` the material test failed on nnewl2 and REANA because
resolved limiters require a separate uniform mesh velocity. The dependent
clock never started. The corrected input passes the zero vector explicitly.
The unsplit case remains a rejection test. All physical inputs and
thresholds are unchanged.

At `befd4e31` all five material tests passed on nnewl2. The 128-cell
initialization stopped before emitting any state. A tetrahedral volume
computed from the rounded vertices was negative. Use the validated
local face fan when available, as in the oblique-wave integration.
Require positive retained weights, the original cell volume tolerance
and the analytic box mass. Keep the 69-cell integration path unchanged.

## Checked clock and ongoing evolution

On source `508ca553`, nnewl2 job 3061 and REANA each passed the
six material tests. The locked REANA workspace check passed formatting,
strict Clippy and 954 tests, with 10 ignored. The test build used
optimization level one with overflow checks and debug assertions.

Jobs 3062 and 3064 produced and independently checked the
[initial state, contact times and schedules](../../../tests/reference/m2c_oblique_wave/two-contact-clock-20261215/review.json).
The 128-cell box had mass one, magnetic mean (0.2, 0.1, −0.3) and
maximum initial pressure error 2.221e−16 or smaller. Rational clipping
recovered all 1,066 face components and confirmed a positive rounded
witness on each. There were three interior births and three interior
retirements. Both transient witnesses lie strictly inside their
respective intervals, at ticks 349525 and 350549 of 1048576.

| Level | Guarded intervals | nnewl2 run |
| --- | ---: | ---: |
| 8 | 415 | 3069 |
| 9 | 821 | 3068 |
| 10 | 1,392 | 3067 |

Job 3106 replayed the first two intervals of each branch for a
transport check before the events. Complete traces, both transient area
integrals and both adjacent flux and state comparisons remain pending.
Job 3107 depends on successful completion of all three branches.
The endpoint trend compares the largest normalized gas L1 channel
and the volume-weighted vector L1 field difference. The upper bound
on the finer field difference must fall below the lower bound on
the coarser one. These comparisons concern the registered trajectory
only. A broad M2 convergence claim requires additional evidence.

### Reproduce the clock

Run from the repository root with Python 3.10 or later. The second test
regenerates the literal and reference from the registered parameters
and checks the compressed native output, including rejection controls.

```sh
python3 -B benchmarks/m2/events/test_two_contacts.py -v
python3 -B benchmarks/m2/events/test_two_contact_levels.py -v
```

For a new native run, create the input directory with
`python3 -B benchmarks/m2/events/two_contacts.py reference` in a fresh
working directory using the script's full path. The final argument in
`reference/arguments.json` contains embedded newlines. Pass the JSON
list as separate arguments via Python subprocess without shell splitting.
Use the release example `m2c-event-initial` with `--two-contacts`, then
`--certify-event-windows` or `--refine-event-level 8`, `9` or `10`,
then the four resource limits `120000 100000 50000000 128` before
the JSON list. Review the clock before starting the physical levels.
