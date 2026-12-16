# Physical accuracy through wave window 84

16 December 2026 UTC · [Measurement plan](../../../../benchmarks/m2/alfven/ERROR_HISTORY.md) · [Results and hashes](verification.json) · [Gauge and boost evidence](../b01-gauge-w84-20261216/README.md)

**The coarse 8³ runs start with a magnetic error of 69.26% of the
perturbation amplitude.** The standing wave changes by less than
half a percentage point by window 84. The travelling error decreases
through half a period and then increases. The maximum difference
between any boosted result and its rest frame remains below 3.34e−16
in the dimensionless error ratio. Frame agreement alone gives very
little information about the accuracy of this initial field.

![Field error and three independent divergence estimates through window 84](physical.png)

| Wave | Initial | T/4 | T/2 | 84T/128 |
| --- | ---: | ---: | ---: | ---: |
| Standing | 69.257% | 68.932% | 68.849% | 68.841% |
| Travelling | 69.257% | 68.855% | 68.419% | 68.573% |

The error is the volume mean of the norm of the deviation from the
analytic magnetic field averaged over each actual Voronoi cell,
divided by the transverse amplitude 0.1. The periodic unit box uses
ideal MHD, γ = 5/3, unit permeability and binary64 arithmetic. The
plot takes the largest value in the three frames at each time. The
volume-weighted RMS divergence diagnostics use cell least squares,
arithmetic faces and limited faces in field per box length. They read
the original measurements. A spatial convergence test needs several
resolutions, and the full-period C02 requirement remains open.

The six trajectories cover 129,512 accepted intervals. The maximum
scaled imbalance of the five gas integrals was below 1.12e−15, and
the normalized mean-field drift was below 1.66e−16. Across all
reviewed endpoints the density exceeded 0.989 and pressure exceeded
0.098. These bounds describe this particular 8³ fixture.

## Reproduce the reduction

On nnewl2 the preflight at `f3cf43ac77` (job 5365)
verified the signed W84 trajectory and five tests. Jobs 5366–5371
read the original physical reviews independently. Job 5372 joined
all 504 reviews with two Python versions. The 312 existing
[W52 records](../b01-errors-w52-20261215/README.md) match exactly.
Job 5373 verified both histories and rendered the first plot.
The travelling label overlapped its curve. Job 5375 at
`55b9900742` repeated both checks and rendered the figure above with
repositioned labels. It reproduced the archived W52 figure byte for
byte. The W84 figure has SHA-256
`29400ae689954954049d95560b2d632d3af4d0e0bfae09836879a5f1c4bf67c0`.

```sh
d=benchmarks/m2/alfven
b=tests/reference/m2c_oblique_wave/b01-errors-w84-20261216
python3.12 -B "$d/test_wave_errors.py" -v
python3.12 -B "$d/wave_errors.py"
python3.12 -B "$d/wave_errors.py" "$b" --through 84
python3.12 -B "$d/plot_wave_errors.py" physical.png --folder "$b"
```

For raw recollection follow the [W52 procedure](../b01-errors-w52-20261215/README.md#reproduce-the-reduction)
in a fresh directory with `--through 84` on each collection and
record command. CI verifies the compact histories against the signed
trajectories. The large raw inputs stay on the cluster.
