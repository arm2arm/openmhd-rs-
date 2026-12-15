# Periodic clipping with distributed coordinates

On 15 December 2026, twelve static and ten moving REANA comparisons
passed. Eight further runs on two nnewl2 nodes reproduced the common
inventories. This closes the isolated paired clipping comparison for
#10. The mixed-clock MHD solver still consumes complete geometry.

## Method and controls

`HalfSpaceOracle3::build_distributed_supported_periodic` consumes a
domain, an epoch key, the sorted permanent IDs and owners, this rank's
coordinates and windings, and the parallel layout. Rebuild for each
new epoch, including a change of ownership. The [directory](SITE_COVER.md)
and ordered clipping summaries remain global.

The quantized squared covering radius R² bounds every point of each
true periodic cell. At a shared vertex each incident generator is
within R, so any two generators there are at most 2R apart. The rank
replays both sides of each owned face. A remote neighbour may require
another bisector up to 2R beyond it. For this reason the peer exchange
includes bins within 4R, using exact dyadic inequalities and retaining
ties and periodic images. The geometric clip still uses the original
2R bound. Importing coordinates never changes the cover. Empty bins
outside a rank's patch do not require a coarser search.

Local slots are monotone in global ID. Certificates carry global ordinals.
The receiver rejects an absent owner or active plane, retains the original
work charge, validates the manifold and matches both exact polygons in
opposite directions. Cell volumes, first and second moments, oriented
incidences, polygon fans, winding, translations and vertex supports are
checked against the complete-coordinate calculation. Published endpoints
and supports use global ordinals, while face references remain local.
This path uses indexed clipping even on Cartesian inputs. The measured
fixtures below are irregular.

Use binary64 on a periodic unit cube, integer windings and equal-weight
Peano–Hilbert cuts. The full fixture is generated on each rank to set up
the test and supply independent controls. Only local positions and
windings enter the distributed builder. Site counts refer to that
builder. The test process also holds control data. There is no gas EOS,
magnetic evolution or gravity in these geometry tests.

## Measured residency and communication

The static control in [site-clip](../../../../../../apps/openmhd-mpi/examples/site-clip.rs)
already has every coordinate before measurement. Both builders exchange
incident clip certificates. Only the new builder pays for discovery in
this comparison. Bytes below sum received payloads over the ranks, with
application framing. No speedup or whole-process memory claim follows.

| REANA grid | Ranks × workers | Max sites held / total | Unique faces | Paired bytes | Control bytes | Change |
|---|---|---|---|---|---|---|
| 8³ | 8 × 1 | 512 / 512 | 4,072 | 2,647,892 | 2,415,324 | +9.63% |
| 16³ | 8 × 1 | 3,896 / 4,096 | 32,744 | 13,814,744 | 12,166,496 | +13.55% |
| 32³ | 4 × 2 | 18,304 / 32,768 | 261,886 | 38,396,016 | 35,733,956 | +7.45% |
| 32³ | 8 × 1 | 13,528 / 32,768 | 261,886 | 78,808,088 | 73,647,520 | +7.01% |

At 32³ the eight-rank build retained at most 41.28% of the coordinates.
At 16³ the translated and deformed endpoint needed all 4,096 positions
on the busiest rank. The coarser cover on an irregular endpoint and
the conservative second neighbour layer are important limits. A tighter
search must preserve non-facet contacts and the two independent clips.

## Motion and volume checks

The [motion](MOTION.md) and [sweep](SWEEPS.md) tests now accept
`distributed-sweeps` in the MPI example. They reconstruct both endpoints
from separate local inputs and check both against the complete control.
The prescribed displacement includes a uniform translation and the
nonuniform motion field with dt = 1/n. The test checks a velocity boost,
velocity subscription errors, a stale cut, a changed trajectory, invalid
steps, and the Euler and Heun ledgers with their existing tolerances.

At 16³ there were 32,744 initial faces, 5,882 births and 6,450 losses
among 38,626 distinct keys. The maximum corrected relative volume
residual across those layouts was 6.59e−15 for Euler and 2.38e−15 for
Heun, rounded up. On each platform the corrected exchanges matched the
complete control. Repeated layouts at fixed resolution reproduced the
same ledger fingerprints on that platform. For the shared layouts
the platforms agreed on face counts, contact counts, site counts and
received bytes. Floating-point fingerprints differ between builds.
At 16³ the Heun residual was 2.374e−15 on REANA and 2.352e−15 on Slurm.

The endpoint test can see a face present at only one endpoint. It
does not find contacts that both appear and disappear inside the interval.
Remaining work includes integrating distributed geometry into physical
updates, removing remaining global gathers, validating rollback and
checkpoint redistribution, and measuring strong and weak scaling at
matched accuracy.

## Reproduction

The static REANA source was `ca825ab3504672d3fee275ea230fb8a8f47beb46`.
The moving REANA and Slurm source was `ac69f926825297c6c18783ce79685b8386558834`.
Only the motion example and its test helper changed between them.
Job 4784 built both MPI examples and passed 151 release mesh tests.
The [runner](paired_sites.sh) and [audit](paired_sites.py) at
`f23aa9b9c74685dd591605574f24d3183640f192` cover jobs 4785–4792.
The joint replay in job 4793 checked the eight Slurm and 22 REANA
records. Job 4794 passed 94 tests across 14 archive suites.
[Archived records](../../../../../../tests/reference/m3_paired_sites/ac69f92682/results.json)
include both sets of results. Workflow IDs are hashed and Slurm nodes
are numbered within each job.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_paired_sites.py -v
cargo build --manifest-path apps/openmhd-mpi/Cargo.toml --release --locked \
  --features large-geometry-budget --example site-clip --example owner-geometry
mpiexec -n 8 apps/openmhd-mpi/target/release/examples/site-clip irregular 32 1
mpiexec -n 8 apps/openmhd-mpi/target/release/examples/owner-geometry irregular 16 1 distributed-sweeps
```
