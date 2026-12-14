# Building projection exchanges from local matrix entries

[Plan](PLAN.md) · [Rank records](../../../../../../tests/reference/m3_projection_peers/bc7ecaaf8d/slurm.json.gz) · [Summary and trial ranges](../../../../../../tests/reference/m3_projection_peers/bc7ecaaf8d/slurm-summary.json) · [Builds](../../../../../../tests/reference/m3_projection_peers/bc7ecaaf8d/builds.json)

**The 16-rank projection setup took 42.5 ms with local lists, down from
231.6 ms.** The median advance fell by 0.64% across the same three
pairs. Building the lists accounts for a small part of this workload.
Four ranks with four Rayon threads each had the shortest median advance.
These are 16³ measurements on two nodes, with 16 cores in total.

| Ranks × workers | Setup full → local (ms) | Advance full → local (s) | Entries processed full → local | Repeated payload (GiB) | Added key digests (KiB) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 × 8 | 119.8 → 60.5 | 14.713 → 14.696 | 347,904 → 249,600 | 0.891 | 1.5 |
| 4 × 4 | 146.2 → 50.7 | 14.670 → 14.624 | 1,058,304 → 430,848 | 1.812 | 9 |
| 8 × 2 | 186.4 → 43.5 | 17.094 → 16.948 | 3,010,560 → 654,336 | 2.852 | 42 |
| 16 × 1 | 231.6 → 42.5 | 24.093 → 23.940 | 7,873,536 → 885,888 | 3.913 | 180 |

The reference is `--potential`. The candidate is `--peers`. Both ran
the same binary. One serial wave took 48.49 s. The two-rank timing
ranges overlap. Every level has only three trials per mode.

At 16 ranks the row action and transpose each made 4,782 payload
calls per rank. Each transferred 1,883,113,344 bytes across all ranks.
The scalar products and sums each made 14,250 calls per rank.
All four stages combined accounted for 95.0% of the driver's counted
incoming bytes. Payload calls and bytes matched on every rank in each
pair. The 16-rank median time in repeated MPI exchanges changed from
1.536 to 1.552 s. The potential subscription setup was 0.235 s with the
new path. Future comparisons should isolate the use of replicated
geometry and the cost of the ordered scalar reductions.

## What passed

On 14 December 2026 UTC, Slurm 2824 built both release examples with
Open MPI and passed 28 package tests, 195 parallel and vector library
tests, two certified geometry tests and strict Clippy for the MPI
library, tests and both examples. Job 2825 passed 949 pinned workspace
tests with 10 ignored. The test sets overlap.

Job 2826 rejected invalid, missing and substituted rows and checked
rollback and retry with four ranks. Jobs 2827–2837 produced 33 native
images, including three serial controls. Job 2850 reopened them and
the logs for 205 rank executions. All full runs reproduced their
serial checkpoints byte for byte. The two-rank pending checkpoint
and four-rank restart reproduced the complete 16-tick irregular
Lloyd history. All wave ticks and the four synchronized divergence
records matched serial for each run. These diagnostics use the cell
least-squares, face-mean and limited-face divergence operators.
Eight replay tests passed, including mutations of the signatures,
calls, vector bytes, mode, parent and serial trace.

## Method and scope

The intermediate projection solves for the screened induction
correction. On a given rank the restricted operator already has the
owned rows of the matrix and its transpose. For a row action, the
column indices of each local row give the required input cells. The
transpose gives every consumer of each local input. Swap those roles
for the transpose action. Both include structural zeros. The
[planner](../../../../../../crates/mhd-vector-pot/src/moving3/projection/distributed.rs)
visits the owned ordinals in increasing order and deduplicates each
destination. The reference constructs a receiver list for every cell
on every rank.

The [MPI exchange](../../../../../../apps/openmhd-mpi/src/transport/halo/peers.rs)
checks order, self-copies, shape and ownership. Each directed rank
pair exchanges a SHA-256 digest of its ordered ordinals before any
variable-count payload. A failure is collective. The row width, stage
name and global ownership map also have to agree. The new path uses
direct sparse communication. Both paths use the same predicted
potential and cleaning scalar halo, rotating root for ordered scalar
products, Peano–Hilbert decisions, numeric kernels and checkpoint writer.
The feature remains opt-in.

Both layouts retain global geometry, the owner and slot arrays, the
synchronized operators and the rollback parents. This experiment
covers four mixed-bin windows. It leaves large-mesh memory, physical
validation and full distribution open.

## Accounting

A directed entry is a cell and its consumer rank. The reference visits
every entry on each rank. In the new path count everything sent or
received locally and count a self-copy once. The measurement combines
all row and transpose plans across the run. It counts plan entries,
separately from iterations and allocated memory.

For each execution sum the component times per rank and take the
maximum. Take the median across the three executions of each mode.
The slowest rank can differ across components. Advance excludes file
output. Projection setup includes the conditioning check and scalar
plans. The prediction timer covers construction of the potential
subscriptions. Repeated exchange time includes the payload collectives
and their validity reductions. The byte counts omit local copies,
protocol overhead and the general agreement collectives. The new
per-peer digest payload is tabulated separately. Each vector plan
receives 32 bytes from every other rank. The candidate also performs
one extra agreement on local plan construction per vector plan.

## Reproduction

Use solver `bc7ecaaf8d1836d8785d8c7d06f8e39e63ebff92` and the scripts in
this directory. Use the same [locked build and cluster setup](../potential/PLAN.md#reproduction)
as for the prediction halos, including `driver`, `faults`, `revision`,
`toolchain`, `ohpc.sh`, `affinity.py`, `inputs.sha256` and
`binary.sha256`. Use a fresh shared directory. Copy the following
scripts there by basename, with `scale` pointing to the parent
directory of this study.

```sh
cp "$scale"/run.py "$scale"/fits/fit_run.py "$scale"/linear/linear_run.py .
cp "$scale"/potential/{potential_run,verify,review_slurm}.py .
cp "$scale"/peers/{peer_run.py,submit_peers.py,peers.sh} .
sha256sum run.py fit_run.py linear_run.py potential_run.py verify.py review_slurm.py \
  peer_run.py submit_peers.py peers.sh > peers.sha256
python3 -B submit_peers.py NODE1 NODE2 --afterok BUILD_JOB --suite WORKSPACE_JOB
```

Replace the node and job names with local values. The prerequisite
jobs must pass the native release build, tests and Clippy, and the
pinned workspace tests. The 16³ pairs run at most two layouts at
a time. Immediately compare traces and files against serial. After
all jobs complete, run `python3 -B "$scale/peers/review_peers.py" "$work"`
from a fresh output directory with `work` pointing to the shared run.
This step checks the original files again. The repository replay
runs without Slurm and uses the anonymized rank logs and digests.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/peers/test_peers.py -v
python3 -B benchmarks/m4/moving-bins/owners/scaling/peers/review_peers.py
```
