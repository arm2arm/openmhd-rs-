# Instantaneous change of the curl on moving cells

15 December 2026 UTC · [Registered method](../../../../benchmarks/m2/alfven/cleaning/MOVING_CURL.md) · [Measurements](verification.json)

All 3,080 stages on six window 40 trajectories passed. We held the
potential samples fixed while differentiating the operator on the
moving mesh. The largest absolute difference from the solver was
**1.182e−16** or less. This checks the geometric part of the magnetic
rate, which enters the [screened equation](../b01-screen-w40-20261215/README.md)
alongside the [physical induction rate](../b01-flux-w40-20261215/README.md).

| Check | Maximum, rounded up | Limit |
| --- | ---: | ---: |
| Magnetic field including the guide field | 2.221e−16 | 2e−12 |
| Geometric curl derivative | 1.182e−16 | 2e−12 |
| Derivative of area-vector closure per unit volume | 9.104e−15 | 2e−12 |
| Derivative of the integrated periodic curl | 3.434e−20 | 2e−12 |
| Edge endpoint distance to supporting plane | 7.800e−15 | 2e−13 |

Both stages of 1,540 intervals in [39 T/128, 40 T/128] used the same
8³ periodic unit cube, T = 1/√14, γ = 5/3, unit permeability, code
units and binary64 arithmetic. The trajectories have boosts (0, 0, 0),
(2, −1, 0.5) and (10, 7, −3) in that order. The independent calculation
differentiates the fitted quadratic using SVD and computes the change
of the face moments by surface transport and boundary quadrature.

| Wave | Boost index | Stages | Edge evaluations | Maximum rate discrepancy | Job |
| --- | ---: | ---: | ---: | ---: | ---: |
| Standing | 0 | 514 | 7,722,336 | 2.19280e−17 | 3346 |
| Standing | 1 | 512 | 7,781,348 | 1.97325e−17 | 3342 |
| Standing | 2 | 514 | 7,815,264 | 3.31766e−17 | 3344 |
| Travelling | 0 | 514 | 7,722,336 | 7.17742e−17 | 3347 |
| Travelling | 1 | 512 | 7,781,348 | 6.83047e−17 | 3343 |
| Travelling | 2 | 514 | 7,815,264 | 1.18178e−16 | 3345 |

The 9,584,748 face evaluations included 46,637,896 edge evaluations.
Of these, 5,184 had zero length in the recorded coordinates and
contributed zero line weight. Another ambiguity arose where multiple
bisectors satisfied the incidence test for the same edge (2,580,744
evaluations, including possible overlaps with zero length). The
reader selects the outward projection with greatest alignment and
retains these evaluations in the totals. Counts include both uses
of shared geometry at adjacent steps.

Each omission exceeded 2e−12 at **every stage**. Suppressing changes
of the polynomial fit produced errors up to 2.690e−3, holding the
surface term fixed up to 2.793e−4, and dropping the receiving volume
term up to 3.817e−7. These are instantaneous comparisons along smooth
waves. Finite changes across topology events, shocks and the
full-period convergence tests remain separate requirements.

## Reproduce the checks

From the repository root with Python 3.10+ and its standard library,
verify the moving records and the preceding induction checks.

```sh
d=benchmarks/m2/alfven/cleaning
python3 -B "$d/test_moving_archive.py" -v
python3 -B "$d/moving_archive.py"
```

With NumPy, run `python3 -B "$d/test_moving_rate.py" -v` for the
analytic deformation, centered secants, stationary inputs and
corrupted edge controls. Job 3335 checked the controls. Jobs
3336–3341 verified the first stage pair of each trajectory. The
full comparisons used `read_screen.py --moving` at revision
`fbb4d19767988d587d6e993652f925b5755bbeb7` with the original
cluster streams and recorder receipts. Jobs 3348 and 3349 checked
the archive tests and replayed the reduction. Each stage is bound
to its original ticks, face count and input hashes. Geometry
diagnostics must also agree at each shared endpoint.
