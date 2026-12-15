# Moving MHD between individual timesteps

## What each rank keeps

The incident-support integrator can release the previous moving mesh
and its magnetic and fluid operators after sampling a mixed tick.
It keeps one volume and permanent ID per owned cell. For each incident
face it keeps the ordinal, oriented pair, physical area, outward normal,
volume flux and exact trajectory key. The indexed path also retains the
sorted lifted vertex supports, including repeated supports and signed
periodic images. A rank with no cells has no sweep rows.

At the next drift the [Heun sweep](../../../../../../crates/moving-mesh/src/three_d/sweeps/local/retained.rs)
checks the periodic domain, trajectory, owned cells, orientation, face
keys and, for the indexed path, every lifted support before solving
for geometric conservation. Each rank compares its incident faces.
The prior area and flux enter the old endpoint of the same quadrature.
The integrated area uses the stored normal from the old endpoint.
Every rank must pass the checks before the distributed graph solve.

The [moving solver](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving.rs)
keeps the existing finite-volume flux history. The opening generators,
winding, velocities, stencil identities and schedule still span the
domain. The next accepted geometry is still built in full. At closure
the synchronized state remains replicated. Topology changes require a
new window. A native pending restart initially has a reconstructed live
mesh, then resumes local storage after the next mixed tick.

## Changing the owner cut

The [transfer](../../../../../../crates/moving-mesh/src/three_d/sweeps/local/retained/routes.rs)
follows an accepted cut in permanent cell order. Each departing cell
owner sends the previous volume. Each newly subscribed face comes from
its former left owner. A continuing subscriber already has both the
measurement and its identity. Before installing any rows, the receivers
check the packet seal, source, destination, clock, old generation, both
owner maps, ordinals and completeness. The next sweep checks the
identities against the new mesh. This ordering also handles a second
repartition before a drift.

The [MPI driver](../../../../../../apps/openmhd-mpi/examples/moving-owners-mpi.rs)
checks the number of retained cell and face rows on every step. Tests
cover a rank becoming active and idle again, altered images, stale
routes, missing records, mismatched epochs and weak references to the
discarded operators. The solver release build on nnewl2 at
`2284f482af652273ad3be2f15b66db60154cbe14` passed 215 vector-potential
tests and 154 moving-mesh tests in job 5079.

## Two-node switching wave at 16³

The [control](WINDOW_GEOMETRY.md) is revision
`57df87e8c0edc8dd6feeaef574a90a1d0e78e425`.
The [timing driver](mean_scaling.py) ran the two serial references
in job 5090. Jobs 5094 and 5095 each ran three pairs in alternating
order across two nnewl2 nodes. Both executables used owner-local
rollback. Job 5108 checked rank affinity, timing records, the original
output of every rank and the two serial files.

All 12 MPI trajectories matched their respective serial references
at all 16 ticks, including four divergence diagnostics. Every native
file matched its own serial file byte for byte. Across builds the
[comparator](compare_checkpoints.py) checked the executable digests
and integrity seals separately. The remaining 688,594 bytes agreed
in every pair. Work, rollback inventory and measured receive totals
were unchanged.

The entries are medians over three runs. Wall time includes Slurm
launch. For rank time and peak resident memory, first take the maximum
over the ranks of each run. Received bytes sum the application counts
over all ranks.

| MPI ranks × Rayon workers | Build | Wall time (s) | Slowest rank (s) | Largest peak (KiB) | Received bytes |
| --- | --- | ---: | ---: | ---: | ---: |
| 4 × 2 | control | 28.410 | 21.544 | 435,044 | 2,121,866,288 |
| 4 × 2 | trial | 28.159 | 21.377 | 435,072 | 2,121,866,288 |
| 8 × 1 | control | 34.629 | 27.611 | 335,512 | 3,341,951,040 |
| 8 × 1 | trial | 33.737 | 26.857 | 334,456 | 3,341,951,040 |

Each percentage below is 100 × (trial / control − 1) within one
matched pair. The [archive](../../../../../../tests/reference/m3_retained_sweeps/2284f482af/slurm.json.gz)
includes the order, worker placement and raw per-rank measurements.

| MPI ranks × Rayon workers | Wall time | Slowest rank | Largest peak |
| --- | ---: | ---: | ---: |
| 4 × 2 | -0.706%, -0.525%, -1.939% | -0.713%, -0.138%, -2.332% | +0.063%, -0.084%, -0.122% |
| 8 × 1 | -2.920%, -2.613%, -2.147% | -3.069%, -2.779%, -2.412% | -0.651%, +0.306%, -0.177% |

Median wall time fell 0.88% at four ranks and 2.58% at eight.
The median peak rose 0.01% and fell 0.31%, respectively. The
direction of the memory change varied between pairs. Other jobs
shared these nodes, and Slurm allows CPU sharing on this partition.
Three pairs on a small wave with eight workers establish neither
strong nor weak scaling. The [REANA runs](../../../../../../tests/reference/m3_retained_sweeps/2284f482af/README.md)
also measured the case where every rank retains a complete rollback
parent. That configuration had a larger drop in peak memory.

## Irregular 4³ mesh with a rejected migration

The [migration probe](probe.sh) used the same two builds. Job 5091
made the serial references. Jobs 5092 and 5093 migrated the pending
registers after two mixed ticks, rejected that window, restored the
parent and repeated the evolution. The accepted owner changes were
at ticks 2, 6, 10 and 14. Both MPI layouts reproduced their own serial
files. The 11,214 bytes outside the build identities and seals also
matched across builds. Job 5096 verified the
[rank records](../../../../../../tests/reference/m3_retained_sweeps/2284f482af/migration.json.gz).

| MPI ranks × Rayon workers | Control bytes | Trial bytes | Extra per change | Extra over five changes |
| --- | ---: | ---: | ---: | ---: |
| 3 × 2 | 14,125,774 | 14,203,974 | 15,640 | 78,200 |
| 8 × 1 | 39,117,632 | 39,407,032 | 57,880 | 289,400 |

The [replay](test_retained_sweeps.py) predicts those increments
from the older owner counts and face histories. A transferred
volume adds 40 bytes. A newly subscribed face adds 120 bytes in
addition to the existing vertex record. The rejected attempt
appears in `OPEN`, the four accepted changes in `MOVE` and the
total in `COST`. Checkpoint output bytes were unchanged.

The measured totals exclude MPI protocol overhead and the separate
[agreement messages](../../../../../../apps/openmhd-mpi/src/transport.rs).
Retiring a mixed tick adds a digest exchange delivering 32 × P × (P − 1)
logical bytes for P ranks. Over 12 mixed ticks that adds 4,608 bytes
at four ranks and 21,504 at eight on the wave. The probes include
two extra mixed ticks in the rejected attempt, giving 2,688 bytes at
three ranks and 25,088 at eight. These estimates count deliveries
to other ranks. Traffic on the physical network was not measured.

## Replay

Build the two revisions independently with the
[same toolchain](OWNER_LLOYD.md#reproduction). Stage the control as
`before` and `before_revision` and the trial as `driver` and `revision`.
Keep each native restart with its own executable. The [wave script](mean_scaling.sh)
takes `--window-inputs` for the serial pair and appends the serial
output directory for the MPI jobs. The migration script takes the
serial job number for the two-node jobs.

Run the archive checks from the repository root with Python 3.12.

```bash
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_retained_sweeps.py -v
```
