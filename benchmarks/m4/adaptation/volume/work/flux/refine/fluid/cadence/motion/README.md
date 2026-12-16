# Gas clocks and plane updates at fixed gravity timing

In this short wave, updating the Lloyd-corrected mesh velocities twice
as often accounted for **98.0–98.2% of the shift in total energy change**
previously measured when both the gas and motion steps were halved.
The total energy change stayed negative. The work residual from the
particle force on the gas still changed sign with particle sampling.

[Plan](PLAN.md) · [Earlier experiment](../README.md) · [Measurements](../../../../../../../../../../tests/reference/m4_face_work/b9922fcf18/measurements.csv)

## Controlled comparison

Use the same periodic unit cube, fixed scale factor one, binary64,
ideal gas with γ = 5/3 and longitudinal mean field (0.25, 0, 0)
as the [plane-wave reference](../../PLAN.md). The gas has 8³ cells.
A 16³ spectral particle mesh supplies forces at H/2 for H = 1/256.
Every trajectory runs to 2H with a joint restart at H. Compare
8³ and 16³ live particles. Use the same opening state for B, D and C.

| Schedule | Slow and fast gas steps | Ticks per force interval | Paths per interval |
|---|---|---:|---:|
| B | H/2 and H/4 | 4 | 1 |
| D | H/4 and H/8 | 8 | 1 |
| C | H/4 and H/8 | 8 | 2 |

B and D select identical first velocities. D holds the path through
the midpoint. C opens a new path there. C and D commit the same counts
of cells and faces at the same physical times. The independent replay
computes the first plane velocity from the kicked gas and checks the
displacement. For the second path in C it uses the saved closing velocity.

## Results

Signed differences in the total energy change, in 10⁻⁹ code units.
D − B refines gas steps. C − D doubles the path update frequency
at fixed gas steps. Drift has constant speed 1/8, so C − D there
measures the effect of introducing another window boundary.

| Plane motion | Particles | D − B | C − D |
|---|---:|---:|---:|
| Drift | 8³ | +0.958 | +0.066 |
| Drift | 16³ | +0.958 | +0.066 |
| Gas advection | 8³ | +0.936 | +0.164 |
| Gas advection | 16³ | +0.937 | +0.180 |
| Gas advection and one Lloyd correction | 8³ | +0.929 | +46.057 |
| Gas advection and one Lloyd correction | 16³ | +0.930 | +50.355 |

Subtracting the advection-only C − D from the corrected C − D gives
+45.893 and +50.175 in those units. The corresponding interactions
for the gas work residual from particles are −1.854 and +2.450.
These differences include the subsequent response of gas and gravity
to changed trajectories. The gas self-gravity component of the
corrected C − D is +47.819 and +47.812. The result supports testing
mesh motion away from plane symmetry and refining force sampling
independently. It does not establish convergence or qualify collapse.

## Evidence and replay

The [input and job manifest](../../../../../../../../../../tests/reference/m4_face_work/b9922fcf18/checks.json)
records driver build 3000, 25 controls in jobs 5415–5419 and the
36 trajectories in jobs 5420–5455. The two independent runs for every
case produced identical histories and joint restart digests. Eight
previous histories were reused after checking every physical row.
The archive stores the ten new ones. Jobs 5456 and 5457 checked both
the fast archive review and full independent replay from a clean export.

All 72 force intervals passed conservation, transport, force and
entropy checks. The largest absolute replay discrepancy was 1.73e−13.
The largest swept-slab discrepancy was 1.24e−17. The cell least-squares,
face-mean and limited-face magnetic divergence diagnostics were at most
1.35e−16 for this longitudinal field.

Run from the repository root with Python 3.12. The full replay and
control suite use NumPy.

```sh
d=benchmarks/m4/adaptation/volume/work/flux/refine/fluid/cadence/motion
python3 -B "$d/check_paths.py"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
python3 -B "$d/test_paths.py" -v
python3 -B "$d/check_paths.py" --replay
```

For fresh trajectories, build the locked `cosmology` example
`adaptive-gravity` in release mode. Use `smooth` with a registered
method, gravity level 2 and four workers. For example, the D case with
Lloyd correction and 8³ particles is

```sh
cargo build --release --locked -p cosmology --example adaptive-gravity
target/release/examples/adaptive-gravity smooth fluid-spectral-g8p16-hold2 2 4
```

The [campaign runner](run.py) pins the original executable hash.
New builds need their own provenance. Keep the original manifest intact.
