# Why the two clocks chose distant seeds

**The winning location changed at a nearly degenerate minimum.** The
30.6186217848 Mpc/h separation is between two initial seed choices in
separate trajectories. At a = 0.0101 each winner led its nearest competitor
by only one or two binary64 spacings. Neither box had stars or a black hole
at the time of this comparison.

Two one-process REANA replays of the [active sink fixture](../active-k08-clocks/PROTOCOL.md)
recovered both reported positions exactly. The diagnostic copied the
specific potentials immediately around the actual
[minimum selection](../../../crates/galaxy-sim/src/cosmic/stars/k08.rs)
in an instrumented private archive of `3b82cb88c`. Both runs used the
same executable. See [protocol](PROTOCOL.md), [results](results.json)
and [source, executable and workflow hashes](workflows.json).

## Potential ordering

The 245 physical kpc/h aperture around dark index 4095 has a comoving
radius of 24.25742574 Mpc/h at this epoch. It included 3,859 of 8,192
samples on each trajectory. The positions below are gas centres of mass
in comoving Mpc/h, with zero-based catalogue IDs.

| Site | ID | x | y | z | Distance to anchor |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 1538 | 7.031327508609433 | 0.7812202231412599 | 19.53126985123916 | 21.81913 |
| B | 586 | 32.03132750860943 | 13.281220223141261 | 7.031269851239158 | 23.54142 |

The solver minimizes the comoving specific potential, the sum of the
TSC mesh and short tree terms in (km/s)². Both include G and omit the
particle's self term. Smaller values rank first.

| Clock | A potential (rank) | B potential (rank) | Runner-up IDs | Runner-up minus winner |
| --- | ---: | ---: | --- | ---: |
| Shared | −79984.24894470122 (1) | −79984.24894470077 (477) | 1282, 1294 | 2.91038305e−11 |
| Mixed | −79984.24868581037 (215) | −79984.24868581079 (1) | 826, 3402 | 1.45519152e−11 |

Each runner-up value is shared by two IDs. Each winning value is unique.
The two gaps are 3.64e−16 and 1.82e−16 of the respective absolute winning
potential. At this magnitude the distance to the next representable f64
is 1.45519152e−11.

| B minus A | Mesh | Short | Rounded total |
| --- | ---: | ---: | ---: |
| Shared | +3.41287887e−10 | +1.01863407e−10 | +4.51109372e−10 |
| Mixed | −4.20186552e−10 | 0 | −4.22005542e−10 |

The final column subtracts the two already rounded total potentials.
The component differences were taken separately. The mixed sign change
is visible in the mesh term. Full tables for the [shared](evidence/shared1.tsv.xz)
and [mixed](evidence/mixed1.tsv.xz) clocks retain every eligible row.
Each table sorts by the same total potential and keeps catalogue order
within exact ties.

## Translation check

The lattice spacing is 3.125 Mpc/h. A and B have indices (2, 0, 6)
and (10, 4, 2). The vector (8, 4, −4) lattice spacings preserves the
four-cell x period of the dark perturbation. It shifts the 32³ mesh by
(16, 8, −8) mesh intervals. At initialization the translated positions,
masses, velocities and gas energies agreed exactly for the full arrays.
At the seed solve the maximum translated position residual was
6.16e−15 Mpc/h or less for shared and 7.95e−15 Mpc/h or less for mixed.
The maximum velocity residual before the closing kick was below
5e−16 km/s. Translated masses still agreed exactly.

The fixed anchor breaks this symmetry of the search region. Translating
the matter while holding the aperture fixed changed membership for
4,938 rows per case. **Both A and B stayed eligible.** Each aperture
included 484 gas samples in their x phase. Their full potential spread
was 4.80e−10 for shared and 7.57e−10 for mixed. The nearest sample outside
that family was about 3,980 (km/s)² above the minimum on both clocks.
A different winner in that group gives little information about the
physical accuracy of the two trajectories. This audit leaves the
selection rule unchanged. Later source transfers can depend on the
chosen location.

## Replay

From the repository root, stage a fresh private directory. The script
uses the pinned Git object, inserts [the observer](probe.rs) only in
the copy and reports hashes. The active example stays byte-identical.

```sh
python3 -B benchmarks/cosmology/seed-gap/stage.py results/seed-gap-stage
cd results/seed-gap-stage
export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
cargo build --release --locked --offline --target x86_64-unknown-linux-gnu \
  --manifest-path apps/openmhd-mpi/Cargo.toml --example cosmic-stars-mpi
```

Use MPICH 5.0.3 and the build environment in [workflows.json](workflows.json).
In two separate concurrent REANA workflows stage the executable as
`solver`, the matching runtime as `mpi.tar`, the original
[case wrapper](../active-k08-clocks/case.py) and [audit.py](audit.py).
Give each workflow one CPU, 8 GiB and one Rayon and numerical library
thread. Run `python3 -B audit.py shared1` or `python3 -B audit.py mixed1`.
The original driver runs its three short intervals and all endpoint
checks. The observer records the seed decision only once. Keep
`ordering.tsv.xz` and standard output. The [shared log](evidence/shared1.txt)
and [mixed log](evidence/mixed1.txt) contain the raw summaries and both
compressed and uncompressed table hashes.
