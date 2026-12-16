# Magnetic accuracy through wave window 88

The 8³ trajectories reached **68.75% of one period**. At the last
endpoint, the standing wave's magnetic error was **68.84%** of its
perturbation amplitude and the travelling wave's was **68.64%**.
The field started with a 69.26% error. The latest four windows
changed the standing error by less than 0.001 percentage points
and raised the travelling error by 0.066 percentage points.

![Magnetic error and three divergence estimators through window 88](physical.png)

| Wave | Initial | T/4 | T/2 | 84T/128 | 88T/128 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Standing | 69.257% | 68.932% | 68.849% | 68.841% | 68.841% |
| Travelling | 69.257% | 68.855% | 68.419% | 68.573% | 68.639% |

## Interpretation

The [measurement plan](../../../../benchmarks/m2/alfven/ERROR_HISTORY.md)
specifies periodic ideal MHD in a unit cube, γ = 5/3, unit permeability
and binary64 arithmetic. Each value takes the largest error in three
frames. The error is the volume mean of the norm of the difference
between the numerical magnetic field and its analytical average on
each actual Voronoi cell, divided by the perturbation amplitude 0.1.
Changing the velocity frame changed this ratio by at most 3.34 × 10⁻¹⁶.
The large initial spatial error remains in all three frames.

The following volume-weighted RMS divergence measurements use field per
box length. They summarize the three exported operators at window 88.

| Wave | Cell least squares | Arithmetic face | Limited face |
| --- | ---: | ---: | ---: |
| Standing | 1.1900 × 10⁻⁴ | 1.1500 × 10⁻⁴ | 4.2320 × 10⁻⁴ |
| Travelling | 1.3168 × 10⁻³ | 1.3466 × 10⁻³ | 1.6462 × 10⁻³ |

Across all six histories the maximum normalized gas budget error was
below 1.12 × 10⁻¹⁵. The smallest density exceeded 0.9898 and the smallest
pressure exceeded 0.09818. The [gauge and mean checks](../b01-gauge-w88-20261216/README.md)
use the same 135,668 intervals. Physical accuracy still needs a
full-period refinement ladder. The partial coarse run does not
determine the C02 result.

## Reproduction

On 16 December 2026 UTC, nnewl2 job 5580 checked the input histories
and corruption tests at `52085c4422`. Jobs 5581–5586 independently
read each trajectory on one core with 2 GiB. Job 5587 reconciled
[all 528 reviews](verification.json) under two Python versions.
Job 5588 checked the 504 [prior reviews](../b01-errors-w84-20261216/README.md)
and reproduced both earlier figures byte for byte. It also rendered
this plot. The SHA-256 of `physical.png` is
`1d71063f5043f9ddbfaf9b5efcd7e19d1d2a05298415e516105ab1e0a1fe71da`.

```sh
d=benchmarks/m2/alfven
b=tests/reference/m2c_oblique_wave/b01-errors-w88-20261216
python3.12 -B "$d/test_wave_errors.py" -v
python3.12 -B "$d/wave_errors.py" "$b" --through 88
python3.12 -B "$d/plot_wave_errors.py" physical.png --folder "$b"
```

To collect the original measurements on the cluster, follow the
[raw review procedure](../b01-errors-w52-20261215/README.md#reproduce-the-reduction)
in a fresh directory with `--through 88` on each collection and record
command.
