# Collective binding at adaptive boundaries

20 December 2026 UTC · [Scalar test](SLAB_ENERGY.md) · [Local geometry](LOCAL_GEOMETRY.md)

## Before the comparison

Use the small periodic mixed-clock trajectory after the scalar test
passes. Retain the same 8³ interlaced PM mesh, cutoff 3, 64 original
gas cells, 64 point particles, G = 1, ideal MHD with γ = 5/3 and fixed
scale factor. Evaluate binding with the disjoint FFT diagnostic for
slab kicks, with either geometry path. Keep the serial volume energy
as a control. No change to the gas, particle or magnetic update.

Require the entire scientific trace, including the potential before
and after each edit, to agree exactly with the previously checked
mixed and fine gravity clocks. Test the first block after a merge.
After that passes, continue to the first split at block four. Include
a two-to-four rank restart and an uninterrupted local trajectory.
Require identical native files against serial per schedule, all gas
commits, migration ledgers, kick work, geometric checks and the three
independent divergence readings. A match does not resolve the known
divergence failures or qualify a collapse.

## Results on nnewl2

At `35a3e6e179` the build in Slurm job 7354 passed formatting,
strict release Clippy and 38 MPI tests. The binary includes the
signed-zero correction in `bf99c445` and uses the paired assignment.
The subsequent overflow correction for unpaired assignment in
`f0cee001` is covered separately in the [scalar test](SLAB_ENERGY.md).

The six first-block comparisons passed in 7364. The four-block
comparison passed in 7378. An independent replay in 7384 checked
both schedules against the earlier records and rejected the loss
of the edit samples. Every final file matched the serial file for
its schedule byte for byte. The uninterrupted four-rank run moved
88 pending entries. Both four-block paths ended with 62 cells after
three merges and a split. The absolute joint energy defect was
4.34 × 10⁻¹⁸. The earlier independent divergence failures persist.

| Job | Blocks advanced | Geometry and clocks | Ranks | Seconds | Peak KiB per process |
| --- | --- | --- | ---: | ---: | ---: |
| 7358 | 1 | Serial mixed | 1 | 71.841 | 32,556 |
| 7359 | 1 | Serial fine | 1 | 71.229 | 31,788 |
| 7360 | 1 | Local mixed | 2 | 38.523 | 178,456 |
| 7361 | 1 | Shared mixed | 2 | 72.922 | 180,688 |
| 7362 | 1 | Local mixed | 4 | 24.690 | 180,100 |
| 7363 | 1 | Local fine | 2 | 38.175 | 178,444 |
| 7375 | 1–4 | Serial mixed | 1 | 264.032 | 31,792 |
| 7376 | 1–4 | Local mixed | 4 | 84.706 | 181,188 |
| 7377 | 2–4 | Local mixed from 7360 | 4 | 64.421 | 181,268 |

Times are the slowest rank's elapsed time in each trial. The local
four-rank trajectory achieved a 3.12× speedup over serial over the
same four blocks. This comparison combines geometry and force work.
It cannot isolate the effect of distributing binding energy or prove
a speedup from individual gravity clocks. The restart skips block one.

## Reproduction

Build the locked `adaptive-mpi` example at the recorded commit and
use the [local geometry commands](LOCAL_GEOMETRY.md#reproduction).
Use the six block-one layouts in the table, one worker per rank
and two nodes for each MPI case. For 7361 omit `local-` from the
two-rank mixed command. After checking those files, run the three
four-block layouts. Resume from the two-rank local mixed output.
For an offline check of the [nine records](../../../../tests/reference/m4_adaptation/35a3e6e179/coupled.zip),
run the following from the repository root.

```sh
d=benchmarks/m4/adaptation/force_reference
python3 -B "$d/test_coupled_energy.py" -v
python3 -B "$d/test_coupled_energy.py" --report
```

## Check on the integrated solver

Build 7385 at `ecdbe6b372` includes the unpaired overflow fix,
the same paired assignment and the 16-block geometry replay.
Formatting, strict release Clippy and 38 MPI tests passed.
[All nine repeat records](../../../../tests/reference/m4_adaptation/ecdbe6b372/coupled.zip)
use that executable. The verification command above now checks both
sets. Job 7447 repeated all 18 comparisons. It required identical
physical records and owner schedules between the builds, as well as
identical native files within each build and schedule. The executable
identity in a checkpoint changes between builds.

| Jobs | Result |
| --- | --- |
| 7386–7392 | All six block-one comparisons passed, including the fine gravity schedule. |
| 7409 | Serial mixed, 263.973 s over four blocks. |
| 7410 | Four ranks, 84.256 s over four blocks with 88 pending entries transferred. |
| 7411 | Restart from 7388 on four ranks, 64.224 s for blocks 2–4. |
| 7412 | All three four-block endpoints agreed exactly, with the same energy defect as before. |

The two MPI layouts used two nodes. These two observations of the
same small case provide a repeatability check. They establish neither
strong scaling nor a change in the physical acceptance criteria.
