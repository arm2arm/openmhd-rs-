# B01 direct magnetic reconstruction in window 40

15 December 2026 UTC · [Registered method](../../../../benchmarks/m2/alfven/cleaning/DIRECT.md) · [Measured values and file hashes](verification.json)

For both waves and three boosts, the independently reconstructed
predictor and accepted magnetic state passed every registered bound.
There were 1,540 intervals, 3,080 Heun stages, 1,576,960 cell-stage
evaluations and 9,584,748 face evaluations. All used the periodic
8³ catalogue with γ = 5/3, code units, unit permeability and binary64.

| Largest absolute component discrepancy | Predictor | Accepted | Limit |
| --- | ---: | ---: | ---: |
| Vector potential | 1.735e−18 | 1.735e−18 | 2e−13 |
| Cleaning scalar | 4.765e−22 | 3.309e−22 | 2e−13 |
| Magnetic field | 2.221e−16 | 2.221e−16 | 2e−12 |

The values are upper bounds rounded outwards. The largest relative
residual of the direct solve was below 2.602e−15 against 2e−11.
The smallest right-hand side norm exceeded 1.38e−12. Every stage
required a solve. Omitting both screened contributions changed the
accepted potential by at least 1.9206e−11 in every interval. Counting
the second contribution twice changed it by at least 9.603e−12.
All 1,540 intervals detected each fault at the registered threshold.

## Scope and reproducibility

Each interval starts from the original gas integrals, potential,
cleaning scalar, auxiliary origin and mesh. The calculation uses
the predicted **gas** integrals and the supplied moving mesh at the
second stage. It reconstructs the magnetic predictor, including
the scalar, and solves two full 1,536 × 1,536 systems independently
of the native iterative projections. Recorded rates and increments
do not enter these solves. The next interval starts again from the
recorded state. This isolates stage errors. It cannot measure long-term
error growth, validate the gas predictor independently or qualify the
other windows.

nnewl2 ran the controls in 3812, first pairs in 3813–3818, full
histories in 3821–3826, archive controls in 3827 and the joined
review in 3828. The calculation used commit `c99c47c04219c67c096dacb582de6c9e52a76c76`
and the reviewer used `3cc94bbc3b1d3308c7589d5252fa75187d01424b`.
The reviewer compares the clocks, face inventories and source hashes
with the [independent geometric derivative](../b01-moving-w40-20261215/README.md).
The committed files contain per-interval residuals and controls.
The large native streams are external.

From the repository root, the archive review requires only Python 3.10+.

```sh
d=benchmarks/m2/alfven/cleaning
python3 -B "$d/test_direct_archive.py" -v
python3 -B "$d/direct_archive.py"
```

With the original recorder directory and NumPy and SciPy installed,
use one BLAS thread and repeat for each label in the decision.
The first command below tests the reconstruction. The second runs
the first interval. The last reads the complete window.

```sh
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B "$d/test_direct.py" -v
python3 -B "$d/read_direct.py" "$directory" "$label"
python3 -B "$d/read_direct.py" "$directory" "$label" --output "$output"
```
