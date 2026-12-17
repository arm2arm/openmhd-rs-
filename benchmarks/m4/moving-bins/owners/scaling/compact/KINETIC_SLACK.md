# Proving that moving Voronoi neighbours stay fixed

The 8³ Lloyd test spends much of each window checking whether any
face or vertex changes its neighbours before the next synchronization.
On four MPI ranks with two Rayon workers each, median proof time
fell 70.5%, from 134.436 to 39.674 seconds. Median
wall time fell 67.6%, from 198.785 to 64.407 seconds.
The filtered run took less time for the proof in 6 of six pairs
and less wall time in 5.

## Which checks can finish early

The [path test](../../../../../../crates/moving-mesh/src/three_d/kinetic/contact/predicates.rs)
still constructs the initial cell, chooses each defining triple
and proves its homogeneous determinant Δ has constant nonzero sign
over the closed path. Let the moving vertex be N/Δ. The remaining
plane with normal **a** and offset b has positive physical slack
when bΔ − **a**·N has the sign of Δ.

The [integer bound](../../../../../../crates/moving-mesh/src/three_d/kinetic/contact/predicates/separated.rs)
considers all four components of a row together. The normal and
offset form one row. The three numerators and determinant form
another. Each row has its own positive power-of-two scale.
All four products share the product of those two scales.
The [dyadic prefix operation](../../../../../../crates/moving-mesh/src/three_d/exact/bounds.rs)
keeps 30 leading bit positions at the common scale. The magnitude
of each discarded tail is below one unit.

For each component, p is the truncated constant. E is the number of
coefficients plus the sum of absolute truncated coefficients of
positive degree. E bounds the sum of the absolute errors relative
to the constant approximation, because 0 ≤ t ≤ 1. For a second
component q with bound F, the product differs from pq by at most
|p|F + E(|q| + F). Add those bounds for the four products.
Only a strictly larger signed constant term certifies separation.

Five coefficients per component give |p| + E ≤ 5 × 2³⁰.
Four products and their bounds fit in signed 128-bit arithmetic.
The same prefix limits restrict the full dyadic coefficients to
bits in [−1024, 1536). The product and sum of at most twenty
terms in a slack coefficient stay far below the 1,024-limb limit.
Strict dominance also certifies the original Horner interval sign.
A long coefficient vector, an unsupported scale or an inconclusive
bound leaves the original exact polynomial and root check in place.
An equality, tangent contact or change of sign cannot pass the
strict inequality. This shortcut never decides that an event occurred.

In mesh unit tests every successful shortcut also evaluates the
original polynomial. Tests exercise interior contacts, endpoints,
dyadic tails, polynomials outside the filter limits, both orientations
and 192 deterministic combinations of moving rows.

## Paired timings on REANA

Each workflow ran both binaries sequentially with the same allocation
of eight CPUs and 8 GiB. Three ran the reference first and three ran
the filtered version first. The [paired runner](../../../../../../tests/reference/m3_kinetic_slack/3f86fcc1ed/time_pair.py.txt)
calls the same [MPI driver script](../../../../../../tests/reference/m3_kinetic_slack/3f86fcc1ed/setup_case.py.txt) in separate
working directories. Times are seconds. Proof time is the maximum over
ranks of the sum of the 16 `WINDOW` proof durations on that rank.
Wall time includes MPI startup, diagnostics and output. Both measures
include synchronization delays. The medians describe these six pairs.
They do not measure scaling across nodes.

| Pair | First | Proof reference | Proof filtered | Wall reference | Wall filtered |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | reference | 200.573 | 292.132 | 33.036 | 50.071 |
| 2 | filtered | 83.695 | 103.689 | 81.757 | 195.627 |
| 3 | reference | 115.100 | 145.720 | 25.070 | 36.288 |
| 4 | filtered | 139.732 | 200.845 | 41.462 | 65.830 |
| 5 | reference | 181.899 | 270.095 | 42.778 | 83.288 |
| 6 | filtered | 129.140 | 196.726 | 37.885 | 62.985 |
| Median | both | 134.436 | 198.785 | 39.674 | 64.407 |

Pair 2 illustrates the variation. The proof took 81.76 seconds
with the filter and 83.69 seconds without it. The entire filtered
run took longer. For example, the largest per-rank sum of the 16
geometry sweep timings, including rank agreement, was 29.60 seconds
with the filter and 0.51 seconds without it. These phase maxima
can come from different ranks. This comparison cannot attribute
all changes in elapsed time to the new predicate.

Both versions use [sparse setup](SPARSE_SETUP.md) on the same
[periodic gas shear](OWNER_INCIDENCES.md#what-changes-in-the-solver)
in code units, with binary64 ideal MHD and four mixed Lloyd windows.
The method, Peano–Hilbert cut, timestep bins, physical diagnostics
and MPI traffic are unchanged.

## Independent comparison

[Reference solver](https://github.com/arm2arm/openmhd-rs-/commit/edd7953e54ebb7d7a7a4aca022877ad92587fa8f) ·
[Filtered solver](https://github.com/arm2arm/openmhd-rs-/commit/3f86fcc1edd9a3588742c37fe38e858449e562d5) ·
[Solver records](../../../../../../tests/reference/m3_kinetic_slack/3f86fcc1ed/reana.json.gz) · [Timings](../../../../../../tests/reference/m3_kinetic_slack/3f86fcc1ed/timings.json.gz)

The filtered solver passed formatting, strict Clippy, 1,064
workspace tests and 3 MPI library tests on REANA. Ten release-scale
geometry cases have separate Slurm records. Fifteen workflows repeated
the two serial references, five MPI comparisons, a two-to-four rank
restart with 32 pending cells, and four-rank fault injection.

The scheduler returned HTTP 409 (job already exists) for the
4³ eight-rank sparse setup run and timing pair 3. Both original
workflows ended in the failed state. The same inputs and workflow
specifications ran under fresh names. Only the verified replacements
enter the results. The solver archive records hashes of the original
and replacement identifiers and the matching specifications.

The [verifier](test_close_separation.py) checks all rank histories
against the earlier build. Across builds it checks the executable
identities separately before comparing the native state, registers
and witnesses. Within each build every timed run must match its
reference checkpoint and all intermediate digests. The
[table reconstruction](separation_tables.py) rejects mismatched
timing cases, clocks and traces.

From the repository root with Python 3.10 or later, run
`python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_close_separation.py -v`
and `python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/separation_tables.py`.
For a new measurement, use the [setup commands](SPARSE_SETUP.md#run-the-eight-rank-comparison)
at each revision, replacing `mpiexec -n 8 "$exe" 1` with
`mpiexec -n 4 "$exe" 2`. Use a fresh directory per run. Set each
inner library thread count to one.
