# Replaying the F01 and F02 transport decisions

Run these read-only commands from the repository root with Python 3.9 or later.
They use only the standard library, work in a source archive without Git
history and do not submit any jobs.

```sh
python3 -B benchmarks/m2/advection/record_f01_qualification.py --check
python3 -B benchmarks/m2/advection/replay_characteristic.py
python3 -B benchmarks/m2/advection/test_transport_replay.py -v
```

## F01 and the prerequisites for F02

The first command reconstructs the [F01 decision](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/f01-qualification.json)
and the [prerequisite record](../../../tests/reference/m2c_compact_fields/7e877d8069/release-prerequisites.json)
in memory. Both must match the published bytes. Keep `--check` when
replaying. Omitting it selects the existing record writer.

The prerequisite review used two design documents and the native kinematic
source. A later C03 edit to the current mesh specification changed its hash.
A checkout without Git history also lacked the older source. The verifier
now uses three compressed copies under `qualification-inputs/` next to the F01 decision
and checks each decompressed file against its SHA-256 digest in the
[generator](record_f01_qualification.py). All other evidence must exist in the checkout.

| Archived input | Git revision from which to reproduce the uncompressed bytes |
|---|---|
| `docs/galaxy/MESH_3D_SPEC.md` | `f60ba90b878e2c895cfed53ae8f90d4385257c35` |
| `docs/galaxy/MOVING_MHD_STAGE_SPEC.md` | `f60ba90b878e2c895cfed53ae8f90d4385257c35` |
| `crates/mhd-vector-pot/src/moving3/kinematic.rs` | `1ac1e48f9db0948c9c48716eb4a730c813001585` |

## F02 characteristic transport

The [verifier](replay_characteristic.py) checks the qualification and
report hashes, each archive hash, and the length and SHA-256 of every
member before using the data. It reads tar files in memory. It connects
the physical output, independent review and refinement workflow for each
case, including the recovered fixed fresh-A axial-z reduction.

| Archive | Members | Cases | Available evidence |
|---|---:|---:|---|
| Pilot | 216 | 10 | Native files and reviews at 8³ and 16³ |
| Fine | 125 | 4 | Native files, reviews at 32³ and four earlier reductions |
| Campaign | 2,901 | 130 | Output hashes, measurements, reviews and reduction records |

For each of 48 families, the verifier uses the reviewed magnetic
$L_1$ intervals at 8³, 16³ and 32³. It recomputes both order bounds.
The lower bound is $\log_2(E_{8,\min}/E_{32,\max})/2$. Each sphere
must reach at least 1.8. For each tube, the upper error at the finer
resolution must be strictly below the lower error at the coarser one.
Comoving potential and field drifts must stay at or below $10^{-10}$.
Only comparisons to stored floating-point order values allow an absolute
difference of $10^{-12}$. The thresholds themselves have no allowance.

On 14 December 2026 UTC, Slurm job 2916 reproduced the F01 decision and the F02
prerequisite record. Jobs 2917 and 2918 replayed 144 cases and passed
12 regression tests. The 12 sphere lower bounds spanned 3.008–3.183.
The 36 tube families passed all 72 strict comparisons.

This is a replay of [prescribed kinematic transport](COMPACT_FIELDS.md).
It does not rerun the solver or regenerate the 130 absent native fields.
The published scope and the separate coupled MHD gates remain unchanged.
