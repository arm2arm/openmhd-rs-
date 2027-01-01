# Distributed carried fields in a periodic gas box

**All eight physical comparisons matched the single-process reference
bit for bit.** Five invalid requests stopped without changing a file.
This covers two steps on 16³ gas cells and 16³ dark particles with the
common gravity clock. The opt-in mode is `gas-magnetic-mpi`.
See [the registered comparison](PROTOCOL.md), [MPI plan](MPI.md),
[case receipts](cases.json), [comparisons](comparison.json),
[builds and Rust controls](controls.json), [reductions](receipts.json)
and [replay](REPLAY.md).

These controls address the first part of [#561](https://github.com/arm2arm/openmhd-rs-/issues/561).
They use the carried magnetic model of `galaxy-sim`. The [external comparison](../README.md)
still fails three of thirteen limits against AREPO. The [bounded galaxy control](../../../../galaxy/carried-mpi/README.md)
uses this exchange during the gas solve and retains global outer phases.
The coupled `mhd-vector-pot` solver, adaptive cell count, stellar
sources and individual magnetic clocks require their own evidence.

The [dark gravity substep controls](blocks/README.md) extend the
fixed-count periodic run to an adaptive dark clock. They retain this
shared mode and its original checkpoint format.

## What moved between ranks

Each gas owner builds the two rings of its quadratic fit from first-ring
connectivity supplied by neighbouring owners. The outer ring exchanges
centres and A. Owners send fitted derivatives, bounds and velocity gradients
to the immediate ghosts. The left owner evaluates each face. Receivers
check both global indices and the image offset. Each cell owner sums
its own signed transfers in reference order. Ordered scalar sums preserve
the work and heat accounts.

In the [face test](../../../../../crates/galaxy-sim/src/magnetic/carried/divided/tests.rs)
all 12,288 faces had two opposite contributions. There were 512
cross-partition faces with two peers and 768 with three. Every shared
face had nonzero stress, potential damping and energy transfer. Each
signed value matched the serial value bit for bit. The dispatcher
probe counted exactly one evaluation on the left owner.

The [in-process controls](../../../../../crates/galaxy-sim/tests/cosmic_magnetic_divided.rs)
used a nonuniform potential with a mean field, and a zero-field control.
The maximum difference in the 28 samples was zero. Between the two
steps, Hilbert sorting moved 2,048 and 2,560 stable IDs to other owners
for two and three peers respectively. All labels remained a permutation.
A separate 8³ run left two of three peers empty. An excessive field
triggered a failed step without changing the saved quantities. Other
controls rejected an inconsistent mean, stale ghost, duplicate ID,
adaptation and dark subcycling.

## Independent MPI processes

The actual MPICH jobs used a common executable and one thread per rank.
The reference was the original `gas-magnetic` mode in that binary.
Each seed had one reference and direct runs with one, two and three
processes. Two additional nonzero cases stopped after one step and
changed the process count from two to three and three to two. Both
continuations also matched the uninterrupted run on the receiving
layout exactly. The companion format `FMPI0001` binds the gas bytes,
labels and field rows to the same epoch. The four restart mutations
damaged A, altered a dark velocity, changed the seed or changed the
motion choice. A fifth case requested a dark block clock.

The scale factor advanced from 0.015625 to 0.0162. With the 1e-14 h G
seed, the volume mean of the comoving field magnitude ended at
9.99999944e-15 h G. The dimensionless volume-weighted
Σ V h |D| / Σ V |B| was 3.79911604e-8 for the linear gradient trace
and 3.79904862e-8 for arithmetic face fluxes. No fit fell back to
linear. Zero-field runs had exactly zero field, work, heat and magnetic
energies. Both divergence ratios were undefined as expected. The
profiles contain wall times separately from the physical comparisons.

### Seeded run, both complete steps combined

| Ranks | Rank | Owned | Peak field rows | Peak two-ring rows | Peak RSS (bytes) | Sent words | Received words | Seconds |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0 | 4,096 | 4,096 | 4,096 | 149,868,544 | 0 | 0 | 1.094470 |
| 2 | 0 | 2,048 | 2,560 | 3,072 | 150,204,416 | 1,034,880 | 847,137 | 0.584452 |
| 2 | 1 | 2,048 | 2,560 | 3,072 | 149,786,624 | 847,137 | 1,034,880 | 0.584435 |
| 3 | 0 | 1,024 | 1,568 | 2,208 | 104,554,496 | 1,030,028 | 881,252 | 0.446402 |
| 3 | 1 | 1,024 | 1,568 | 2,208 | 103,165,952 | 981,275 | 1,016,316 | 0.446429 |
| 3 | 2 | 2,048 | 2,560 | 3,072 | 104,955,904 | 903,535 | 1,017,270 | 0.446424 |

The [full profiles](profiles.json) include zero seeds and restarts.
The timed phase surrounds `Universe::step`, including gravity, magnetic
and gas evolution, and rollback preparation. It excludes catalogue
parsing and snapshot I/O. Words are logical binary64 payloads, with
self copies excluded and reductions counted separately. RSS is for
the entire process, including startup and input. Storage counts are
the number of rows in each table, including ghosts. Temporary arrays
and the rollback copy also consume memory. The shared-worker timings
have one observation per layout. They establish no cluster scaling law.

## Validation scope

All measurements ran on REANA. Earlier rustfmt reports on `4dacf1af2`,
`d6a236d0c` and `3115b8efe` identified formatting differences.
The corresponding corrections were applied. At `5d3781dcc` the MPI
workspace passed formatting and all-target, all-feature Clippy, compiled
its test programs and dynamically linked the release example to MPICH.
The root workspace at `2ec1cb66c` passed formatting and the same lint
checks and compiled 121 test executables. The original 19 named checks passed at
`4dacf1af2`. The final run repeated all 19 and added the per-face audit,
with all 20 passing at `2ec1cb66c`. Both runs have separate workflow IDs,
hashes and logs in [controls.json](controls.json). The complete workspace
test suite was compiled only.
