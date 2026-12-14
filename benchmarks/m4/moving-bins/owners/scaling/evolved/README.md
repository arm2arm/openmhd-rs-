# Magnetic error on moving cells with individual gas clocks

14 December 2026 UTC · [Protocol](PLAN.md) · [Initial field](../initial/README.md) · [Geometric stop](ROUNDOFF.md)

## Corrected release

The original 32³ run stopped at the fifth tick. The corrected
[periodic product builder](../../../../../../crates/moving-mesh/src/three_d/oracle/product.rs)
multiplies three exact dyadic spans and rounds the volume once.
On the original two endpoints the relative geometric defect fell from
1.139e−12 to 1.531e−14. Both Euler and Heun sweeps satisfied the
unchanged 1e−12 limit. Every face still uses the shared graph correction.

**All ten registered short runs passed on one executable.** At
`792f1e28e6`, REANA passed 943 workspace tests with 10 ignored,
141 mesh tests, two release-example tests, seven Python controls,
formatting and strict Clippy. Slurm jobs 2392 and 2393 could not load
the REANA binary because the host lacked GLIBC_2.35. Neither emitted a
tick. The [receipts](../../../../../../tests/reference/m3_moving_owners/792f1e28e6/checks.json)
preserve both startup failures. The same binary ran all trajectories
on REANA. Measurements below use the rest frame at t = 1/512.

![Measured and analytic volume averages and discrete divergence on four moving grids](wave.png)

| Grid | Field RMS, 16 ticks | Field RMS, 32 ticks | RMS change between steps | Limited divergence discrepancy, 16 ticks |
| --- | ---: | ---: | ---: | ---: |
| 8³ | 0.0167408355 | 0.0167408338 | 2.40e−8 | 0.279328 |
| 16³ | 0.00204119030 | 0.00204119047 | 4.58e−8 | 0.0479232 |
| 24³ | 0.000505939045 | 0.000505940084 | 5.56e−8 | 0.0118671 |
| 32³ | 0.000177610577 | 0.000177611786 | 5.43e−8 | 0.00408269 |

The field error relative to the analytic means falls at each finer
grid size. Halving the step slightly increases that error at all but
8³. The limited divergence of the numerical field rises from 8³ to
16³ even though its discrepancy from the analytic divergence falls
on every refinement. The field values at initialization already
include a projection. The short comparison includes its contribution.

Slurm job 2420 used four independent workers and replayed all 18
completed runs and five snapshots per run. It passed seven archive,
five operator and two paired controls. Across the ten corrected runs
the maximum relative geometric error was 6.24e−14, maximum projection
residual 1.00e−11 and maximum absolute budget discrepancy 3.64e−13.
Across the eight common runs, the largest component change between
releases was 3.18e−13. The largest corrected discrepancy after undoing
the frame change was 4.00e−15. Both comparisons use all five times.
See the [comparison arrays](../../../../../../tests/reference/m3_moving_owners/792f1e28e6/pairs.json)
and [replay hashes](../../../../../../tests/reference/m3_moving_owners/792f1e28e6/review.json).

## Original release

On REANA, `c7d1683030` completed all eight 8³–24³ cases with their
per-run checks. The 32³ four-window case stopped at the start of
its second window. Its half-step case stayed withheld. The
[original records](../../../../../../tests/reference/m3_moving_owners/c7d1683030)
retain that stop. The workspace passed 940 tests with 10 ignored,
the release example passed two tests and the independent Python
preflight passed five.

At t = 1/512 the field error fell as the mesh was refined. The
volume-weighted RMS of the limited divergence first rose, then fell.
Applying the same face operator to the analytical cell means helps
interpret the measurements. The last column is the RMS of the
**pointwise difference** of the two arrays. Each row uses four windows
in the rest frame, 16 ticks and the same projected initialization.

| Grid | RMS field error | Limited divergence of numerical field | Limited divergence of analytic means | RMS divergence difference |
| --- | ---: | ---: | ---: | ---: |
| 8³ | 0.0167408 | 0.0875194 | 0.242434 | 0.279328 |
| 16³ | 0.00204119 | 0.140690 | 0.133871 | 0.0479232 |
| 24³ | 0.000505939 | 0.112666 | 0.110279 | 0.0118671 |

On 8³ the small measured divergence coexists with the largest field
error and the largest discrepancy from the analytic divergence.
The two finer grids have much smaller discrepancies. Halving the
step gave field errors of 0.0167408338, 0.00204119047 and
0.000505940084 respectively. Only the coarsest decreased. These
short runs cover about 0.73% of one period with fixed face incidence.
They do not establish full-period accuracy or qualify changes of
topology.

## Reproduction

The [native driver](../../../../../../crates/mhd-vector-pot/examples/moving-wave-evolved.rs)
writes five synchronized snapshots. Each row has 26 little-endian
binary64 values in this order.

* Cell index, generator coordinates, centroid coordinates and volume.
* Mass, three momentum components, total energy and pressure.
* Three magnetic components, then the three analytic volume means.
* Divergence from the linear fit, arithmetic face average and limited
  face interpolation, first for the numerical field, then for the
  analytic field.

The [checks](../../../../../../tests/reference/m3_moving_owners/c7d1683030/checks.json)
identify the source, stripped executable, build commands, scripts,
settings and job outputs. The compressed reports contain tick traces,
wall times and statistics for every synchronized state. The per-grid
XZ files concatenate the native runs in the listed order and group
corresponding byte positions across the 208-byte rows. The [reader](archive.py)
restores their original order and verifies each native digest before
numerical replay. The original runner is available at `e53f7734`.

Run from the repository root with Python 3.11. The native replay also
uses NumPy (1.26.4 in the original runs). Limit BLAS threads to one
when comparing grids in parallel.

```sh
d=benchmarks/m4/moving-bins/owners/scaling/evolved
python3 -B "$d/test_archive.py" -v
python3 -B "$d/archive.py"
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 -B "$d/archive.py" --replay
python3 -B "$d/plot.py" wave.png
```

[Independent reconstruction](replay.py) repeats the clock checks,
integrates exact rectangular means and recomputes all six divergence
arrays. The [paired comparison](pair.py) subtracts the translation
and transforms momentum and total energy back to the rest frame
for every snapshot. Use `--original-only` for the first campaign or
`--grid 32` to restrict the native reads. The full replay ran under
Python 3.12.16 with NumPy 2.5.5. Only plotting needs Matplotlib.
