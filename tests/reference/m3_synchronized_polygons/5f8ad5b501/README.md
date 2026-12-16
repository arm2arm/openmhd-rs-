# Synchronized polygon motion

The [work counts and method](../../../../benchmarks/m4/moving-bins/owners/scaling/compact/SYNCHRONIZED_POLYGONS.md)
compare `5f8ad5b501ce1b63b8a348946d4e0d175ff5e0a4` with the
[previous sweep implementation](../../m3_retained_sweeps/2284f482af/README.md).

The [case runner](polygon_case.py.txt) records polygon, sweep and
synchronized owner inventories in addition to the earlier diagnostics.
The [compressed records](reana.json.gz) include 17 REANA histories.
The four compressed native images retain their integrity checks.
They cover the 4³, 8³ and 16³ endpoints and a 4³ pending checkpoint.
The replay verifies the new inventories separately and compares all
common diagnostics and the native payloads across the two builds.

## Maximum process memory in individual runs

Each value is the largest process high-water mark over the ranks
of one REANA job. The local rollback policy keeps the opening state
on its owners. Resident rollback retains a complete parent per rank.

| Cells | Ranks × workers | Rollback | Previous peak (KiB) | New peak (KiB) | Change |
| --- | ---: | --- | ---: | ---: | ---: |
| 4³ irregular | 3 × 2 | Local | 52,164 | 51,708 | -0.87% |
| 4³ irregular | 4 × 2 | Local | 50,328 | 49,032 | -2.58% |
| 4³ irregular | 8 × 1 | Local | 46,124 | 44,664 | -3.17% |
| 8³ | 4 × 2 | Local | 63,544 | 63,296 | -0.39% |
| 8³ | 8 × 1 | Local | 56,928 | 56,628 | -0.53% |
| 16³ | 4 × 2 | Resident | 348,236 | 342,168 | -1.74% |
| 16³ | 8 × 1 | Resident | 264,272 | 263,300 | -0.37% |
| 16³ | 4 × 2 | Local | 296,880 | 293,004 | -1.31% |
| 16³ | 8 × 1 | Local | 201,588 | 199,308 | -1.13% |

The reduction in polygon work did not produce a proportional drop in
process memory. The 16³ local rollback case with eight ranks used
1.13% less peak memory in this comparison. Single runs cannot
establish a repeatable performance change.

Replay the checks from the repository root with Python 3.12.

```bash
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_synchronized_polygons.py -v
```

## Two-node timings

The archive `slurm.json.gz` preserves the two serial controls in job
5111 and six matched MPI pairs in jobs 5113 and 5114. Each pair used
the same physical placement. Job 5115 checked the CPU bindings, timing
records, native files and scientific traces against their original logs.
It also checked the dense and incident polygon inventories at each
synchronization. Node numbers in the records are relative to the run.
See the [comparison](../../../../benchmarks/m4/moving-bins/owners/scaling/compact/SYNCHRONIZED_POLYGONS.md#two-node-timings)
for the costs and limitations.
