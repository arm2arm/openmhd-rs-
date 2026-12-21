# Moving-wave accuracy at 84.375% of a period

20 December 2026 UTC · [W104](../b01-errors-w104-20261220/README.md) · [Results and hashes](verification.json) · [Gauge and mean](../b01-gauge-w108-20261220/README.md)

The six 8³ trajectories reached W108 with **68.849% standing and
69.014% travelling magnetic error**. The initial error was 69.257%
of the perturbation amplitude. From W104 to W108 the error rose at
each successive endpoint on both waves while all three divergence
measures fell. The maximum absolute difference in the error ratio
between either boost and its rest frame was below 3.34e−16.
The maximum normalized gas budget error was below 1.12e−15.
The minimum density was 0.98888 and the minimum pressure was 0.09818.
Twenty windows per frame remain. Spatial convergence is still open.

![Magnetic field error and three independent divergence histories through window 108](physical.png)

| Wave | W104 | W108 | Cell least squares | Arithmetic face | Limited face |
| --- | ---: | ---: | ---: | ---: | ---: |
| Standing | 68.847% | 68.849% | 7.49044e−5 | 7.30849e−5 | 2.58873e−4 |
| Travelling | 68.943% | 69.014% | 1.23508e−3 | 1.27136e−3 | 1.51973e−3 |

Each entry is the maximum over three frames. The percentages compare
the magnetic field with the analytic average on each moving polyhedron
using the volume-weighted vector L1 error divided by 0.1. The last three
columns give raw volume-weighted RMS divergence at W108 in field per
box length. The [registered definitions](../../../../benchmarks/m2/alfven/ERROR_HISTORY.md)
apply to this binary64 periodic ideal-MHD test with γ = 5/3.

## Replay

At `dcd1c7f8` Slurm job 7543 passed 36 tests and replayed all earlier
physical archives. Array 7544 extracted 648 hash-matched reviews covering
166,462 accepted intervals. Job 7545 verified the full history on Python
3.12.16 and 3.9.25. It reproduced the W104 figure byte for byte.
The W108 figure has SHA-256 `ef084a17ca89b2ef56a7c2cddcda85ac252a050bf3f9a3ebe36f30953542313a`.

```sh
d=benchmarks/m2/alfven
b=tests/reference/m2c_oblique_wave/b01-errors-w108-20261220
python3 -B "$d/test_wave_errors.py" -v
python3 -B "$d/wave_errors.py" "$b" --through 108 --check-prefixes
python3 -B "$d/plot_wave_errors.py" physical.png --folder "$b"
```

The prefix check replays the gauge from time zero, validates each
summary and compressed file digest, and compares each W52, W84, W88,
W92, W96 and W104 decompressed JSON history byte for byte with the
corresponding part of the new history. All 624 earlier reviews matched.
The [interrupted W95 attempt](../b01-gauge-w96-20261220/README.md#restart-after-w94)
remains excluded.

## Elapsed time

On the committed archive at `38578f12`, Slurm job 7556 passed all 36
tests, checked the seven histories on both interpreters and reproduced
the W108 plot byte for byte. Job 7555 measured elapsed time on one CPU
with 2 GiB and Python 3.12.16. It ran one process per history in order
W52, W84, W88, W96, W104, W92, W108, then one `--check-prefixes` process.
The seven separate checks took 67.65 s in total. The combined check
took 14.36 s, including the additional byte comparisons. This single
measurement includes process startup and excludes tests and plotting.
