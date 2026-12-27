# Adaptive clocks in the matched 64³ box

The coarse PM512 trajectory reached a = 1 on 27 December 2026 UTC.
It used multiple short-range bins on 976 of 1,664 PM intervals.
The first mixed interval was step 689, from a = 0.0872582573 to
0.0874766758. The finest occupied bin was 5, with 32 subdivisions
of the parent interval. This is one of the [five registered
histories](ADAPTIVE.md). The time, mesh, power and halo decisions
require the complete matrix.

## Where the local clock was active

| End of interval in a | PM steps | Mixed steps | Particle fraction in bins above zero | Scheduled pair kicks |
| ---: | ---: | ---: | ---: | ---: |
| 0.35355339 | 1,248 | 560 | 3.83% | 8,525,752,691 |
| 0.59460356 | 208 | 208 | 48.38% | 18,569,125,443 |
| 1 | 208 | 208 | 58.55% | 55,771,757,709 |

For each interval between saved outputs, sum the population above
bin zero at the start of each PM step times that step's Δ ln a.
Divide by 262,144 times the full interval in ln a. Step counts
alone would weight short intervals clipped at a snapshot as heavily
as full steps. The first PM step needed two mesh evaluations. The
rest needed one each. Of 82,866,635,843 scheduled pair kicks, the
last 208 steps account for 67.3%. These are operation counts.
The workflow requested eight CPUs and 20 GiB and configured eight
Rayon workers with one thread for OpenMP and BLAS. The
[receipt](../../../tests/reference/c1_nonlinear_clock/adaptive-1d7e6b3b46/clocks/coarse/verified.json)
records nproc = 1 under that environment, cpu.max = max 100000
and memory.max = 21474836480. The records do not establish the
actual number of cores used.

## Verification

The full native packet downloaded from REANA passed the recorded
SHA-256 check. Using CPython 3.12, [native replay](adaptive_packets.py)
reproduced the four particle inventories and clock summary. The
maximum total momentum drift divided by the sum of initial momentum
magnitudes was 2.95 × 10⁻¹⁴. All four outputs retained the original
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

From this directory, reproduce the [partial report](../../../tests/reference/c1_nonlinear_clock/adaptive-1d7e6b3b46/clocks/coarse/summary.json)
with `python3 -B adaptive_clocks.py --case coarse`. The unqualified
command requires all five native clock bundles and the final full
receipt archive. Each single-case command reports partial coverage.
