# Cosmology and magnetic transport on 30 December 2026

**31 December follow-up.** The [coupled MPI experiment](../cosmology/formation-history/magnetic/README.md)
now advances the carried field and stellar sources together. The
original measurements below used separate paths.

**30 December results.** The stellar and magnetic boxes were separate.
The former advances gas, dark matter, stars and a seed black hole with
feedback. It supports individual particle gravity clocks. The magnetic
controls below keep a shared clock, fixed gas count and no stellar
sources. The fully coupled magnetized cosmological volume remains open.

## What the simulations show

| Comparison | Measured result | Limit on interpretation |
|---|---|---|
| [Sixteen UV histories](../cosmology/ultraviolet/paired/README.md) | Synthetic UV raised final gas thermal energy by 7.86% and 7.94% on the two clocks at 64³. At 32³ the increase was about 18%. | At 64³ each run produced zero to two stellar particles and none of the black holes accreted. The response depends on gas resolution. |
| [Star formation threshold](../cosmology/ultraviolet/onset/README.md) | The pressure match at 10⁴ K had a solution in all 22 cases. Six illuminated thermal scans lacked complete coverage. | The original prescription remains in use. No physical reionization history was tested. |
| [Cold carbon in an expanding gas](../cosmology/cooling-tables/cii/expanding/mpi/README.md) | All 19 MPI checks passed, including a change from two to four ranks. At z = 12 the gas radiated 5,495 J/kg. At z = 48 the microwave background supplied 1,997 J/kg. | The 16³ gas was uniform with zero ionizing UV, no births or sinks and a restricted carbon abundance. |
| [Particle identities](../cosmology/formation-history/host/matched/ancestry/native/README.md) | Every dark ID survived from z = 63 to z = 10 on both grids. | At 64³ and z = 10 the [mean temperature](../cosmology/formation-history/host/matched/ancestry/native/debt/README.md) in AREPO was 24.72% lower. All dark groups contained at most four particles. |
| [Plane shock](../cosmology/gas-box/shock/planes/subcell/crossing/relative/flux/coupled/node/RESULTS.md) | A new midpoint reduced the velocity error by 0.049–0.329% but raised the work error by 0.97–2.59%. | All 24 comparisons failed the combined requirements. The midpoint stays disabled. |
| [Periodic MPI](../cosmology/gas-box/magnetic/divided/README.md) and [galaxy MPI](../galaxy/carried-mpi/README.md) | Each driver matched all eight physical comparisons bit for bit. Both restart directions between two and three ranks matched. | Both are two-step comparisons of the carried field in `galaxy-sim`. The galaxy retains global data outside the gas solve. |

The [perpendicular shock](../m2/planar-motion/perpendicular/README.md)
and [prescribed waves](../m2/deforming-ladder/c4/README.md) use the
separate `mhd-vector-pot` update. The plane shock row measures a
different gas experiment. Keep these verdicts separate.

## Combined REANA check

The [summary](summary.json) covers 84 finished workflows. Two builds
ran `cargo fmt --all -- --check`, Clippy on the workspace with all
targets and features, and `cargo test --workspace --locked --offline --no-run`.
Both succeeded. The MPI build linked the galaxy field, cosmological
source and carbon examples. The compiled sources were assembled at
`16a965863`. The Git objects for `apps`, `crates`, `Cargo.toml` and
`Cargo.lock` match integration commit `7579316fd`. The summary records
their full identifiers. The builds compiled the workspace and the
following 61 selected tests ran separately.

| Rust test group | Passed |
|---|---:|
| Particle identities and driver options | 8 |
| Cold carbon | 17 |
| UV and cooling | 5 + 6 |
| Distributed magnetic field | 8 |
| Block timesteps | 6 |
| Expanding magnetic gas | 5 |
| System and carried-field library tests | 3 + 3 |

In the [expanding gas tests](../../crates/galaxy-sim/tests/cosmic_magnetic.rs),
refining from 16³ to 32³ cells reduced the normalized Alfvén velocity
and field errors from 0.048 and 0.063 to 0.012 and 0.015 at scale factor
0.2. The flux-freezing error in a collapsing wave fell from 0.0491 to
0.0148 at scale factor 0.6. Both tests used the
[carried field](../cosmology/gas-box/magnetic/PROTOCOL.md).

Nineteen more workflows exercised the galaxy MPI example. All ten
physical results, including the two references, had the same state
digests as the earlier [galaxy run](../galaxy/carried-mpi/README.md).
Eight comparisons matched exactly and all nine invalid cases were
rejected on every rank. Two separate workflows checked the comparisons
and recomputed the physical accounts from the state rows.

### Replay on REANA

The [archive](checks.tar.xz) contains the test logs, build records,
case results and both reductions. The [verifier](verify.py) checks
the records, reproduces the summary and compares it byte for byte.
It does not rerun the Rust executables or reconstruct the raw MPI
states. From the repository root, use a Linux worker with one CPU,
2 GiB and Python 3.10 or later with the standard library.

```sh
python3 -B benchmarks/roadmap-20261230/verify.py
```

Archive SHA-256 is `b6b535eec2e8a3ad74d2051e0a0d1d8fb695bc940760ee1571b2ccc45e433099`.
The [replay receipt](receipt.json) includes the earlier failed attempt
to print the archive digest. The corrected verifier read the bytes of
the same input archive. Recording and replay produced identical hashes
on REANA in `om26-joint-b8dae5ed95-replay.1`.

## Where the outstanding work is recorded

The [roadmap](../../docs/ROADMAP.md) retains all ten open items. In
particular, [#546](https://github.com/arm2arm/openmhd-rs-/issues/546)
still needs a physical background and a reviewed threshold choice.
For [#547](https://github.com/arm2arm/openmhd-rs-/issues/547), measure
enriched gas under radiation with ordinary and star-forming phases
before interpreting any change in stellar or black hole mass. For
[#561](https://github.com/arm2arm/openmhd-rs-/issues/561), the eight
comparisons per driver cover two steps with a fixed gas count. The separate
[MPI work for moving MHD](https://github.com/arm2arm/openmhd-rs-/issues/552)
requires distributed mesh and state, bounded restart and measured
multi-node performance.
