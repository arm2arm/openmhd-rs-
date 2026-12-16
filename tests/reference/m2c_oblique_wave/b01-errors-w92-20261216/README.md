# Magnetic accuracy through wave window 92

The six 8³ runs reached **71.875% of one period**. The standing
wave's magnetic error was **68.84%** of its perturbation amplitude.
The travelling wave's error was **68.71%**. The initial error was
69.26% for both waves. Over the latest four windows the standing
error increased by about 0.0009 percentage points and the travelling
error by 0.073 percentage points.

![Magnetic error and three divergence estimators through window 92](physical.png)

| Wave | Initial | T/4 | T/2 | 88T/128 | 92T/128 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Standing | 69.257% | 68.932% | 68.849% | 68.841% | 68.842% |
| Travelling | 69.257% | 68.855% | 68.419% | 68.639% | 68.712% |

## Interpretation

The [measurement plan](../../../../benchmarks/m2/alfven/ERROR_HISTORY.md)
specifies periodic ideal MHD in a unit cube, γ = 5/3, unit permeability
and binary64 arithmetic. Each value takes the largest error in three
frames. The error is the volume mean of the norm of the difference
between the numerical magnetic field and its analytical average on
each actual Voronoi cell, divided by the perturbation amplitude 0.1.
Changing the velocity frame changed this ratio by at most 3.34 × 10⁻¹⁶.
The large initial spatial error remains in all three frames.

The volume-weighted RMS divergence decreased on all three operators
since [W88](../b01-errors-w88-20261216/README.md), even as the travelling
wave error increased. These endpoint values use field per box length.

| Wave | Cell least squares | Arithmetic face | Limited face |
| --- | ---: | ---: | ---: |
| Standing | 1.0866 × 10⁻⁴ | 1.0504 × 10⁻⁴ | 3.8962 × 10⁻⁴ |
| Travelling | 1.3004 × 10⁻³ | 1.3315 × 10⁻³ | 1.6188 × 10⁻³ |

Across all six histories the maximum normalized gas budget error was
below 1.12 × 10⁻¹⁵. The smallest density exceeded 0.9898 and the smallest
pressure exceeded 0.09818. The [gauge and mean checks](../b01-gauge-w92-20261216/README.md)
use the same 141,830 intervals. C02 still requires a complete period
and independent convergence measurements.

## Reproduction

On 16 December 2026 UTC, nnewl2 job 5637 checked the input histories
and corruption tests at `ef41cebc93`. Jobs 5638–5643 independently
read each trajectory on one core with 2 GiB. Job 5644 reconciled
[all 552 reviews](verification.json) under two Python versions.
Job 5645 stopped at an obsolete plotting list. Jobs 5646 and 5649
checked the 528 earlier reviews, rejected five unregistered endpoint
values and reproduced the W52, W84 and W88 plots byte for byte.
Job 5649 used `6e201941f2` to separate the travelling-wave label
from the curve. The SHA-256 of `physical.png` is
`e33d4bec296b9368063569dc1e420f0b0a82cf1861082d0a035efe06c6ea927f`.

```sh
d=benchmarks/m2/alfven
b=tests/reference/m2c_oblique_wave/b01-errors-w92-20261216
python3.12 -B "$d/test_wave_errors.py" -v
python3.12 -B "$d/wave_errors.py" "$b" --through 92
python3.12 -B "$d/plot_wave_errors.py" physical.png --folder "$b"
```

To collect the original measurements on the cluster, follow the
[raw review procedure](../b01-errors-w52-20261215/README.md#reproduce-the-reduction)
in a fresh directory with `--through 92` on each collection and record
command.
