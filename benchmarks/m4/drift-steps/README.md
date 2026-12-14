# Individual timesteps on the C03 Drift method (#14, #104)

The [64³ CFL-selected vortex tests](scale/README.md) extend the 16³
campaign below. Both charts reproduced the event stream and checkpoint
after a restart with pending gas deposits. At t = 1 both passed all
[field and spectrum comparisons](scale/RESULTS.md) against the shared
Drift solution and the independent CT128 reference.

The separate [two-bin quadrature experiment](stages/RESULTS.md) kept
second-order temporal convergence on prescribed splits at 16³.
Its wider schedule saved 28–29% of the previous mixed face solves.
More accurate synchronized controls still used fewer solves.

Use the Rust port of [draft #100](https://github.com/arm2arm/openmhd-rs-/pull/100)
from `aaf0eafd9b8858b0ded8b13259aaf112583e0744`. Its
[method](https://github.com/arm2arm/openmhd-rs-/blob/aaf0eafd9b8858b0ded8b13259aaf112583e0744/benchmarks/m4/mhd_local_steps/FREEZE.md)
assigns dyadic intervals from the cell CFL limits, restricts neighbours
to a factor of two, and posts one shared face integral with opposite signs
at the faster clock. Pending deposits are part of the predicted state and
checkpoint. Equal clocks dispatch to the ordinary Heun update. Keep the
[earlier cap-ladder failures](https://github.com/arm2arm/openmhd-rs-/blob/aaf0eafd9b8858b0ded8b13259aaf112583e0744/benchmarks/m4/mhd_local_steps/RESULTS.md)
separate from this experiment with measured clock widths.

## Changes under review

The CLI accepts `--projected-initial-v1 --cartesian-drift-hlld-v1 --mhd-local-steps-v1`
in that order. Append `--half-box-clocks-v1` for a controlled split.
The switch is explicit and applies only to Drift. Default CFL scheduling
still operates in both cases. Verify the actual saved method, cap, target,
per-owner ceilings and closure as well as the case digest on resume.
The historical compact dual-energy path remains opt-in. Drift uses total
energy. Keep the ordinary C03 path and its existing time-step failures
unchanged. No environment variable enables implicit global retries.

The execution schedule and the MPI weight forecast use the same
`mhd_parallel::time_bins::dyadic_work` limiter. The face work counts
refer to committed face intervals. Actual Riemann calls additionally
include full-stencil evaluations for the curl and screened correction,
and any second donor solve on a face. Measure the latter separately.
Each reported event includes the largest true residual of its solves,
including the projection that starts a mixed interval.

## Frozen short campaign

Require a single complete six-case C03 recovery and an immutable clean
build with formatting, strict Clippy and the local-step regression tests
before the physical cases. Run each independent case in its own REANA
workflow with four CPUs and 5 GiB, single-thread BLAS. The 8³ short
controls use two Rayon workers to reproduce the original trace header.
The 16³ refinements use four. A restart is a dependent replay on one
worker. Preserve all failed cases.

1. Reproduce the original Drift 8³ short vortex and blast scientific
   streams for fixed and rigid-rest charts with local time stepping
   disabled. Check one-bin endpoint bytes against the corresponding
   synchronized endpoint. Require the exact 2:1 bins in a separate
   four-macro control, a nonempty flux register after event two,
   restart on one thread with identical concatenated stream and final
   checkpoint, and rejection of the wrong clock law and face method.
2. On each chart run a 16³ periodic Orszag–Tang vortex to t = 1/64.
   Use [the C03 initial data, units and model](../../m2/c03/RECOVERY.md),
   binary64, γ = 5/3, the projected field, mesh-scaled correction and
   the Drift reconstruction. Keep the fixed Cartesian Voronoi metric
   in each simulation chart. No gravity, topology changes or MPI.
   Choose H = 1/2048, H/2 and H/4 with x < 0.5 limited to half of each
   width. Compare against synchronized Heun at H/32 on that chart.
   Include a synchronized run at H and one-bin local run at H.
3. Require the exact endpoint and times, zero retries, the prescribed
   half-box counts throughout, positive gas states, maximum absolute
   normalized budget 10⁻¹⁰ and true projection residual 10⁻⁹. Check
   the unit volume and the mean field. Report the volume-weighted
   dimensionless cell least-squares, face-mean and limited-face
   divergence RMS using the effective radius and 10⁻¹² field-scale
   denominator floor of C03. Require limited-face RMS ≤ 0.1.
   Compare density, pressure, velocity and magnetic field in volume
   L1 relative to the refined solution's corresponding L1 norm.
   Require all errors < 0.005 and decreasing magnetic error with
   measured order ≥ 1.8 on each halving. Treat a failed clock or
   physical check as a failure even if its endpoint appears accurate.

For a 16³ split the count of fine-interval faces is 3N³/2 + N².
Each half-interval has 2N² posts crossing a bin boundary, including
the periodic seam. Require 3N³/2 cell closes and 9N³/2 + N² face
posts per macro, with empty registers at synchronization. Measure
work and wall times independently of accuracy. A forced partition
is a convergence diagnostic. Production speed, CFL-driven clocks,
deforming metrics and distributed ownership require separate evidence.

## CFL-selected follow-up

After both short and refinement reviews pass, run two additional 16³
vortices at t = 1/64 using only the cell CFL limits and a loose ceiling
of 1/128. Omit the imposed half-box multiplier. Reuse the two matched
1,024-step workflows. Measure every bin population and accepted macro
width. Require at least two mixed intervals with pending flux at some
intermediate event. Check the dyadic event and closure counts, one post
for each sample in a mixed interval, empty registers at synchronization
and no retries. Apply the same positivity, divergence, mean, budget,
projection and 0.005 relative field error limits. A single CFL-selected
path gives no temporal order.

## Results, 12 December

Both [cd0f049ec1](../../../tests/reference/m4_drift/cd0f049ec1) and
[6258cfa6a4](../../../tests/reference/m4_drift/6258cfa6a4) passed all 12
short and 12 prescribed refinement workflows per build. The magnetic
orders were about 2.01–2.02. On the same builds both CFL-selected
cases **failed** the no-retry requirement. Of 31 fixed and 20 rigid
event rows, 14 and 19 respectively reported a retry. The archived
`cfl.json` files retain the event rows and original trace hashes.
The runner completed, but this schedule is ineligible for acceptance.
See the separate [synchronized MPI comparisons](slurm/README.md).

### Scheduling trial with a CFL reserve

Freeze the complete schedule at the start of the common interval.
Use 7/8 of each initial CFL bound for binning and the same factor on
the width proposed by the spread in limits. This leaves room for
intermediate increases in the wave speed. Check every new measured
bound in full, with the original stops and the same target time,
control clocks and accuracy requirements. This reserve is a project
choice for the opt-in local clock. Bump the local checkpoint format
to reject histories that would reconstruct the old bin map.

### Measured outcome on 0de1662a25

The [12 short checks](../../../tests/reference/m4_drift/0de1662a25/short.json)
and [12 controlled refinement cases](../../../tests/reference/m4_drift/0de1662a25/refine.json)
passed again. The two additional [CFL-selected REANA runs](../../../tests/reference/m4_drift/0de1662a25/cfl.json)
passed against the same-build global references without a retry.

| 16³ vortex | Events | Mixed intervals | Peak pending cells | Relative magnetic error | Limited-face divergence RMS |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed | 41 | 10 | 388 | 1.59 × 10⁻⁵ | 0.001643 |
| Rigid rest | 45 | 11 | 1,043 | 1.94 × 10⁻⁵ | 0.001678 |

The maximum normalized budget error was 1.09 × 10⁻¹³.
These short controls stop at t = 1/64 and use one process. They leave
full-duration stability, work reduction, deforming volumes and MPI
subcycling open. The separate MPI manifest had an argument lint and
a test import failure, recorded [here](../../../tests/reference/m4_drift/0de1662a25/separate-mpi-failures.json).

After correcting the driver lint and test import, the separate MPI
manifest passed strict Clippy and nine tests on REANA. The
[4bb85f41f7 checks](../../../tests/reference/m4_drift/4bb85f41f7/checks.json)
also record the workspace and release mesh checks.

### Longer CFL-selected vortex tests

On 13 December register two longer windows on the same 0de1662a25
release after both t = 1/64 rows pass. At t = 1/16 run a new fixed
and rigid-rest comparison with 4,096 global steps each. Keep the 16³
initial conditions, 1/128 local ceiling, four worker threads and all
CFL-selected checks unchanged. Compare the full time histories to their
own limits and the final primitive fields to the corresponding reference.
Require both local **and** reference limited-face divergence RMS ≤ 0.1.
If both comparisons pass, repeat to t = 1/8 with 8,192 global steps.
One workflow per run on REANA with four CPUs and 5 GiB. Keep an
unsuccessful result and stop extending this sequence on any failed gate.
Use the same reference timestep 1/65536 throughout. This measures
duration sensitivity at fixed spatial resolution.

### Measured duration at fixed spatial resolution

The [1/16](../../../tests/reference/m4_drift/0de1662a25/cfl-16.json)
and [1/8](../../../tests/reference/m4_drift/0de1662a25/cfl-8.json)
comparisons passed all four pairs on REANA. Each used its own
synchronized reference and local workflow. There were no retries.
The table reports the local endpoint with normalized magnetic error
against the corresponding reference. The three normalized divergence
RMS columns are the cell least-squares, face-mean and limited-face
measurements from the C03 trace.

| End time | Chart | Events | Mixed intervals | Relative B error | Cell LS | Face mean | Limited face |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1/16 | Fixed | 169 | 42 | 5.2434 × 10⁻⁵ | 0.01272 | 0.01272 | 0.00987 |
| 1/16 | Rigid rest | 180 | 45 | 5.4853 × 10⁻⁵ | 0.02765 | 0.02765 | 0.01077 |
| 1/8 | Fixed | 345 | 86 | 7.5583 × 10⁻⁵ | 0.03704 | 0.03704 | 0.03696 |
| 1/8 | Rigid rest | 353 | 88 | 8.3099 × 10⁻⁵ | 0.01959 | 0.01959 | 0.02933 |

The largest normalized budget discrepancy was 1.095 × 10⁻¹³.
At 1/8 the fixed case reached 0.03696 limited-face RMS and its global
reference reached 0.03694. The corresponding rigid-rest values were
0.02933 and 0.02932. Keep measuring this spatial error as gradients
steepen. These tests give no speedup estimate against a global run at
a comparable CFL limit. In the retained workflow directory, review the
earlier windows first and then run the following for each new phase.

```sh
python3 review.py "$RUNS" "$BASE" cfl-16 > "$RUNS/cfl-16.json"
python3 review.py "$RUNS" "$BASE" cfl-8 > "$RUNS/cfl-8.json"
```

### Quarter-time comparison

Register t = 1/4 after both 1/8 comparisons passed. Keep the 16³
resolution, clock settings, four independent workflows, cost per
workflow and all acceptance limits of the 1/8 experiment. Each fixed
or rigid-rest reference now takes 16,384 steps of size 1/65536.
The local cap remains 1/128. Compare each endpoint to its own
reference. Preserve any failure and stop extending this ladder.
Reconcile the four receipts with
`python3 review.py "$RUNS" "$BASE" cfl-4 > "$RUNS/cfl-4.json"`.

### Measured cost at comparable accuracy

All six pairs in the [work comparison](COST.md) passed their numerical
checks on REANA. Each single-bin endpoint matched the corresponding
global digest at 128, 256 and 512 steps. At 128 steps each of the four
relative errors was already smaller than the corresponding mixed result
on both charts. [Twelve new runs and the original four](../../../tests/reference/m4_drift/0de1662a25/cost.json)
show **no work saving** at 16³ and t = 1/8.

| Chart and clocks | Cell updates | Riemann solves | Projections | Largest relative error | Solver s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed, 128 equal | 524,288 | 3,145,728 | 256 | 0.00550% | 6.08 |
| Fixed, mixed | 416,116 | 4,251,648 | 346 | 0.00801% | 8.97 |
| Rigid rest, 128 equal | 524,288 | 3,145,728 | 256 | 0.00712% | 15.40 |
| Rigid rest, mixed | 512,007 | 4,349,952 | 354 | 0.00831% | 6.40 |

The ordinary global runs took 6.05 and 6.38 s. Elapsed times across
containers vary widely. The counts show the cost directly. The mixed
schedule reduced cell commits but increased face solves by 35.2% and
38.3%. The [local integrator](../../../crates/mhd-vector-pot/src/moving3/local_steps.rs)
reconstructs rates on all faces at a common projection time, including
faces that will not post a flux. Only 1,311,868 and 1,622,443 face
samples were requested. A cheaper operator must retain the full
induction defect, common-time CFL check and one shared flux on each
interface. Keep the synchronized baseline for this workload.

Run `python3 review_cost.py "$RUNS"` to verify the native traces,
endpoint errors and counts. Keep timing separate from correctness.

[Both 1/4 comparisons passed](../../../tests/reference/m4_drift/0de1662a25/cfl-4.json)
on REANA. Both references and both local trajectories met the
divergence bound of 0.1. All local events completed without a retry.
The maximum normalized budget error stayed below 1.10 × 10⁻¹³.

| Chart | Events | Mixed intervals | Largest relative error | Relative B error | Local limited-face RMS | Reference RMS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed | 656 | 164 | 0.01380% | 0.00962% | 0.043194 | 0.043194 |
| Rigid rest | 660 | 165 | 0.01274% | 0.01114% | 0.051317 | 0.051310 |

Velocity had the largest error on both charts. The smallest measured
local pressure was 0.00982. The agreement with the global solutions
does not determine the continuum accuracy or remove the work overhead
measured at 1/8.
