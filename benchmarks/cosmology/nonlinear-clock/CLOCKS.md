# Adaptive clocks in the matched 64³ box

Two PM512 trajectories and one PM256 trajectory reached a = 1 on 27 December 2026 UTC.
Holding the PM clock fixed and reducing η from 0.0025 to 0.000625
increased the number of short-range pair kicks by a factor of
**1.95046**. The first mixed interval moved from step 689
(a = 0.08725826) to step 435 (a = 0.04624125). Mixed intervals
increased from 976 to 1,230 out of 1,664. The finest occupied bin
rose from 5 to 6, or 32 to 64 subdivisions of its parent interval.
The PM256 run took 3,328 steps. Its first mixed interval began at
a = 0.08714925 (step 1,376). It used 1,953 mixed intervals, occupied
bins 0 through 5 and scheduled 446,199,544,167 pair kicks. The
PM256 calculation has a longer physical force split than PM512.
Only the pending joint run matches its two clock parameters.
The time, mesh, power and halo decisions require the complete
[five-history matrix](ADAPTIVE.md).

## Where the local clock was active

| Case | End of interval in a | PM steps | Mixed steps | Particle fraction in bins above zero | Scheduled pair kicks |
| --- | ---: | ---: | ---: | ---: | ---: |
| Coarse | 0.35355339 | 1,248 | 560 | 3.83% | 8,525,752,691 |
| Local | 0.35355339 | 1,248 | 814 | 28.02% | 13,466,072,877 |
| Mesh | 0.35355339 | 2,496 | 1,121 | 3.82% | 99,154,605,763 |
| Coarse | 0.59460356 | 208 | 208 | 48.38% | 18,569,125,443 |
| Local | 0.59460356 | 208 | 208 | 95.73% | 37,023,142,669 |
| Mesh | 0.59460356 | 416 | 416 | 48.28% | 106,156,800,301 |
| Coarse | 1 | 208 | 208 | 58.55% | 55,771,757,709 |
| Local | 1 | 208 | 208 | 94.70% | 111,138,789,471 |
| Mesh | 1 | 416 | 416 | 58.50% | 240,888,138,103 |

For each interval between saved outputs, sum the population above
bin zero at the start of each PM step times that step's Δ ln a.
Divide by 262,144 times the full interval in ln a. Step counts
alone would weight short intervals clipped at a snapshot as heavily
as full steps. The first PM step needed two mesh evaluations. The
rest needed one each. Of the 82,866,635,843 coarse and 161,628,005,017
local pair kicks, the last 208 steps account for 67.3% and 68.8%
respectively. These are operation counts. Each workflow requested
eight CPUs and 20 GiB and configured eight Rayon workers with one
thread for OpenMP and BLAS. The [coarse](../../../tests/reference/c1_nonlinear_clock/adaptive-1d7e6b3b46/clocks/coarse/verified.json)
and [local](../../../tests/reference/c1_nonlinear_clock/adaptive-1d7e6b3b46/clocks/local/verified.json)
receipts record nproc = 1 under that environment, cpu.max = max 100000
and memory.max = 21474836480. The records do not establish the
actual number of cores used.

## Verification

All three native packets downloaded from REANA passed the recorded
SHA-256 checks. Using CPython 3.12, [native replay](adaptive_packets.py)
reproduced all three clock summaries and twelve particle inventories. The
maximum total momentum drift divided by the sum of initial momentum
magnitudes was 2.95 × 10⁻¹⁴ for coarse, 5.98 × 10⁻¹⁴ for local
and 2.43 × 10⁻¹⁴ for mesh. All twelve outputs retained the original
262,144 particle IDs and masses. This audit leaves the matched
spectra and halo membership unmeasured.

The [compact replay](adaptive_clocks.py) checks the pinned launch,
solver, command, stdout digest and original native hashes for the
configuration, snapshot index and per-step bin counts. It checks
steps, bins, synchronization and totals before grouping them by
epoch. The particle digests and momentum values in this smaller
archive are carried over from the receipt. Recomputing them requires
the full trajectory. All four [reader controls](../../../tests/reference/c1_nonlinear_clock/adaptive-1d7e6b3b46/clock-controls/provenance.json)
passed separately on REANA with one CPU and 1 GiB apiece.

From this directory, reproduce the [coarse report](../../../tests/reference/c1_nonlinear_clock/adaptive-1d7e6b3b46/clocks/coarse/summary.json)
with `python3 -B adaptive_clocks.py --case coarse` and the [local report](../../../tests/reference/c1_nonlinear_clock/adaptive-1d7e6b3b46/clocks/local/summary.json)
with `python3 -B adaptive_clocks.py --case local`. Use `--case mesh` for the [PM256 report](../../../tests/reference/c1_nonlinear_clock/adaptive-1d7e6b3b46/clocks/mesh/summary.json). The unqualified
command requires all five native clock bundles and the final full
receipt archive. Each single-case command reports partial coverage.
