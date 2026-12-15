# Periodic clipping with a smaller coordinate halo

The optional `build_narrow_supported_periodic` method tries the [periodic
site search](SITE_COVER.md) with radius 2R before requesting the full
[paired clipping halo](PAIRED_SITES.md) of radius 4R. R bounds the distance
to the nearest generator throughout the periodic domain. Both methods
use the same 2R clipping rule and preserve ties.

A local cell's own clipping candidates are within 2R. Reconstructing the
opposite side of an incident face can also need an active site farther
away. The producer's ordered ordinal list is checked against its moment
digest and epoch before a receiver tests membership. Ranks vote after
each tile, including those without cells. A missing active site causes
all ranks to discard the unpublished trial and repeat it once with a
fresh epoch and the wider halo. Identity, framing and digest errors
remain failures. A retry reports the final site count and charges both
attempts to the measured receive counter.

## Results on 15 December 2026

Nineteen REANA cases and five two-node nnewl2 cases matched their
complete-coordinate controls. These are geometric comparisons on a
binary64 periodic unit cube, using the same Peano–Hilbert cuts as the
wide-halo trials except for two deliberately unbalanced layouts.
The initial irregular grids gave the following measurements. Sites are
the maximum per rank. Bytes sum the measured application receipts over
all ranks and include ordered moment summaries and vote framing.

| Grid | Ranks × workers | Sites at 4R | Sites at 2R | Bytes at 4R | Bytes at 2R |
|---|---|---|---|---|---|
| 8³ | 8 × 1 | 512 | 512 | 2,647,892 | 2,649,348 |
| 16³ | 8 × 1 | 3,896 | 1,728 | 13,814,744 | 12,855,128 |
| 32³ | 4 × 2 | 18,304 | 12,800 | 38,396,016 | 37,183,088 |
| 32³ | 8 × 1 | 13,528 | 8,000 | 78,808,088 | 76,424,728 |

At 32³ the eight-rank search kept 24.41% of all 32,768 positions on
the busiest rank. This reduced the peak count by 40.86% and traffic by
3.02% relative to 4R. All 261,886 faces matched. The comparison with a
control supplied with every coordinate in advance still shows a cost
of 2,777,208 extra bytes. At 8³ the extra 1,456 bytes come from the
single tile vote across eight ranks. These counts do not measure total
process memory or a speedup.

At 16³ the translated and deformed endpoint still used all 4,096 sites
on at least one rank. The coarser cover was enough to do that without
a retry. The velocity, Euler and Heun records matched the earlier
measurements within each toolchain, including 5,882 face births and
6,450 losses. Across toolchains the replay checks integer inventories
and byte counts. The fixture covers the two endpoints and the associated
sweeps. Transient contacts absent from both endpoints, full MHD dynamics,
storage of the synchronized parent and scaling remain separate tests.

## Exercising the retry

The 8³ stress case assigns one generator to rank zero and 511 to
rank one. Two additional ranks are idle in the four-rank run. Three
collinear sites in bins 0, 2 and 4 make a remote site active in the
middle cell and absent from the first owner's narrow halo. Every rank
reported the retry. Both layouts recovered all 1,708 faces, with no
coordinates retained by the idle ranks. The four-rank case received
811,408 bytes across the two attempts. The small regression also
rejects stale, damaged and misidentified producer data.

## Reproduction

The solver and fixtures were built at `1cc71d40db39e9cb62ba9185b68a5b947fbca35f`.
The [Slurm runner](narrow_sites.sh) and [audit](narrow_sites.py) are at
`b8394ed851a127cd6eddf0fd6a24b7e1a9406ad8`. The [records](../../../../../../tests/reference/m3_narrow_sites/1cc71d40db/results.json)
use hashed REANA IDs and within-job Slurm node labels. Job 4805 passed
152 release mesh tests and built both drivers. Job 4806 checked the
retry before 4807–4810 ran static and moving comparisons. Job 4812
replayed the 19 REANA results and the five Slurm results. Job 4813
passed 102 tests in 15 archive suites.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_narrow_sites.py -v
cargo build --manifest-path apps/openmhd-mpi/Cargo.toml --release --locked \
  --features large-geometry-budget --example site-clip --example owner-geometry
mpiexec -n 4 apps/openmhd-mpi/target/release/examples/site-clip retry 8 1 narrow
mpiexec -n 8 apps/openmhd-mpi/target/release/examples/site-clip irregular 32 1 narrow
mpiexec -n 8 apps/openmhd-mpi/target/release/examples/owner-geometry irregular 16 1 narrow-sweeps
```
