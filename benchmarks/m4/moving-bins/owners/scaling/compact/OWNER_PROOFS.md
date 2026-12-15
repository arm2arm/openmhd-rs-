# Owner summaries during a moving window

15 December 2026 UTC · [Plan](../../geometry/opening/OWNER_PROOFS.md) · [Measured counters](../../../../../../tests/reference/m3_owner_proofs/dd4d348698/slurm-summary.json) · [Build receipts](../../../../../../tests/reference/m3_owner_proofs/dd4d348698/checks.json)

## Scope and traffic

Use `--potential --sync-rows --compact-lloyd --owner-proofs` on
the MPI assembly path. On each block of at most 4,096 cells, every rank
with work checks all its assigned cells in Rayon. A rank with no cells
participates in the collective without publishing an empty record. Each
successful owner publishes one 33-byte verdict. An event or a failed
predicate also carries its first failing global ordinal. The generation,
block, rank and count bind the record to the owner map. All ranks
agree on the received records before selecting the earliest failure in
serial cell order. Geometry errors and requests for an event remain
distinct. No MPI call occurs inside a Rayon worker.

The [path reduction](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/opening/reduced.rs)
retains the original geometry, clipping work, forecast, Peano–Hilbert
assignment, accepted states and checkpoint format. The proof step
still needs the full list of generators and owners. This is one
piece of the [remaining MPI work](../../../../../../docs/M3_PARALLEL_RESULTS.md#parallel-work-to-complete-m3).

For a successful block with R ranks and M messages, total instrumented
remote receive bytes are (R−1) × (8R + 50M). Each record has 17 framing
bytes in addition to the 33-byte body. Every participating rank also
receives eight bytes of header from each remote rank. This accounting
excludes collective agreement and protocol overhead. With four openings
of 64 irregular cells on four ranks, M falls from 64 to four per opening.

## Paired results

The irregular trial kept all 256 predicates. Path traffic fell
**92.82%**, from 38,784 to 2,784 bytes. The effect on all received
bytes was **0.27%**. The unchanged exchanges for the predictor and
potential halo used 1,320,768 and 110,592 bytes respectively.

| Mesh and route | Path rows per rank | All received bytes | Advance s | Wall s |
| --- | ---: | ---: | ---: | ---: |
| 4³ irregular, compact | 64 | 13,307,940 | 19.186 | 23.848 |
| 4³ irregular, owner summaries | 4 | 13,271,940 | 19.150 | 23.699 |
| 8³ switching, compact | 0 | 140,145,396 | 2.775 | 5.873 |
| 8³ switching, owner summaries | 0 | 140,145,396 | 2.695 | 5.773 |

These are single observations. They establish the exact communication
change. Timing differences this small need repeated trials. On the wave
the plane-constrained shortcut skipped the general path proof in both
runs. All 16 ticks and both terminal files matched serial on each mesh.
A two-rank checkpoint at tick 2 resumed on four ranks with 32 pending
cells and matched the remaining 14 serial ticks and final native file.

The [original pairing](../../geometry/opening/OWNER_PROOFS.md#transport-accounting-correction-before-repetition)
in 4155 stopped because the comparator required the same MPI row count
when the number of rows was the quantity being reduced. We kept the
physical history and allocation checks. Job 4159 verified the predicted
difference of 60 rows per rank and rejected one extra row or byte.
Only the complete repeat in a fresh directory enters these results.
The same solver binaries were used for both attempts.

Slurm 4160 tested four ranks over two nodes. All ranks rejected a mode
disagreement, a bad prediction checksum, a stale generation, a damaged
path verdict and a damaged drift. The parent survived, and retry matched
serial. Jobs 4161–4162 supplied the serial wave and irregular gas.
Jobs 4163–4164 ran both pairs. Jobs 4165–4166 tested the checkpoint
and change of rank count. Job 4167 independently reread the native
images, bindings, work counters and rank reports.

## Verification and reproduction

- Rust source `dd4d3486988e51ec4950f3558c46c1cee5901783` and
  runner `360cfa1753738246f62ced06706b39409c9b2e61`.
  REANA on Rust 1.85.1 passed formatting, strict workspace Clippy and
  968 tests. The ten [release cases](../../../../../../tests/reference/m3_owner_proofs/dd4d348698/release.json)
  passed separately. Both finite-difference ladders measured order 2.
- Slurm 4146 built the examples with Rust 1.97.1 and Open MPI 5.0.10. Strict MPI Clippy,
  28 MPI tests, five geometry and 201 library tests passed. Job 4150
  [compared library diagnostics](../../../../../../tests/reference/m3_owner_proofs/dd4d348698/verified.json)
  with the exact base. The 23 range-loop warnings on this compiler
  matched by code, message, file and primary source text.
- The [registered fixtures](../../geometry/opening/COMPACT.md#tests)
  use binary64 periodic code units, γ = 5/3 and unit permeability.
  The irregular gas uses a Lloyd correction capped at 0.1 times the
  sound speed. Use the same allocation for the two variants of each
  pair, two MPI ranks per node with two workers each. Set BLAS and
  OpenMP threads to one. The failure controls use one worker per rank.
- [Sanitized rank reports](../../../../../../tests/reference/m3_owner_proofs/dd4d348698/slurm.json.gz)
  retain logical node indices and CPU affinity. Physical hostnames
  and paths are excluded. Verify them from the repository root with

```sh
d=benchmarks/m4/moving-bins/owners/scaling/compact
python3 -B "$d/test_compact.py" -v
python3 -B "$d/test_owner_proofs.py" -v
```

For another allocation, stage the files in the [compact prediction
procedure](README.md) using the Rust revision and runner above.
Use Python 3.12 and invoke `submit_compact.py` with the two allocated
node names, `--owner-proofs` and `--afterok` followed by the successful
build job. After the seven jobs pass, run `review_compact.py` in an
empty output folder with the campaign directory and `--owner-proofs`.
