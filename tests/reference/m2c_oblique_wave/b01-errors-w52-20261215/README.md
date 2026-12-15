# Physical accuracy through wave window 52

15 December 2026 UTC · [Measurement plan](../../../../benchmarks/m2/alfven/ERROR_HISTORY.md) · [Results and hashes](verification.json) · [Gauge and boost evidence](../b01-gauge-w52-20261215/README.md)

**The 8³ trajectories begin with a magnetic error of 69.26% of
the transverse amplitude.** The error is present before the first
evolution step. It changes by less than one percentage point over
the measured interval. These are coarse B01 frame checks. They do
not establish the full-period C02 convergence requirement.

![Magnetic error and divergence at the original 53 times](physical.png)

| Wave | Initial error | At T/4 | At 52T/128 | Largest difference from rest across boosts |
| --- | ---: | ---: | ---: | ---: |
| Standing | 69.257% | 68.932% | 68.867% | 2.23e−16 |
| Travelling | 69.257% | 68.855% | 68.503% | 3.34e−16 |

The percentages use the volume-weighted mean norm of the magnetic
error divided by the perturbation amplitude 0.1. The last column
bounds the difference in that dimensionless ratio, before conversion
to percent. Each physical review uses analytic **cell averages** on
the actual Voronoi polyhedra. Neither the size of the imposed guide
field nor the small difference between boosted trajectories measures
the error in the transported perturbation.

The six original runs span 80,210 accepted intervals in the periodic
unit cube with γ = 5/3. At the checked endpoints the maximum scaled
gas imbalance was below 8.89e−16 and the normalized mean field drift
was below 1.66e−16. The reported RMS values use the exported cell
least-squares, arithmetic-face and limited-face divergence diagnostics
with volume weights. Their time histories alone give no spatial order.

## Reproduce the reduction

The first five completed collections at `3fe6a7a416` left the high-boost
standing history open because its W32 physical review had been recovered
separately. The corrected locator verifies the exact digest of that
recovered review for native job 1483. On `59715c0dbade804c32ada06983f202483fb9d62e`,
nnewl2 job 3958 passed five controls. Jobs 3959–3964 read all 312
original reports. Job 3965 repeated the reduction on both Python
interpreters. The plotted values use those same bytes. Job 3968
verified the histories and rendered the figure with Matplotlib.

```sh
d=benchmarks/m2/alfven
python3.12 -B "$d/test_wave_errors.py" -v
python3.12 -B "$d/wave_errors.py"
python3.12 -B "$d/plot_wave_errors.py" physical.png
```

To collect again from the original reports, create a fresh output
directory. Run `wave_errors.py "$out" --collect "$label" --root "$root"
--inventory "$index"` separately for the six labels. The location
index for W1–36 follows the [early history format](../../../../benchmarks/m2/alfven/cleaning/EARLY.md).
Then run `wave_errors.py "$out" --record`. The compact check validates
the archived measurements and pins. It does not repeat the underlying
polyhedral integrations.
