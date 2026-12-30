# Thermal star formation with dark gravity substeps

In the [registered dense box](PROTOCOL.md), 4,096 gas cells and 4,096
dark particles evolved from a = 0.01 to 0.01003. Stars formed after each
outer step. Existing stars took both gravity kicks and drifted on that
outer step. Each dark pair used the faster of its members' short clocks.

| a | Stars so far | Expected locked mass rate (M☉/yr) | Relative baryon mass change | Relative momentum change |
| --- | ---: | ---: | ---: | ---: |
| 0.01001 | 1,659 | 36.891 | 7.24e−14 | 1.08e−13 |
| 0.01002 | 3,317 | 36.816 | 1.06e−13 | 1.08e−13 |
| 0.01003 | 4,965 | 36.741 | 1.35e−13 | 9.91e−14 |

These are [three-rank adaptive measurements](evidence/active3.txt).
At each outer boundary 4,084 dark particles occupied bin zero, ten took
half steps and two took eighth steps. The other species synchronized
after eight dark drifts. The expected rate uses the smooth locked mass
and physical elapsed time. The stellar catalogue counts stochastic
draws. This is a manufactured source and clock test, with no inference
about star formation in a realistic cosmological volume.

The [comparison](results.json) matched the shared and bin-zero paths
on each layout. The gas, dark and stellar fingerprints matched between
one and three processes at each setting, and the repaired retry matched
the uninterrupted three-rank run. The largest relative discrepancy across
layouts in expected mass, sampled mass or expected star formation rate
was 1.48e−14 or less. Across the six uninterrupted runs the largest
relative baryon mass and momentum changes were 4.67e−13 and 1.10e−13
or less.

## API and failure handling

On an initial gas and dark box call `enable_stars(config)` for the
undivided layout or `enable_divided_stars(config)` collectively. Set
`config.wind` to `None`. Use `step_dark_blocks(end, eta, maximum_bin)`
to advance a synchronized interval. The test uses η = 5 × 10⁻⁸ and
maximum bin 8. The [short-force difference](../dark-blocks/README.md)
uses the initial dark field and the mass census includes previously
formed stars. Hydro, the joint endpoint gravity solves, births and the
source budget update share one private trial state. A failed trial
publishes neither new particles nor a clock report.

The [three-rank retry](evidence/retry3.txt) starts from a box with
living stars. It checks inconsistent clock settings across ranks,
insufficient depth and an excessive metal fraction injected into the
last gas cell on a single owner. The driver checks the live record
fingerprints, budgets, scale factor and counters after each failure,
restores the input and repeats the step.

This control predates [the active sink comparison](../active-k08-clocks/README.md).
Winds and cell adaptation remain excluded from this block path.
The ordinary shared clock remains the default. This comparison does
not measure speed, distributed stellar checkpoint replay or convergence
of a source population.

## Reproduction on REANA

The [runner](../../../apps/openmhd-mpi/examples/cosmic-stars-clocks-mpi.rs)
uses the same binary for the undivided path (one process) and the
rank-owned path (three processes). Use the [recorded build and
workflows](workflows.json), one Rayon thread per rank and MPICH 5.0.3.
For the small controls, run the three `galaxy-sim` integration tests in
`cosmic_blocks` individually. The receipts also cover five existing
`cosmic_stars` regressions.

Build `cosmic-stars-clocks-mpi` as a locked release example of
`apps/openmhd-mpi/Cargo.toml` with LTO off and 16 codegen units. In
a separate workflow per setting stage the executable as `solver`, the
MPICH runtime as `mpi.tar` and the [case wrapper](../stellar-mpi/case.py).
Run `python3 -B case.py RANKS MODE` for `shared`, `coarse` and `active`
on both layouts, and `retry` on three ranks. The wrapper requires a
distinct process ID for every expected completion. The
[evidence directory](evidence/) stores the seven outputs.

Run [compare.py](compare.py) on those outputs in a separate workflow.
Each component fingerprint combines ID-tagged SHA-256 records by adding
eight unsigned 32-bit words in signed 64-bit accumulators, then hashing
the reduced sums. This keeps diagnostic communication independent of
particle count. These fingerprints include forces. Source totals are
checked separately at the registered relative tolerance.
