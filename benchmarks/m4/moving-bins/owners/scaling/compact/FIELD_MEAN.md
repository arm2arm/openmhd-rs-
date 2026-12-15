# Ordered magnetic mean across rank boundaries

On the 16³ periodic wave with eight ranks, the maximum number of
predicted magnetic rows on one rank fell from 4,096 to 2,604
(**36.4%**) over the 12 mixed ticks. The check still reproduced the
serial history, including the three independent divergence reports at
every common close. The largest field array shrank. The extra agreement
messages increased the estimated total communication on all five paired
layouts. Keep this option experimental.

## What moved

Use the [owner Lloyd route](OWNER_LLOYD.md) as the control. On each
mixed tick, the control sends every predicted magnetic field row to
one rotating rank in addition to the gas stencil subscribers. The
reviewer computes the volume-weighted mean in catalogue order. The
new `MovingSteps3::distribute_partitioned_mean` splits that same order
into intervals of at most ⌈N/P⌉ cells for N cells on P ranks. For each
interval it selects the unused rank already subscribing to the most
rows, breaking ties in rotating rank order. Each rank reviews at most
one interval. It can still receive more field rows for its gas stencil.

The [ordered check](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned/predict/mean.rs)
sends the running volume and three weighted field components directly
to the next reviewer. It never rounds a separate partial sum before
adding it. The sealed handoff binds source, destination, interval, stage
time bits and tick. Check complete field coverage and agree on every
handoff before proceeding, including on idle ranks. The last reviewer
applies the [same componentwise tolerance](../../../../../../crates/mhd-vector-pot/src/moving3/stage.rs)
of 1e−9 times the configured field scale. The mean is a diagnostic.
It never changes the field.

## Measurements on REANA

Solver `cc16b02bd02a93276b1ca89949defcd39cd3f18c` passed formatting,
strict Clippy, 1,002 workspace tests and three MPI tests. The ten
release-scale tests were skipped in that workspace run. The two
[fixtures](OWNER_LLOYD.md#matched-trajectories) retain the same periodic
binary64 units, γ = 5/3, four windows and 16 ticks. The larger wave
uses the same physical time and 16³ cells. All 17 cases passed,
including the uneven three-rank gas cut (22, 22 and 20 review rows)
and the two-to-four rank restart with 32 pending cells. The first
request for the three-rank case failed before creating a workflow.
The retry used identical inputs and supplies the only result.

The peak counts every field row needed for either the mean or the gas
stencil on the busiest rank at any mixed tick. Imports sum remote rows
over all ranks and mixed ticks. The two final columns show trial minus
control in bytes. The last column also accounts for the estimated
change in rank-agreement payload.

| Case | Ranks × workers | Peak rows | Imported rows | Receive counter Δ | Including agreements Δ |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4³ gas | 4 × 2 | 64 → 64 | 2,304 → 2,304 | +8,640 | +54,720 |
| 8³ wave | 4 × 2 | 512 → 500 | 17,088 → 17,058 | +7,440 | +53,520 |
| 8³ wave | 8 × 1 | 512 → 451 | 33,734 → 33,090 | +23,968 | +497,056 |
| 16³ wave | 4 × 2 | 4,096 → 3,280 | 97,792 → 97,344 | −9,280 | +36,800 |
| 16³ wave | 8 × 1 | 4,096 → 2,604 | 169,186 → 162,186 | −230,272 | +242,816 |

Each predicted field row is five binary64 words including identity and
clock. The receive counter adds one 144-byte sealed packet and 8P(P−1)
bytes of size words per handoff. There are P−1 handoffs on each mixed
tick in these layouts. The [direct transport](../../../../../../apps/openmhd-mpi/src/transport/direct.rs)
also checks the size table and the message shape. Each handoff then
needs a receive agreement. The final reviewer checks the mean once.
Those extra [agreement calls](../../../../../../apps/openmhd-mpi/src/transport.rs)
exchange 32-byte digests outside the application counter. The inferred
additional nonlocal payload over 12 ticks is
`12 × [3(P−1)+1] × 32P(P−1)` bytes. This counts logical receives
and excludes MPI protocol overhead. Neither column measures wire
traffic or elapsed time.

## Two-node measurements on Slurm

All 12 MPI runs of the 16³ wave matched the native checkpoint from
serial job 4852 byte for byte. Jobs 4854 and 4856 ran three pairs
each, alternating the starting mode and keeping CPU placement fixed
within each allocation. The cluster was shared with other jobs.
The [rank records](../../../../../../tests/reference/m3_field_mean/cc16b02bd0/slurm.json.gz)
reproduce all 16 ticks, including the four divergence reports, with
the same field counts and receive deltas as on REANA. Job 4857 checked
the original files and each rank log. Job 4858 passed 135 tests across
20 suites, including eight checks of this archive.

The entries show medians over three runs, from the owner Lloyd control
to the split mean. Wall time includes launching the step and producing
the output. Advance time is the largest accumulated solver time on
one rank. Peak memory is the highest process VmHWM on any rank in a
run, including arrays outside the mean calculation.

| Ranks × workers | Wall (s) | Slowest rank advance (s) | Peak (KiB) |
| --- | ---: | ---: | ---: |
| 4 × 2 | 28.558 → 28.509 | 21.538 → 21.512 | 527,684 → 527,708 |
| 8 × 1 | 34.924 → 34.913 | 27.707 → 27.697 | 427,408 → 427,636 |

On both layouts the split mean took longer on one pair and less time
on two. Every paired advance time changed by less than 0.81% and
every peak changed by less than 0.33%. The smaller field array gave
no clear speed or process memory benefit on this fixture. Keep the
existing control for timing future changes. Both layouts use eight
CPUs, so these measurements cannot establish scaling with core count.

## Reproduction

Use the [same build and arguments](OWNER_LLOYD.md#reproduction) at the
mean solver revision. Keep `--owner-lloyd` for both variants and add
`--split-mean` immediately after it for the trial. For the larger
wave append `16` after `forced` or `assembly`. The [archived runner](../../../../../../tests/reference/m3_field_mean/cc16b02bd0/mean_case.py.txt)
records each case's flags. Run the tests on the current checkout.

```bash
d=benchmarks/m4/moving-bins/owners/scaling/compact
python3 -B "$d/test_owner_velocity.py" -v
python3 -B "$d/test_field_mean.py" -v
python3 -B "$d/test_mean_scaling.py" -v
```

[REANA traces](../../../../../../tests/reference/m3_field_mean/cc16b02bd0/reana.json.gz)
include the original clocks, pending ledger, field subscriptions and
divergence summaries. Compare serial images only within each build.
The [two-node runner](mean_scaling.py) at revision
`16b6f7455a09cae1df663f72904453837fcdb179` compares three alternating pairs
against one serial image on the same cores. It checks affinity,
native image bytes and all mixed field subscriptions.

This control uses a rotating rank for the gas budget and velocity.
The [next comparison](GAS_FOLD.md) distributes both reductions. The
accepted geometry, synchronous fields and rollback parent remain
global. The four common closes keep their existing full calculation.
M3 still requires distributed state through acceptance and recovery,
followed by repeated scaling tests on the integrated solver.
