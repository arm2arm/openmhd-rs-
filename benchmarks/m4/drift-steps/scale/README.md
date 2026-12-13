# 64³ vortex with CFL-selected local timesteps

[Plan](PLAN.md) · [Endpoint registration](REGISTRATION.md) ·
[Event and reference archive](../../../../tests/reference/m4_drift/0de1662a25/vortex-64-prefix.json.gz)
· [Earlier 16³ results](../README.md#quarter-time-comparison)

**[Both charts passed at t = 1](RESULTS.md).** The two 64³ restarts
reproduced the direct event streams and final checkpoint bytes exactly
at event 16. The first 528 events below are a historical prefix. The
full comparison covers 10,641 fixed and 10,941 rigid-rest events and
all 78 registered accuracy checks.

## Restart with flux pending

Each Slurm calculation ran one process with 32 Rayon workers. Both
charts retained the early CFL-selected bin split with no forced spatial
partition. At event two the restart had to preserve the incoming gas
deposits for thousands of passive cells. After 14 more events, the
entire state files agreed by both `cmp` and SHA-256. No rejected trial
contributed to either prefix.

| Chart | Initial coarse / fine cells | Pending at event 2 | Mixed posts through event 16 | Simulation time at event 16 |
|---|---:|---:|---:|---:|
| Fixed | 246,976 / 15,168 | 5,024 | 64,096 | 0.00143784 |
| Rigid-rest | 209,616 / 52,528 | 14,512 | 171,068 | 0.00137490 |

## First 512-event continuation

The first continuation loaded the 16-event checkpoint. The cumulative
numbers below end at an empty register. All 132 completed intervals
per chart used both bins. Despite the different numbers of committed
cell updates, the common magnetic evaluation still required the same
number of Riemann solves.

| Through event 528 | Fixed | Rigid-rest |
|---|---:|---:|
| Simulation time | 0.04788979 | 0.04580937 |
| Minimum density | 0.18478 | 0.18700 |
| Minimum pressure | 0.09847 | 0.10044 |
| Maximum absolute normalized budget residual | 6.947e−12 | 6.942e−12 |
| Maximum reported projection residual | 1.512e−13 | 2.798e−14 |
| Cell closes | 37,421,276 | 42,241,246 |
| Face posts | 112,999,864 | 128,312,497 |
| Posts across a bin boundary | 2,944,144 | 6,355,036 |
| Riemann solves | 415,236,096 | 415,236,096 |

The current total-energy profile gives a different clock distribution
from the [older dual-energy campaign](../../mhd_local_steps/SCALE_RESULTS.md).
These prefixes do not predict the mixed fraction through t = 1.

## Independent global reference check

Before scoring the local solutions, two separate one-core Slurm jobs
read the 64³ global Drift outputs, projected the Voronoi fields into
the laboratory frame and restricted the CT128 field table to 16³.
Each reproduced the original twelve errors and spectrum L1 at t = 1.
The magnetic vector L1 was 0.0350641 on the fixed chart and 0.0474378
on the rigid-rest chart. Their spectrum errors were 0.00142332 and
0.00305937. The limits remain 0.0538746 and 0.00333395.
[Global reference decision](../../../../tests/reference/m2_c03_recovery/bdeda42e1f/outcome.json).

## Reproduction

The first command below replays the archived native event rows, clock
counts, checkpoint receipts and reference measurements. It uses only
the standard library. The archive retains checkpoint digests, not the
binary state files. A fresh comparison of all checkpoint bytes requires
the preflight. The second command checks that corrupting a pending count,
stream, chart, field limit, checkpoint parent or budget invalidates the
review in each frame. REANA replayed both 528-event prefixes and rejected
all twelve changed records on 13 December 2026 using one CPU and 1 GiB
(workflow `c3fa51d1-1084-46c5-922a-0f5a4ad4bb34`). The SHA-256 of
the compressed record is
`6fac47f704be1e8178fe9facc26e91a380e297cf55105d6a5d9096e8525c12f5`.
Run from the repository root.

```sh
python3 -B benchmarks/m4/drift-steps/scale/review_prefix.py
python3 -B benchmarks/m4/drift-steps/scale/test_prefix.py -v
```

For a new Slurm preflight use a separate empty directory per chart.
Stage `case.py`, `preflight.sbatch`, `PLAN.md`, the parent directory's
`natural.py`, the registered gzipped executable as `driver.gz` and the
registered gzipped math library as `runtime.gz`. The `case.json` content
is the archive's `preflight.config` for that chart. Hash these inputs in
`inputs.sha256`. Use 32 CPUs, 48 GiB and one task. Run
`preflight.sbatch` and check `verified.sha256` for both charts before
continuing. The two continuation scripts and `REGISTRATION.md` belong
in each preflight directory. Pin them and both preflight hash lists
in `continue.sha256`. Keep the job directory intact after the run.

For a new field comparison use Python with NumPy and the checked-out
C03 readers. The reference directory contains `ct128.gz`, the pinned
C03 vortex endpoint table, and the original `initial.gz` and `trace.gz`
per chart under `fixed/` and `rigid-rest/`. Supply the corresponding
Slurm directory to verify a local result. Without `--local` the program
only checks the synchronized reference and emits no local pass flag.

```sh
python3 -B benchmarks/m4/drift-steps/scale/compare_vortex.py \
    fixed "$REFERENCE_DIR" fixed.json --local "$FIXED_DIR"
python3 -B benchmarks/m4/drift-steps/scale/compare_vortex.py \
    rigid-rest "$REFERENCE_DIR" rigid.json --local "$RIGID_DIR"
```
