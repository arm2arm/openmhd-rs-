# Moving-wave accuracy at 81.25% of a period

20 December 2026 UTC · [W96](../b01-errors-w96-20261220/README.md) · [Results and hashes](verification.json) · [Gauge and mean](../b01-gauge-w104-20261220/README.md)

All 576 earlier physical records matched. The next 48 records
bring coverage to 624 endpoints and 160,296 accepted intervals.
The field starts with an error of **69.257% of the perturbation
amplitude**. Both errors rose between W96 and W104, even as all
three divergence estimates fell. The maximum difference between
the boosted and rest-frame magnetic error ratios stayed below
3.34e−16. The maximum normalized gas budget error was below 1.12e−15.

![Magnetic field error and independent divergence through window 104](physical.png)

| Wave | W96 | W100 | W104 | Cell least squares | Arithmetic face | Limited face |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Standing | 68.843% | 68.845% | 68.847% | 8.23713e−5 | 8.01033e−5 | 2.90875e−4 |
| Travelling | 68.789% | 68.867% | 68.943% | 1.25133e−3 | 1.28625e−3 | 1.54493e−3 |

Values are maxima over the three frames for each quantity. Each
percentage is the volume-weighted vector L1 error relative to
the analytical moving-cell average, divided by amplitude 0.1.
The final three columns report raw volume-weighted RMS divergence
at W104 in field per box length. See the [registered definitions](../../../../benchmarks/m2/alfven/ERROR_HISTORY.md)
for this periodic binary64 ideal-MHD test on 8³ cells with γ = 5/3.
These coarse results do not establish spatial convergence.

## Reproduction

At source `2c123497`, Slurm 7449 checked the gauge history and
34 regression tests. Jobs 7450–7455 extracted the six frame histories.
Job 7456 checked them on two Python interpreters and compared each
W1–96 prefix with its archive. At `cddd1924`, job 7459 repeated the
comparison and reproduced both the W52 and W96 figures byte for byte.
The W104 figure has SHA-256 `5571adbe0ae9576c287f3343a2efa77c6b8483a19d61786a7b25dc3769eb0752`.

```sh
d=benchmarks/m2/alfven
b=tests/reference/m2c_oblique_wave/b01-errors-w104-20261220
python3 -B "$d/test_wave_errors.py" -v
python3 -B "$d/wave_errors.py" "$b" --through 104
python3 -B "$d/plot_wave_errors.py" physical.png --folder "$b"
```
