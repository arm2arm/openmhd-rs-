# How often the moving solver changes Peano–Hilbert owners

14 December 2026 UTC · [Plan](PLAN.md) · [Measurements and hashes](../../../../../../../tests/reference/m3_moving_owners/d7c327fa87/checks.json) · [Assembly comparison](../README.md)

**Check once at the start of each synchronized mixed window.** In this
two-bin test that is once every four fine ticks. The four windows start
at ticks 1, 5, 9 and 13. Both models assign owners at startup. When
the fast and slow halves swap at tick 9, the existing commit model
changes the cut once. Counting intermediate magnetic predictions keeps
the initial cut for all 16 ticks. Every timed MPI trajectory and every
native final checkpoint matches serial.

This is an opt-in MPI policy. It has no wall-clock interval. The
[decision rule](../../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned/balance.rs)
computes the peak and mean on the previous assignment. In this example
a new cut is considered only when the peak **exceeds** 115% of the
mean. Accept the new cut only when its peak plus the configured cost
of changing owners is strictly lower. Both measurements use zero cost.
The public API lets the caller choose both parameters.

## What changes in the forecast

* `assembly` weights a cell in bin b by its 2ᵇ scheduled commits. In
  the two-bin test each slow cell weighs 1 and each fast cell weighs 2.
* `work` calls [`distribute_assembly_work`](../../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned.rs).
  Each intermediate tick also charges one derivative row and one
  physical magnetic field row per cell. The three intermediate ticks
  bring the weights to 7 and 8. The replicated synchronized solve is
  excluded. Neither timings nor iteration counts enter the decision.
* A fresh session, a pending checkpoint restored to a new layout, or
  a changed permanent ID catalogue requires a fresh partition. A
  pending restart forecasts the entire window. The [manual migration
  API](../../../balance/README.md) remains available inside a window.
  The changes below are logical cell assignments at synchronization.
  The face solver assigns work separately at each common-time sweep.

For the 8³ switching wave the busiest rank reached exactly 552 units
against a mean of 480. It retained its owners. At 16³ the post-switch
peaks were 8,776 against 7,680 on four ranks and 4,392 against 3,840 on
eight. The [replay](replay.py) checks each previous peak by exchanging
the fast and slow counts on the old placement. It compares each
forecast with the actual commits and intermediate rows.

### Worst peak divided by mean across the four windows

Entries count intermediate matrix rows and transpose columns. Work
uses commits and both magnetic predictions for **both** methods. A
ratio of one is perfect balance for that column. The gas control
keeps its fast half throughout.

| Job | Ranks × workers and model | Owner changes | Commits | Entries | Work |
| --- | --- | ---: | ---: | ---: | ---: |
| 2261 | 4 × 4 assembly | 2,560 | 1.0000 | 1.5000 | 1.4000 |
| 2261 | 4 × 4 work | 0 | 1.4284 | 1.0713 | 1.1427 |
| 2262 | 8 × 2 assembly | 3,328 | 1.0000 | 1.5000 | 1.4000 |
| 2262 | 8 × 2 work | 0 | 1.4297 | 1.0723 | 1.1438 |
| 2258 | 8 × 2 assembly | 416 | 1.0000 | 1.5000 | 1.4000 |
| 2258 | 8 × 2 work | 0 | 1.4375 | 1.0781 | 1.1500 |
| 2259 | 8 × 2 assembly | 0 | 1.0000 | 1.5000 | 1.4000 |
| 2259 | 8 × 2 work | 0 | 1.2500 | 1.0781 | 1.0063 |

## Timing on nnewl2

At 16³ four ranks of four workers finished in **22.12 s** with the
new weights. Median wall time fell by 5.37% on four ranks and 2.34%
on eight. Both layouts improved in all four pairs, even though advance
payload increased by 2.82% and 4.58%. The single 8³ wave and gas
comparisons were 0.88% and 2.80% slower with the new weights. Commit
balance deteriorated in every comparison. Keep this option available
for repeating the 16³ wave. Keep the existing defaults until irregular
and larger meshes have been measured.

| Job | Ranks × workers and model | Wall s | Advance s | Advance MiB | Peak MiB per rank |
| --- | --- | ---: | ---: | ---: | ---: |
| 2260 | serial | 54.64 | 50.40 | — | 356.85 |
| 2261 | 4 × 4 assembly | 23.38 | 16.84 | 1903.24 | 600.55 |
| 2261 | 4 × 4 work | 22.12 | 15.68 | 1956.92 | 597.41 |
| 2262 | 8 × 2 assembly | 28.84 | 22.19 | 3017.29 | 596.93 |
| 2262 | 8 × 2 work | 28.16 | 21.61 | 3155.59 | 595.58 |
| 2258 | serial | 6.52 | 5.55 | — | 53.77 |
| 2258 | 8 × 2 assembly | 5.67 | 2.63 | 239.84 | 228.27 |
| 2258 | 8 × 2 work | 5.72 | 2.65 | 246.22 | 230.57 |
| 2259 | serial | 4.82 | 4.00 | — | 61.21 |
| 2259 | 8 × 2 assembly | 5.37 | 2.39 | 57.38 | 243.43 |
| 2259 | 8 × 2 work | 5.52 | 2.57 | 57.48 | 239.98 |

Jobs 2261 and 2262 ran concurrently across two nodes with disjoint CPU
bindings. Each used four paired trials alternating which method ran
first. Times are medians, memory is the largest rank VmHWM, and the
serial and 8³ controls ran once. Wall time includes launch and output.
Advance is the maximum time in the integration routine across ranks.
Payload sums nonlocal receive bytes during advance. The paired trials
shared node memory and network resources. They do not measure scaling
beyond 16 cores or isolate the cost of the cut itself.

## Validation and reproduction

The periodic unit cube uses the [moving midpoint method](../../../../METHOD.md),
binary64, γ = 5/3, unit magnetic permeability and no gravity. The
oblique waves use prescribed motion. Job 2259 uses the plane-constrained
regularized gas fixture. All three controls end at 1/512 with fixed
incidence, positive pressure and density and zero rejected trials.
Maximum geometric conservation error stayed below 3.41e-13, maximum
absolute budget component below 1.28e-14 and projection residual below
1e-11. The respective limits are 1e-12, 1e-10 and 1e-9. These results
do not qualify topology changes or a distributed cosmological run.

1. Job 2253 ran the locked workspace tests at `3e87305a69` on Rust
   1.85.1 with 926 passed and 10 ignored. Job 2254 built the
   [MPI driver](../../../../../../../apps/openmhd-mpi/examples/moving-owners-mpi.rs)
   at `d7c327fa87` with Rust 1.97.1 and Open MPI 5.0.10. Strict MPI
   Clippy, 175 release library tests and 26 MPI tests passed.
2. Jobs 2256 and 2257 checked direct and relayed exchanges on four
   ranks. Both rejected a different weight model on rank zero and
   passed the existing communication failure and retry controls.
3. Jobs 2258 and 2259 both restored a pending four-rank checkpoint
   on eight ranks. Job 2263 [compared the native files](../../metric/images.py)
   against the earlier assembly build. All three endpoints and both
   pending states [matched](../../../../../../../tests/reference/m3_moving_owners/d7c327fa87/images.json)
   after excluding build identity and the enclosing checksums. Within
   this build all checkpoint comparisons use the complete native file.
4. Use the [launch instructions](../../metric/README.md#checks-and-reproduction)
   and [runner](run.py) with the driver above. Run `wave` and `gas`
   concurrently. After both pass, run `serial` and then the two
   `measure` jobs with the serial directory as their argument.
   Job 2264 passed 25 archive tests, including six for this model.
   Recheck the archive from the repository root with Python 3.11 or later.

```sh
dir=benchmarks/m4/moving-bins/owners/projection/assembly/work
python3 -B "$dir/test_work.py" -v
python3 -B "$dir/replay.py" tests/reference/m3_moving_owners/d7c327fa87
```
