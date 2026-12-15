# Owner-local periodic geometry with derivative supports

Registered 15 December 2026 UTC. This isolates the supported geometry
needed for a moving epoch. The time integrator still consumes the
complete catalogue. Keep this comparison independent of acceptance of
any time step or physical solution.

Build the periodic unit cube in binary64 with the [irregular generator
fixture](SCALING.md) and trajectory windings (i mod 3 − 1, −1, floor(i/3)
mod 2) for zero-based ID i. Use equal weights and a Peano–Hilbert cut.
Run the local supported builder first and the full supported MPI builder
second in the same process, on the same input and team. All multi-rank
cases span both nodes with one core per worker. Use the existing
`large-geometry-budget` at both sizes. Run a small Cartesian control with
the same winding convention and a single-site periodic self-pair control
with idle ranks. Include the small all-pairs irregular path and indexed
8³ and 16³ paths, with a hybrid repeat at 8³. Require a passing one-rank
8³ comparison before launching the other layouts.

Every rank must compare its complete local catalogue with the subset
selected independently from the reference. Require exact agreement on
generator, central moments, volume, bounds, surface area, oriented
incidences, polygon coordinates, primary and fallback face quadrature
data and every supporting plane at every vertex. The only remapping
allowed is from the global ordered face list to the incident sublist for
the local incidence indices. The support and face endpoint ordinals
still address the full generator inventory. Check ranks with no cells
and both orientations of periodic self-pairs. Sum the cell counts once
and bound the sum of incident faces between one and two copies. Verify
the ordered summary and direct certificate byte counts. Stop a case
on any discrepancy.

Report resident records and received payload. The comparison retains
the patch during the full rebuild and uses a fixed order. No timing or
peak memory conclusion follows from this experiment. Keep the existing
solver path unchanged while this geometry is evaluated.

## Direct Cartesian construction

The first ten comparisons used a complete product construction followed
by selection on each rank. Repeat all ten after removing the temporary
global product mesh. Add a regular 16³ mesh with eight ranks and one
worker per rank and repeat with four ranks and two workers each. Require
all common cases to match the first archive per rank for all counts
and byte volumes. Retain the same controls on every rank and the same
time and memory exclusions. Test permuted site IDs, unequal gaps and
winding across three additional decompositions at unit-test scale.

## What the local builder keeps

[The builder](../../../../../../crates/moving-mesh/src/three_d/oracle/certified/patch.rs)
returns cells in global generator order and faces in canonical key order.
Incidence indices are local to the patch. Face endpoints and vertex
support planes refer to the original input ordinals. The caller must
keep those ordinal meanings unchanged. This object cannot be used as
a complete geometry epoch.

On an irregular mesh each owned clip contributes one 216-byte summary
to the ordered budget and volume checks. Each remote incident rank
receives one copy of the exact certificate, including the derivative
support data. Each receiving rank verifies the digest against the owner
summary, reconstructs the matching polygons and validates the local
surface and moment closure. Temporary summary storage covers one tile.
The caller still supplies the complete generator list and partition.
Large irregular meshes still use a replicated search index.

On a [periodic product](../../../../../../crates/moving-mesh/src/three_d/oracle/product/local.rs)
the rank constructs its cells, the positive face in each axis and any
negative face whose positive side has a remote owner. A self-neighbour
therefore contributes one face and two opposite incidences. The rank
recomputes the remote scalar volumes in global order for the compensated
domain sum. It never needs a remote cell catalogue on this path. The
global coordinate arrays and address map remain in memory.

## Result on nnewl2

All 12 layouts matched the full control. The one-rank control used one
node. Each remaining layout ran across both nodes. The first 10 also
matched the original projection build for every rank count and byte
volume. At 8³ the four-rank run gave identical inventories and traffic
with one or two Rayon workers per rank.

Cell and incident face entries show the largest local count on any rank.
The reference stores all sites and all distinct faces on every rank.
Traffic sums the materialized payload counters across ranks, excluding
collective agreement hashes. Each pair of byte columns refers only to
the supported geometry build.

| Mesh | Ranks × workers | Local cells | Local faces | All faces | Full bytes | Local bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| irregular 8³ | 1 × 1 | 512 | 4,072 | 4,072 | 0 | 0 |
| product 1³ | 4 × 1 | 1 | 3 | 3 | 0 | 0 |
| product 4³ | 4 × 1 | 16 | 64 | 192 | 0 | 0 |
| irregular 2³ | 4 × 1 | 2 | 31 | 59 | 33,264 | 39,024 |
| irregular 8³ | 2 × 1 | 256 | 2,333 | 4,072 | 762,064 | 500,480 |
| irregular 8³ | 4 × 1 | 128 | 1,310 | 4,072 | 2,286,240 | 1,258,516 |
| irregular 8³ | 4 × 2 | 128 | 1,310 | 4,072 | 2,286,240 | 1,258,516 |
| irregular 8³ | 8 × 1 | 64 | 717 | 4,072 | 5,334,784 | 2,415,324 |
| irregular 16³ | 4 × 1 | 1,024 | 9,347 | 32,744 | 18,382,656 | 6,198,336 |
| irregular 16³ | 8 × 1 | 512 | 4,949 | 32,744 | 42,894,656 | 12,166,496 |
| product 16³ | 8 × 1 | 512 | 1,728 | 12,288 | 0 | 0 |
| product 16³ | 4 × 2 | 1,024 | 3,328 | 12,288 | 0 | 0 |

At 16³ on eight ranks the irregular case reduced receive volume by
71.64% and the maximum face count by 84.89%. At 2³ all six remote
cells touch each rank's two owned cells. The extra summaries and
framing increased traffic by 17.32%. The one-site product put all
three self-image faces on one rank. The other three ranks were empty.

The comparison uses the same Rust build for both sides. It checks all
cell and face fields through Rust's round-tripping debug representation,
including signed zeros and private fan data. Supports are compared
directly. The archived reports contain counts and measurements.
Rechecking the polygons themselves requires the MPI executable.
The accepted MHD step still uses the complete geometry. Connecting
this builder to motion, stencils, face sweeps, synchronization and
restart requires separate end-to-end comparisons.

## Reproduction

Build [the paired executable](../../../../../../apps/openmhd-mpi/examples/owner-geometry.rs)
at `4435e77a66ebf8e19ca46f32a26f5c1ad2f80388` using Rust 1.97.1 and Open MPI 5.0.10.

```sh
cargo build --manifest-path apps/openmhd-mpi/Cargo.toml --release --locked \
  --features large-geometry-budget --example owner-geometry
```

Launch `owner-geometry irregular 16 1` for the eight-rank irregular
example, binding exactly one core per rank. Select `product` in place
of `irregular` for the Cartesian control. The [Slurm driver](supported.sh)
and [reader](supported.py) at `9904190665bd466a780971d2a784aff71df51cc9`
record the launch settings, arguments and exact case lists.

The [first archive](../../../../../../tests/reference/m3_supported_geometry/6973b5e660/matrix.json)
used source `6973b5e660a81349a8f37419e72f7506c36f96ee` and
reader `8c2387b9f6f2b40192723f2fbc344a511dac677f`. Job 4292 passed
10 geometry tests and strict MPI example Clippy. Jobs 4293–4302 ran
the comparisons. Jobs 4303–4304 verified the records and passed 37
replay and negative tests.

The [direct archive](../../../../../../tests/reference/m3_supported_geometry/4435e77a66/matrix.json)
used job 4314 for 11 geometry tests, the release builds and strict MPI
example Clippy. Library Clippy reported five range-loop warnings on
both builds. Jobs 4315–4326 ran the comparisons. Job 4327 rechecked
all rank files and compared both archives. Job 4328 passed all 39
replay and negative tests, including seven in the following command.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_supported.py -v
```
