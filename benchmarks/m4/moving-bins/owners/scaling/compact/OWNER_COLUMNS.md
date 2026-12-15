# Sending the magnetic transpose to its owners

The optional `--owner-columns` mode avoids storing a surface moment
solely to evaluate a remote row. It reproduced every serial tick and
the pending restart on two nodes. It increased communication on both
problems. Leave the default unchanged.

## Implementation

On a mixed step each rank evaluates only the projection rows for
its cells. Faces are still visited in canonical order. Each row owner
finishes summing the raw coefficients before sending the three
components of a remote entry to the column owner. Local entries stay
in place. The receiver reconstructs the expected row and column keys
from the accepted fit dependencies, both endpoints of each face and
the partition. It inserts the remote coefficients into ordered maps.
The existing volume scaling and diagonal assembly then visit cells in
serial order. A common close retains the full operator.

The [exchange](../../../../../../crates/mhd-vector-pot/src/moving3/projection/columns.rs)
runs on the MPI thread. Both preparation and import require rank
agreement. Each nonempty packet carries source, destination, tick,
time bits, a trajectory digest, ordered integer keys and a SHA-256
checksum. The operator stays unusable until the receiver validates
the complete key list and all coefficients. This catches missing,
extra, nonfinite, corrupt, misrouted and stale packets. The checksum
does not independently verify the physics of a finite value.
[Tests](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving_tests.rs)
exercise the moving solver through a common close and a pending
restart. The matrix tests include an idle rank.

The original [surface moment comparison](MOMENTS.md) remains a control.
For this experiment both MPI variants retain the same incident polygons.
The `shared` label selects `--incident-supports` with local reconstruction
of off-rank transpose entries. The `incident` label adds `--owner-columns`.
The two paths use the same cuts, cores, fit counts, sweep producers and
Lloyd prediction data. The labels refer only to this solver revision.

## Two-node cost

Both [periodic problems](../../geometry/opening/COMPACT.md#tests) use
binary64 code units, γ = 5/3 and unit permeability. Jobs used four MPI
ranks, two per node, with two Rayon workers per rank and one BLAS
thread. Each pair used the same cores. The gas control ran first and
the wave control ran second. Each 16-tick run had twelve mixed ticks
and four common closes.

| Control → owner columns | 64 irregular Lloyd cells | 8³ switching wave |
| --- | ---: | ---: |
| Largest rank sum of moment counts | 8,592 → 5,532 | 22,020 → 12,192 |
| Largest rank sum of moment bytes | 618,624 → 425,376 | 1,712,448 → 926,208 |
| Largest mixed-tick moment bytes | 38,664 → 22,560 | 116,480 → 52,480 |
| Largest moment bytes including common closes | 38,664 → 38,664 | 116,480 → 110,592 |
| Maximum rank VmHWM in KiB | 193,980 → 195,096 | 217,028 → 215,240 |
| Remote coefficients received | 0 → 35,712 | 0 → 153,120 |
| Counted bytes received | 13,689,316 → 15,138,532 | 146,174,196 → 152,319,732 |
| Slowest rank advance in seconds | 19.243 → 19.447 | 2.663 → 2.721 |

For each tick and rank count 72 bytes per tensor and eight bytes per
ordinal if fewer than all faces reside on the rank. Sum over time
before taking the largest rank sum. This measures the amount of moment
data retained across ticks. It excludes the parent geometry, matrix
storage, staging buffers and allocator overhead. The largest mixed-tick
payload fell 41.65% and 54.95% respectively. The common close now sets
the peak for both fixtures. Whole-process peak memory changed by less
than 1% in each case.

Each received coefficient adds 40 bytes. A nonempty peer block adds
136 bytes. The two jobs transferred 1,448,064 and 6,144,384 bytes of
packets respectively. The 64-bit size exchange adds 1,152 bytes per
job across ranks. This accounts for the complete increase in the
`COST` receive counter, 10.59% and 4.20%. The counter omits MPI protocol
overhead and collective agreement hashes. Each mixed tick also uses two
additional digest agreements. Single paired timings on a shared cluster
cannot establish a speedup.

## Reproduction and scope

Solver `086abcb011bb057d9429e8edc63f80186d03a087` and
runner `17a5bc3a74541760d750b7684b0da9c1bc3340ee` produced the
[rank records](../../../../../../tests/reference/m3_owner_columns/086abcb011/runs.json.gz)
and [summary](../../../../../../tests/reference/m3_owner_columns/086abcb011/summary.json).
Job 4657 passed all 200 vector-potential tests. Jobs 4658–4659 supplied
the serial references, 4660–4661 the paired runs and 4662–4663 the
pending checkpoint and restart. Job 4664 independently reread the
histories and native files. Job 4677 passed 86 checks across thirteen
archived comparison suites. Replay the new records from the repository root with

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_owner_columns.py -v
```

For fresh runs follow the [build and launcher instructions](DYADIC.md#evidence-and-replay)
using the revisions above. Both MPI variants use `--local-sweeps` and
`--incident-supports`. Append `--owner-columns` for the routed variant.
Use `submit_dyadic.py BUILD_JOB_ID --one-pair` on a shared allocation.

The wave checks include cell least-squares, face-mean and limited-face
divergence on all four common closes. The restart carried 32 pending
gas updates from two ranks to four. Both final states were identical
to their corresponding serial files. Comparing each of the eight
checkpoints to the earlier moment experiment also gave identical
scientific bytes. We verified both envelope checksums and the executable
digest before excluding the source and executable fingerprints and
the two checksums for this cross-build comparison. The normal restart
reader still requires matching fingerprints.

These comparisons cover fixed-incidence windows. The accepted topology,
site directory, common state and rollback parent remain replicated.
Use the remaining global data and peak process memory to guide the next
changes. Repeat strong and weak scaling on the integrated solver.
