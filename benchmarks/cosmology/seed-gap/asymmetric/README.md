# A single displaced dark particle resolves the seed ambiguity

**Both clocks selected gas ID 2 at the same position.** Moving one dark
particle in the [original lattice](../README.md) increased the gap
between the lowest two potentials from one or two binary64 spacings to
about 18% of the absolute minimum. The chosen site, accreted mass and
heat agreed across both runs. This result is limited to one synthetic
perturbation, three short intervals and a single process per simulation.

## Which site won

The [registered displacement](PROTOCOL.md) moved dark index 1 by
(1/8, −1/4, −3/8) lattice spacings in a 50 Mpc/h periodic cube with
16³ gas cells and 16³ dark particles. It preserved all masses and
velocities. Its minimum-image distance from the fixed anchor particle
at initialization changed from 8.490804 to 8.227212 comoving Mpc/h.
At a = 0.0101 this distance was 8.227257 Mpc/h on both trajectories,
within the 24.257426 Mpc/h search radius. Each search included 3,859
samples. In the adaptive run 3,072 dark particles used bin 1 and
1,024 used bin 2 during the first interval. Both bins received kicks.

The seed position was (7.031306101395764, 0.7813241433755928,
0.7813168702701565) comoving Mpc/h. Each table lists the comoving
specific potential in (km/s)², including both mesh and short-range
terms. The relative gap is the runner-up minus the winner divided
by the absolute winning potential. Both gaps exceed the registered
10⁻⁸ separation criterion.

| Clock and full ordering | Gas ID 2 | Gas ID 3842, second | Gap | Relative gap |
| --- | ---: | ---: | ---: | ---: |
| [Shared](evidence/shared1.tsv.xz) | −100406.754936 | −82309.226641 | 18097.528295 | 0.180242139 |
| [Adaptive dark](evidence/mixed1.tsv.xz) | −100406.754329 | −82309.226333 | 18097.527996 | 0.180242137 |

## Assembly and heating

The [active source recipe](../../active-k08-clocks/PROTOCOL.md)
started with zero stars. Both trajectories formed 1,646 stars by the
first endpoint. Host stellar mass was 21.135799 in units of 10¹⁰ solar
masses/h, above the activation threshold of 1.2. At a = 0.0101 gas
supplied the full 0.002 seed in those units. Accretion and feedback
began during the next interval. Heat uses the same mass unit times
(km/s)². Distances are comoving Mpc/h.

| a | Drift from seed, shared | Drift from seed, adaptive | Distance between sinks | Mass accreted in interval | Heat in interval |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.0101 | 0 | 0 | 0 | 0 | 0 |
| 0.010101 | 9.774985813e−7 | 9.774985721e−7 | 1.0991e−14 | 6.434766118e−8 | 28.916396862 |
| 0.010102 | 1.965973831e−6 | 1.965973812e−6 | 2.2982e−14 | 6.435291688e−8 | 28.918758658 |

Both sinks accreted at the Eddington cap, first 4.125880975e22 and
then 4.126013720e22 kg/s. The two clocks agreed exactly on cumulative
accreted mass (1.2870057806323015e−7) and heat (57.83515552037508).
The [independent reduction](results.json) found zero relative error
in transferred mass from the capped rates and at most 2.46e−16 in
the 0.005 × accreted mass × c² heat law. Relative drift over all
endpoints stayed below 2.29e−14 for gas plus stars plus sink mass
and 6.17e−14 for total canonical momentum. The two sink trajectories
differ slightly, and longer evolution or another perturbation could
change the agreement.

## How to replay

The [protocol](PROTOCOL.md) fixes the displacement and the separation
test before either run. The [staging script](stage.py) first calls
the [original probe builder](../stage.py) for the frozen source archive
and then changes one dark position in that private copy. It asserts the
exact initial and displaced coordinates. No solver rule, source parameter,
clock setting or threshold changed.

```sh
python3 -B benchmarks/cosmology/seed-gap/asymmetric/stage.py results/asymmetric-stage
cd results/asymmetric-stage
export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
cargo build --release --locked --offline --target x86_64-unknown-linux-gnu \
  --manifest-path apps/openmhd-mpi/Cargo.toml --example cosmic-stars-mpi
```

Use the [recorded toolchain and hashes](workflows.json), MPICH 5.0.3,
one CPU and 8 GiB for each serial REANA case. Set one thread per library.
In two concurrent workflows stage the compiled example as `solver`,
[case.py](../../active-k08-clocks/case.py), the matching runtime as
`mpi.tar` and this directory's [audit.py](audit.py). Run
`python3 -B audit.py shared1` or `python3 -B audit.py mixed1`. Each
workflow writes `ordering.tsv.xz` and prints the original driver reports
and the ranked minimum. Retain the logs as [shared1.txt](evidence/shared1.txt)
and [mixed1.txt](evidence/mixed1.txt). In a third REANA workflow stage both
logs with [compare.py](compare.py) and run `python3 -B compare.py` to
reproduce [results.json](results.json).
