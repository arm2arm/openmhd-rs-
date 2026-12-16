# Gravity refinement at fixed gas update times

14 December 2026 UTC · [Plan](PLAN.md) · [Measured values](../../../../../../../../../tests/reference/m4_face_work/526debbfc1/measurements.csv) · [Run identities and hashes](../../../../../../../../../tests/reference/m4_face_work/526debbfc1/checks.json)

A shorter gravity interval changed the total energy balance much less
than a shorter gas window in the two gas-driven plane waves. This
comparison keeps gas resolution at 8³ cells, the spectral force grid at
16³ nodes and the end time at 2H with H = 1/256. The initial states
match byte for byte within each comparison. The gas is magnetic, the
particles are live, and the scale factor stays fixed at one.

A and B each use four mixed gas windows. B doubles the number of
gravity intervals from two to four. C retains four gravity intervals
and uses eight gas windows, recomputing velocities and the Lloyd
correction twice as often. The gas step and plane motion both change
in C. The comparison cannot separate these two effects.

## Results

All entries are signed and in $10^{-9}$ box energy units. The first
three columns give total energy change over the trajectory. The final
two compare that change across schedules. A positive difference here
means a less negative energy change.

| Motion | DM | A | B | C | Gravity, B − A | Gas and motion, C − B |
|---|---:|---:|---:|---:|---:|---:|
| Prescribed drift | 8³ | −2551.922 | −2550.880 | −2549.857 | +1.042 | +1.024 |
| Prescribed drift | 16³ | −1074.489 | −1072.174 | −1071.150 | +2.315 | +1.024 |
| Gas-driven | 8³ | −2748.876 | −2748.066 | −2701.079 | +0.810 | +46.987 |
| Gas-driven | 16³ | −1291.957 | −1290.018 | −1238.733 | +1.939 | +51.285 |

The gas self-gravity component accounts for +47.790 and +47.783
in the two gas-driven C − B comparisons. The corresponding change
with prescribed drift is about −0.036 in both. The gas work residual
from particles still changes sign with particle sampling. In B it
is +401.491 with 8³ particles and −754.742 with 16³. A shorter gravity
step alone does not remove that sensitivity.

Each schedule passed its mixed cell and face counts, positive volumes,
force reciprocity, swept-volume and work checks. The largest absolute
plane velocity discrepancy in B was 5.70e−14. Maximum conservation
replay error was 1.73e−13, and the three magnetic divergence measures
were at most 9.72e−17 on this longitudinal-field control. All 40
intervals increased the mass-weighted mean log entropy proxy.
These short planar trajectories cannot qualify general moving-mesh
collapse. The [next comparison](motion/README.md) separated the path update
frequency from the gas steps at fixed gravity timing. Breaking the
plane symmetry remains open.

## Reproduction

The locked release at `526debbfc16dd17f9c4b1ab9eb7e4428da96dd75` passed 38 cosmology,
18 example and six moving adaptation tests with strict example lint
in Slurm job 2929. The pinned Rust 1.85.1 workspace passed 951 tests
with ten ignored in job 2939. Jobs 2940–2943 passed 18 Python tests.
Four workers and one BLAS thread per allocation were used in
2944–2955 and 2956–2967. All 12 repeats matched the complete original
traces and reports byte for byte, including the native restart at H.

The eight A and C histories agree with the [earlier controls](../README.md)
through every printed physical row. The terminal `MATCH` digest differs
across builds. The [checkpoint format](../../../../../../../../../crates/mhd-vector-pot/src/moving3/checkpoint.rs)
includes source and executable fingerprints. The archive retains
both digests, the new full trace hashes and the four new B traces.
[The checker](check_cadence.py) reconstructs the eight shared text
streams using their own recorded terminal digests and verifies both
new run hashes. No checkpoint is rewritten. Byte identity of the
underlying checkpoint across builds has not been established.

Jobs 2968 and 2969 ran both checks from a fresh archive. Run the first
command with standard-library Python. The full replay and tests use
NumPy, with Python 3.10.20 and NumPy 1.26.4 on the recorded run.

```sh
d=benchmarks/m4/adaptation/volume/work/flux/refine/fluid/cadence
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B "$d/check_cadence.py"
python3 -B "$d/test_cadence.py" -v
python3 -B "$d/check_cadence.py" --replay
```

For new trajectories, build `cargo build --locked --release -p cosmology --example adaptive-gravity`
at the recorded driver revision. Use the published [runner](run.py)
and supply the absolute path and SHA-256 of your executable. Run
each invocation in a separate four-worker allocation. For each of
the four groups, B and C both require a successful A for that group.

```sh
python3 -B "$d/run.py" "$out" "$driver" "$digest" fluid-spectral-g8p16 A
python3 -B "$d/run.py" "$out" "$driver" "$digest" fluid-spectral-g8p16 B
python3 -B "$d/run.py" "$out" "$driver" "$digest" fluid-spectral-g8p16 C
```

Repeat for `fluid-spectral-g8p16d16`, `drift-spectral-g8p16` and
`drift-spectral-g8p16d16`. Keep the thresholds in the original plan.
