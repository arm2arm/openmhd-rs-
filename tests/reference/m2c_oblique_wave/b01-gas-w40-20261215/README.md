# Coupled gas and magnetic reconstruction in window 40

15 December 2026 UTC · [Registered calculation](../../../../benchmarks/m2/alfven/cleaning/GAS.md) · [Decision and frame maxima](verification.json)

The calculation recovered **both stages of all 1,540 intervals** in
the six periodic 8³ trajectories. It used the five opening gas
integrals, A, φ, the auxiliary origin and the two meshes. It read
the native prediction only after computing the provisional and
corrected states. The [earlier direct comparison](../b01-direct-w40-20261215/README.md)
supplied the predicted gas. Both comparisons reset to the original
state and origin at the beginning of each interval. They establish
one-step consistency. Global accuracy and convergence remain open.

| Maximum component difference, rounded up | Predictor | Corrector | Absolute limit |
| --- | ---: | ---: | ---: |
| Mass | 6.60e−17 | 6.60e−17 | 5e−14 |
| Momentum | 6.81e−16 | 6.77e−16 | 5e−14 |
| Total energy | 5.56e−15 | 5.56e−15 | 5e−14 |
| Potential | 1.74e−18 | 1.74e−18 | 2e−13 |
| Cleaning scalar | 4.77e−22 | 3.31e−22 | 2e−13 |
| Magnetic field | 2.23e−16 | 2.23e−16 | 2e−12 |

The physical review includes 1,576,960 cell stages and 9,584,748
oriented face evaluations. Using an independent zero-mean solve for
the volume correction gave relative closure below 6.60e−17. The
absolute imbalance in any periodic gas exchange stayed below 1.31e−19.
The largest relative screened residual was below 2.56e−15.

## What the controls could detect

Pure HLL in place of the pressure blend exceeded the gas threshold
in every predictor and corrector. Omitting or doubling the last
magnetic correction exceeded the potential threshold in all intervals.
Omitting the geometric correction was distinguishable in **512 of
1,540 predictors and zero correctors**. The highest such corrector
difference was 5.524e−15. These short intervals alone cannot establish
the need for the correction. The separate prescribed-volume test on a
uniform flow detects the omission at both stages.

## Provenance and reproduction

On nnewl2 the first uniform-flow preflight, job 3868 on `874aeb62`,
stopped before the wave jobs. Subtracting separately rounded normal
speeds in the analytic reference produced an energy flux discrepancy
of 6.573e−14 above 4e−14. Job 3875 passed 40 controls using the exact
rational reference on the same binary64 inputs. No tolerance changed.
Jobs 3876–3881 passed the first intervals and jobs 3882–3887 ran the
full histories at `cc563a8bd3321bca079a712285e1a00f651878bb`.
The separate verifier at `8a721ae52acbc60a82942124e332d85e7cd91b2d`
passed its preflight and checked the six original clocks and packet
digests in jobs 3888 and 3889.

Check the compact evidence without the native recordings.

```sh
d=benchmarks/m2/alfven/cleaning
python3.12 -B "$d/test_gas_archive.py" -v
python3.12 -B "$d/gas_archive.py"
```

With the same W40 recording directory per frame, NumPy and SciPy,
run the following once for each label in the decision. Supply a
fresh output path ending in `.json.gz`.

```sh
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python3.12 -B "$d/test_gas_replay.py" -v
python3.12 -B "$d/read_direct.py" --gas "$directory" "$label"
python3.12 -B "$d/read_direct.py" --gas "$directory" "$label" --output "$output"
```
