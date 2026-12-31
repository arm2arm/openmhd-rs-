# A cosmological cold start on one and three MPI ranks

**The original 128³ particle catalogue gave bitwise identical gas and
dark matter records on both layouts**, including the initial cell volumes
and the state after two steps. The [registered check](PROTOCOL.md) used
the MPI thermal source driver in a 50 comoving Mpc/h periodic cube, from
a = 1/64 (z = 63) to a = 0.016 (z = 61.5). Groups of 8³ neighbouring
input particles produced 4,096 gas cells and 4,096 dark particles.
No stars formed, the expected locked SFR was zero and metal mass stayed
zero. These cold initial conditions exercise loading and the first gas
and gravity updates. [Dense clouds](../source-driver-mpi/README.md)
exercise draws and feedback separately.

## Ownership and arithmetic

One MPI process used the original reader. With more than one process
the [parallel reader](../../../crates/galaxy-sim/examples/galaxy/catalogue.rs)
assigns each row by the offset of its first byte, reassembles lattice
groups by ID and sums in the original order. A spatial exchange sorts
by the Morton key with the lattice index breaking ties. Final routing
uses contiguous dark ranges and 1,024-cell gas blocks. The reader needs
a common input file. No process has to allocate an array of all input
particles. The one-time workflow staging and file digest check are
separate from the MPI reader.

| Rank | Assigned bytes | Input rows | Groups joined | After spatial sort | Gas owned | Dark owned |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 96,736,808 | 702,264 | 1,365 | 1,366 | 1,024 | 1,365 |
| 1 | 96,736,808 | 697,366 | 1,365 | 1,365 | 1,024 | 1,365 |
| 2 | 96,736,809 | 697,522 | 1,366 | 1,365 | 2,048 | 1,366 |
| Total | 290,210,425 | 2,097,152 | 4,096 | 4,096 | 4,096 | 4,096 |

The byte counts measure assigned intervals. The buffered reader may read
past an interval to find a newline. Equal byte ranges do not imply equal
particle counts or equal work after clustering.

The [independent decoder](../source-driver-mpi/checkpoint.py) verified
132 data pages and four headers from the [one-rank](evidence/cold1.xz)
and [three-rank](evidence/cold3.xz) files. The largest relative baryon
error was 5.92 × 10⁻¹⁵. Both source histories agreed exactly. See
[the initial and final hashes](results.json) and [REANA receipts](evidence/receipts.json).
Different writer counts produce different page boundaries.

## Reproduction

Run `python3 -B benchmarks/cosmology/source-catalogue/compare.py` from
the repository root with Python 3.10 or later. Compare stdout to
[results.json](results.json). The script uses the two saved archives
and the [three preflight receipts](evidence/controls.json). The
[Rust controls](../../../crates/galaxy-sim/tests/cosmic_catalogue.rs)
at `879428bb6` checked shuffled, variable-length rows, mixed line
endings, periodic positions, tied keys, empty owners, duplicate and
missing IDs, invalid floats and truncation in three separate REANA jobs.

For new REANA runs use the driver at `879428bb6` with the
[launcher](case.py) at `da34ef01e`. Use the same [MPI build and
staging](../source-driver-mpi/README.md#reproduce-the-comparison)
and the unmodified [CSV input](../treepm/box128/README.md) with the
SHA-256 recorded in the protocol. Run `python3 -B case.py cold1`
and `python3 -B case.py cold3` in separate jobs. The solver arguments are

```sh
mpiexec -n "$RANKS" ./solver stars-zero-uv particles.csv 8 0.016 1 run 0.678 0.1 17
```

On 30 December 2026 one upload chunk was missing in the three-rank job.
It was supplied to the same workflow before launch. Both runs verified
the full original CSV digest before execution. These are single-container
checks. Multi-node I/O and scaling remain unmeasured.
