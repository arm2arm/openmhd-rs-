# Moving-face induction and electromotive contributions

15 December 2026 UTC · [Protocol](../../../../benchmarks/m2/alfven/cleaning/FLUX.md) · [Results and hashes](verification.json)

**All six trajectories passed in window 40.** The independent calculation
covered 9,584,748 face evaluations in 3,080 stages on deforming periodic
8³ meshes. This count includes recurring faces at different times.
All 233,868 evaluations below the limiter resolution threshold used
the two original cell states. They still contributed flux.

| Maximum absolute component error, rounded up | Observed | Limit |
| --- | ---: | ---: |
| Electromotive source | 2.242e−14 | 2e−12 |
| Physical induction rate | 3.438e−13 | 2e−11 |
| Integrated induction flux imbalance | 1.502e−16 | 2e−12 |

The last comparison measures cancellation in the independent
equal-and-opposite flux assembly before the moving-volume term.
The original solver was checked against the first two quantities.

| Wave | Boost index | Face evaluations | Induction error, rounded up | Job |
| --- | ---: | ---: | ---: | ---: |
| Standing | 0 | 1,592,886 | 1.899e−14 | 3312 |
| Standing | 1 | 1,596,344 | 3.417e−14 | 3308 |
| Standing | 2 | 1,603,144 | 2.941e−13 | 3310 |
| Travelling | 0 | 1,592,886 | 8.480e−15 | 3313 |
| Travelling | 1 | 1,596,344 | 2.823e−14 | 3309 |
| Travelling | 2 | 1,603,144 | 3.438e−13 | 3311 |

The input consists of the same 1,540 intervals and predictor states as
the [screened equation audit](../b01-screen-w40-20261215/README.md).
The unit cube is periodic, γ = 5/3 and permeability is one in code units.
The three velocity boosts are (0, 0, 0), (2, −1, 0.5) and (10, 7, −3).
The independent Python calculation uses binary64, primitive gradients
from affine SVD and 3D tangential projections for the pressure-blended
HLLD solution. The two signal bounds straddled zero on every measured
face. All intermediate states used by this check were admissible.

All four controls exceeded the registered limits in **every stage**.
Dropping normal completion changed the electromotive source by up to
0.02409, omitting the auxiliary velocity by 8.8253, and using pure
HLL by 0.000414. Holding cell volume fixed changed the induction rate
by up to 0.000343. These checks cover smooth W40 inputs only.
The [moving curl derivative](../b01-moving-w40-20261215/README.md)
passed a separate check on the same streams. Degenerate or one-sided
fans, shocks and full-period convergence require separate tests.

## Recheck

Use Python 3.10+ and its standard library from the repository root.

```sh
d=benchmarks/m2/alfven/cleaning
python3 -B "$d/test_flux_archive.py" -v
python3 -B "$d/flux_archive.py"
```

With NumPy, `python3 -B "$d/test_physical_flux.py" -v` checks a uniform
boosted state, a rotational wave, face reversal, input rejection and
moving-volume corrections. Job 3301 ran these controls and verified
the preceding archives. Jobs 3302–3307 read one interval each.
Revision `842b89976535f2719bdce19e7dc2d849900ca472` ran the six full
comparisons using `read_screen.py --flux` with the original screen
streams and job receipts. Jobs 3314 and 3315 tested and collected the
records. The portable check binds every pair of stage residuals to
the saved physical sources, trajectory hashes, ticks and
[shared-face counts](../b01-donor-w40-20261215/README.md).
The raw streams are retained on the cluster.
