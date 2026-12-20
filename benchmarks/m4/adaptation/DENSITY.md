# Mass-triggered edits during multilevel self-gravity

Registered 20 December 2026 UTC for #13, #14 and #15. This experiment extends the
[gas migration comparison](OWNERS.md) to a nonlinear initial density field,
three gravity bins and cell-integrated particle-mesh forces. It covers the
opening transient in a nonexpanding cube. It cannot qualify a collapse time,
an expanding solution, a tree correction or rank-local tessellation.

The [quarter-box follow-up](LIVE.md) tests pending transfers on two ranks
and carries transported volume weights through the adaptive gravity block.
It preserves the original half-box result below.

## Physical control

Retain the irregular periodic unit cube, 64 gas generators, 64 live particles,
γ = 5/3, pressure one, G = 1, total energy, binary64 and the magnetic field,
velocity and capped Lloyd motion from the [joint fixture](GRAVITY.md).
Evaluate the initial density at each cell centroid as
1 + 0.68 sin(2πx) + 0.16 cos(2πy) + 0.08 sin(2πz).
At each synchronization before a block, permit at most one mass-based edit.
Use the same lower and upper thresholds throughout, 0.36/64 and 1.45/64.
Prefer a merge when both are eligible. No action is required if neither is
eligible. Record the selected persistent IDs and explicitly count rapid
retirements of new cells.

Run 16 blocks of width 2⁻²⁰ in code units. Use [held pair forces](../gravity-clocks/held/README.md)
with three dyadic levels assigned by the persistent counter modulo three for
both species. Compare against level two everywhere. Recompute the level
catalogue and live volume-CIC gas weights on the current cell geometry,
with an 8³ spectral PM grid and point CIC for the particles. Within each
block use four gas windows, each with a 2:1 gas hierarchy. Migrate once per
window on the mixed-clock MPI path.

## Tests

Use the release `adaptive-mpi` example with arguments
`serial|1 new|CHECKPOINT owner-density-{mixed,fine}-{one,half,end} OUTPUT`.
The first stop is a single-block pilot. Require both pilots and a two-node
mixed pilot with exact serial recovery before longer comparisons. Check
the matched serial and four-rank mixed endpoints, an eight-block prefix
on two ranks followed by a four-rank restart, and a serial all-fine
gravity reference. Verify all five gas integrals across remaps and total
mass, momentum, and mechanical work over each block to 1e−10 in code
units. Reject nonpositive pressure or density, missed clocks, extra trials,
force reciprocity errors above 1e−10, GCL residuals above 1e−12 or
projection residuals above 1e−9. Require unique rank coverage, matching
migration counts, actual pending transfers, and at least two splits and
two merges for repeated edit coverage.

Measure PM potential energy as deposited energy less the particle
diagonal. Separate jumps at edits from evolution over each block.
Record maxima of the cell least-squares, arithmetic-face and limited-face
magnetic divergences before and after each edit and at each block end.
Report every threshold exceedance separately from integration, conservation
and restart checks. Keep the 1e−10 magnetic diagnostic from the
[crossed-wave controls](volume/work/flux/refine/fluid/cadence/motion/crossed/PLAN.md).
A successful transport check alone cannot qualify the field or the total
energy error.

## Measured opening transient

The [build](../../../tests/reference/m4_adaptation/6968b3bd5f/checks.json)
at `6968b3bd5f` passed formatting, strict Clippy and 1,138 release
workspace tests, 32 MPI tests and ten separately launched geometry
tests on nnewl2. Jobs 6226–6228 were the single-block controls.
The [recorded trajectories](../../../tests/reference/m4_adaptation/6968b3bd5f/density-results.json)
ended at 2⁻¹⁶ in code units. The mixed and all-fine gravity schedules
selected the same IDs in all 16 blocks. Three merges, eleven splits
and two unchanged blocks took the gas from 64 cells to 72. No newly
created cell was retired. This exercises an initial adjustment to
the density profile. It does not show continuing adaptation through
collapse or convergence of the force discretization.

| Job | Segment | Gas commits | Gas transfers | With pending flux |
| --- | --- | ---: | ---: | ---: |
| 6228 | Four-rank pilot | 380 | 76 | 32 |
| 6230 | Two-rank prefix | 3,108 | 228 | **0** |
| 6233 | Four-rank direct | 6,668 | 1,228 | 500 |
| 6234 | Four-rank continuation | 3,560 | 628 | 236 |

Both four-rank endpoints matched the mixed serial run (6231) byte
for byte. The two-rank prefix and four-rank continuation reproduced
every corresponding serial block record. All force evaluations,
edits, exchanges, counts and gas budgets passed their runtime checks.
**The two-rank prefix failed the pending-transfer coverage check.**
Job 6259 stopped at this check. Job 6261 emitted the full measurements
before reporting the same failure. The four-rank results cannot
establish that a two-rank cut transfers a nonempty pending register.

The all-fine serial comparison (6232) differed at the endpoint by
2.23e−16 or less in mechanical energy and 5.56e−17 or less in
deposited potential energy. Across both schedules, minimum pressure
exceeded 0.99752, GCL residuals stayed below 2.67e−15, and the
largest difference between mechanical energy change and kick work
was below 1.75e−15 per block.

**The combined energy and magnetic diagnostics remain unqualified.**
Summing the changes in mechanical plus deposited potential energy in
the mixed run gave +0.00261637 during edits and −6.62e−8 during
evolution. The largest single edit changed potential energy by
0.000635 while mechanical energy at the same edit changed by less
than 4.45e−16. Redeposition dominates this budget. Refining only
the gravity clock leaves that effect in both schedules.

All three maximum absolute divergence diagnostics exceeded 1e−10
at all 48 samples per schedule, including the initial state. The
peaks were 0.01433 for cell least squares, 0.02185 for the arithmetic
face sum and 0.02124 for the limited face sum, in field per box length.
Sampling counts include the shared end and start of adjacent blocks.
See the [independent operator controls](volume/work/flux/refine/fluid/cadence/motion/crossed/INDUCTION.md).

## Offline replay

From the repository root, use Python 3.12 with the standard library.
The archive tests require the original failures to be reproducible.
To inspect the physical decision separately, the last command emits
the JSON report and exits unsuccessfully with `no pending transfers: prefix`.

```sh
d=benchmarks/m4/adaptation
r=tests/reference/m4_adaptation/6968b3bd5f
python3 -B "$d/test_owners.py" -v
python3 -B "$d/test_density.py" -v
python3 -B "$d/test_migration_archive.py" -v
out=$(mktemp -d)
unzip -q "$r/density-traces.zip" -d "$out"
python3 -B "$d/verify_density.py" "$out"
```
