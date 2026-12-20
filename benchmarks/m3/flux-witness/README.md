# Bounded flux storage at a Lloyd close

20 December 2026 UTC · [Earlier single-writer protocol](../../m4/moving-bins/owners/scaling/compact/LLOYD_CLOSE.md)

The optional distributed Lloyd close uses the final fluxes to verify a
native restart. The next window computes new rates and face fluxes.
Use consecutive intervals of at most 512 canonical face ordinals. Each
left owner contributes one sealed packet per interval, including an
empty packet for an idle producer. The interval identity includes the
clock, owner cut, state commitment and both bounds.

The writer walks the geometry in order and consumes each row from its
expected owner. It streams the native field, rates and face records
through the existing SHA-256 implementation. Every rank votes on the
decode and packet digests before another exchange. A failed trial drops
the partial digest. The final receipt and checkpoint format are unchanged.

## Checks fixed before the comparison

Use the [irregular Lloyd shear](../incident-clocks/PLAN.md) in a periodic
unit cube with binary64 ideal MHD, γ = 5/3 and unit permeability. Keep
the original schedule, conservation, positivity, divergence and projection
checks. Compare the dense witness against widths 1, 37, 512 and the full
mesh. Exercise signed zeros, noncontiguous owners, idle senders, missing
or stale packets and a resealed finite change. On four MPI ranks reject
a missing second packet after a successful interval and require exact
parent restoration and retry after migration.

On Slurm, build the serial and MPI examples together. Compare every
scientific tick and final native file against serial on 4³ and 8³.
Restart a two-rank pending image with the last rank as reader on a new
layout. Check the original solver's native payload separately, allowing
the source and executable identities and enclosing checksums to differ
across builds.

The `FLUXBLOCKS` record lists rank, step, rounds, largest row count and
peak combined sealed packet bytes for a single interval. Each row has
72 bytes and each envelope including metadata has 120 bytes. The writer
counts all packets including its own. Other ranks count their outgoing
packet. Compare with the corresponding unpartitioned exchange. Retain
the added traffic and collective rounds. These counts exclude the
already resident incident rows, the accepted mesh, field and rate
arrays, hash scratch space, transport buffers and allocator overhead.
They do not measure total memory savings or establish M3 scaling.

## Paired measurements

The Slurm runs compared `4004c906` with `5500d466` on Open MPI 5.0.10.
Each pair used a two-rank prefix and a two-node continuation with the
last rank reading the pending file. The 4³ case used four ranks and
two workers per rank. The 8³ case used eight ranks and one worker per
rank. Both completed four synchronizations in the 14 resumed ticks.

| Quantity, control → streamed | 4³ | 8³ |
|---|---:|---:|
| Exchanges per synchronization | 1 → 2 | 1 → 8 |
| Peak face rows at the writer | 537 → 512 | 4,061 → 512 |
| Peak sealed bytes at the writer | 39,144 → 37,344 | 293,352 → 37,824 |
| Incoming flux bytes per synchronization | 28,800 → 29,160 | 257,592 → 263,472 |
| Application bytes received across all ranks | 18,803,104 → 18,804,928 | 309,086,292 → 309,122,356 |
| Slowest rank advance time (s) | 2.751 → 2.744 | 18.500 → 18.608 |
| Peak process RSS (KiB) | 183,060 → 183,012 | 245,836 → 246,540 |

At 8³ the peak sealed bytes fell 87.1%. Across all four synchronizations
the writer received 23,520 extra envelope bytes. The
[direct transport](../../../apps/openmhd-mpi/src/transport/direct.rs)
also counts eight length bytes per remote peer on each rank per extra
round. Application totals exclude collective agreement and reduction
traffic. One pair per size gives no evidence of an overall memory or
speed improvement. The complete geometry, writer field and rate inputs
and the common-clock fallback still require global data.

## Validation and archive

Run `python3 -B benchmarks/m3/flux-witness/check.py` from the repository
root. The [Open MPI archive](../../../tests/reference/m3_flux_witness/5500d46640/openmpi.zip)
contains twelve native files, selected per-rank logs, source and binary
identities, node ordinals, CPU placements and thirteen Slurm job IDs.
The [packer](pack.py) omits host names and paths. The checker verifies
the archive digest before reading it.

The two sizes matched serial through both prefix ticks and every resumed
tick. There were 32 and 128 pending cells at the layout changes. Final
native files were byte-identical to serial within each build. After
separate seal and executable checks the cross-build comparison matched
180,598 and 1,371,094 pending bytes, then 11,214 and 86,478 final bytes.
The comparison excludes the two build fingerprints and dependent seals.
All ranks met the original positivity, zero rejected trials, GCL
(≤ 10⁻¹²), budget (≤ 10⁻¹⁰) and projection (≤ 10⁻⁹) gates. This
irregular fixture emits no independent divergence record. The original
divergence diagnostics remain unchanged.

The four-rank migration run moved 20 cells. Its close failures include
the missing second packet on the 537-face mesh. Every injection had
one affected message and four rejections. The driver checked the
accepted parent bytes and pending count after each rollback, then
matched serial on retry and on the common-clock transition.

Slurm job 7132 stopped before building because cached sources included
unrelated files. A clean archive and compiled dependency cache passed
in 7134. Jobs 7150 and 7151 passed Rust 1.85.1 formatting, strict
release Clippy and tests (1,149 workspace, 10 ignored, 37 MPI).
Jobs 7162–7170 and 7196–7199 ran the paired cases and faults. Job
7173 checked the serial controls and 7171 replayed the initial run.
Job 7205 replayed the complete paired archive in 0.172 seconds.

## Reproduction

Build `moving-owners-mpi` and `moving-face-faults` together in release
mode with Rust 1.85.1. Use the same binary for each size's serial,
prefix and resumed runs. The following commands show the 8³ case.
Run in a fresh directory, with `driver` set to the absolute path of
`moving-owners-mpi`. Use one CPU per worker, pin ranks to cores and
disable nested threading. The two-rank prefix ran on one node. The
continuation used four ranks per node.

```sh
set -eu
export RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
set -- --peers --sync-rows --compact-lloyd --owner-proofs --local-lloyd \
  --local-sweeps --incident-supports --owner-columns --owner-lloyd \
  --split-mean --split-gas --owner-rollback --lloyd-close --incident-close \
  --replay-planes --owner-parent --stencil-open --compact-columns \
  --writer-rates --owner-gas-close --owner-close-matrix --owner-close-field \
  --owner-close-inputs --owner-close-curl --owner-close-tensors \
  --rank-drift-metrics --owner-incidences --owner-slopes --path-halo --cap-clock
"$driver" serial irregular mixed new end serial forced 8
mpiexec -n 2 "$driver" 1 "$@" irregular mixed new pending prefix assembly 8
mpiexec -n 8 "$driver" 1 "$@" --restart-reader=7 --audit-restart \
  irregular mixed prefix end resumed assembly 8
cmp serial resumed
mpiexec -n 4 "$(dirname "$driver")/moving-face-faults" direct owner-slopes
```

For 4³ omit the final `8` arguments, keep the same two-rank prefix,
then restart on four ranks with two workers each, two ranks per node,
and reader 3. Use `RAYON_NUM_THREADS=2` and `"$driver" 2` for that
continuation. For the cross-build control repeat the serial, prefix
and continuation commands at `4004c906` and use the read-only
[checkpoint comparison](../../m4/moving-bins/owners/scaling/compact/compare_checkpoints.py).
