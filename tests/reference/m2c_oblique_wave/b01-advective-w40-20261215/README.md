# Advective potential on six deforming Alfvén waves

15 December 2026 UTC · [Protocol and full replay](../../../../benchmarks/m2/alfven/cleaning/ADVECTIVE.md) · [Results and hashes](verification.json)

**The independently reconstructed gauge terms and both potential updates
passed for all 1,540 intervals in window 40.** The 3,080 Heun stages
cover 1,576,960 cell-stage evaluations. Each of the six 512-cell
trajectories runs from 39 T/128 through 40 T/128, with T = 1/√14.
The ideal gas in the periodic unit cube uses γ = 5/3, unit magnetic
permeability, code units and binary64 arithmetic.

| Quantity | Upper bound on observed absolute component error | Registered limit |
| --- | ---: | ---: |
| Auxiliary velocity | 2.487e−14 | 2e−13 |
| Velocity Jacobian | 1.518e−13 | 2e−12 |
| Scalar gradient plus guide source | 1.983e−14 | 2e−13 |
| Signed distortion | 4.819e−16 | 2e−13 |
| Total raw rate | 1.981e−14 | 2e−13 |
| Predicted potential | 8.674e−19 | 2e−13 |
| Corrected potential | 1.735e−18 | 2e−13 |

## What the controls distinguish

Every stage detected a missing scalar gradient, reversal of the
distortion term, and use of the transposed derivative in place of
the registered contraction. Omitting the reference velocity exceeded
the limit in all 2,052 boosted stages. In the 1,028 unboosted stages
the reference is zero or parallel to the guide field, so its cross
product vanishes.

| Family | Boost | Intervals | Largest raw-rate error, rounded up | Slurm job |
| --- | --- | ---: | ---: | ---: |
| Standing | (0, 0, 0) | 257 | 1.186e−15 | 3168 |
| Standing | (2, −1, 0.5) | 256 | 4.572e−15 | 3164 |
| Standing | (10, 7, −3) | 257 | 1.981e−14 | 3166 |
| Travelling | (0, 0, 0) | 257 | 5.205e−18 | 3169 |
| Travelling | (2, −1, 0.5) | 256 | 3.089e−15 | 3165 |
| Travelling | (10, 7, −3) | 257 | 1.829e−14 | 3167 |

The independent calculation used cardinal interpolants in place of
the solver's corner jets and an SVD for the periodic scalar gradient.
The replay checked both stage origins, signed windings and all
predictor words against the [S9 histories](../b01-origins-w40-20261215/README.md)
and [scalar campaign](../b01-cleaning-w40-20261215/README.md).
The native output and final state matched the original hashes after
the registered build-identity comparison. The electromotive and
transport terms and the screened increments came from the solver.
A [separate donor replay](../b01-donor-w40-20261215/README.md) has since
checked transport. The [electromotive source](../b01-flux-w40-20261215/README.md)
and [screened increments](../b01-screen-w40-20261215/README.md)
have also been checked in this window. The rest of the period and
coupled magnetic convergence need further work.

## Reproduce the review

Run `python3 -B benchmarks/m2/alfven/cleaning/advective_archive.py` from
the repository root with Python 3.10+. It checks the identities, clocks,
bounds, per-interval maxima and control counts in the saved reports.
Follow the [per-cell replay](../../../../benchmarks/m2/alfven/cleaning/ADVECTIVE.md#repeat-one-trajectory)
to regenerate the raw traces from the committed checkpoints and catalogue.

The first recorder build at 50260577 failed to import the correction
trait. The corrected Rust 1.85.1 release at 574a2d78 passed both
deforming controls in job 3153 and on REANA. Job 3154 validated the
catalogues, restarts and five independent controls. Job 3173 repeated
the controls and tested archive mutations. Job 3174 joined all six
completed cases. The preliminary single-step inspection is excluded.
