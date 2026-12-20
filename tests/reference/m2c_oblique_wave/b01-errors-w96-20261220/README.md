# Field accuracy at 75% of the moving-wave period

20 December 2026 UTC · [W92](../b01-errors-w92-20261216/README.md) · [Measured endpoints](verification.json) · [Gauge and mean](../b01-gauge-w96-20261220/README.md)

The magnetic error was **68.843%** of the perturbation amplitude for
the standing wave and **68.789%** for the travelling wave. The error
already measured **69.257%** at initialization on these irregular 8³
meshes. All 552 previously recorded endpoints matched exactly. The
24 additional reviews include both waves and three velocity frames.

![Field error and three divergence estimators through window 96](physical.png)

| Wave | Initial | T/4 | T/2 | 92T/128 | 3T/4 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Standing | 69.257% | 68.932% | 68.849% | 68.842% | 68.843% |
| Travelling | 69.257% | 68.855% | 68.419% | 68.712% | 68.789% |

## Interpretation

The [measurement plan](../../../../benchmarks/m2/alfven/ERROR_HISTORY.md)
specifies periodic ideal MHD in a unit cube, γ = 5/3, unit permeability
and binary64 arithmetic. Compare the magnetic field with the analytical
average on each actual moving cell. Average the norm of the error by
volume and divide by the wave amplitude 0.1. Each table reports the
largest value over three frames. The magnetic ratios in the boosted
frames differed from the rest frame by at most 3.34e−16.

All three volume-weighted RMS divergence estimates decreased from
W92 to W96 even as the magnetic errors increased. Values below are
in field per box length at W96.

| Wave | Cell least squares | Arithmetic face | Limited face |
| --- | ---: | ---: | ---: |
| Standing | 9.92411e−5 | 9.60530e−5 | 3.56451e−4 |
| Travelling | 1.28402e−3 | 1.31632e−3 | 1.59367e−3 |

Agreement across frames and the successful checkpoint recovery
establish reproducibility on this trajectory. Spatial accuracy and
full-period convergence remain open. The next comparison needs to
separate the large initial reconstruction error from the subsequent
evolution on the same cells.

## Replay

From the repository root run

```sh
d=benchmarks/m2/alfven
b=tests/reference/m2c_oblique_wave/b01-errors-w96-20261220
python3 -B "$d/test_wave_errors.py" -v
python3 -B "$d/wave_errors.py" "$b" --through 96
python3 -B "$d/plot_wave_errors.py" physical.png --folder "$b"
```

Job 6696 checked the new recovery boundary and the gauge extension.
Jobs 6697–6702 extracted the six histories using `c7b3892ced`.
Job 6703 checked the combined records on two Python interpreters.
Jobs 6714 and 6763 compared the complete W92 prefix and reproduced
the W52 and W92 plots. The final W96 plot uses `2b2db3bd28` to place
the two percentages beside their respective endpoints.
The W96 PNG SHA-256 is
`f92ad2cbf621dec0053b48ade48d50beeb40a914d7e9ee5d4b8537572ab7594f`.
