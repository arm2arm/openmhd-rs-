# How an evolving ultraviolet background changes one gas cell

On 30 December 2026 both public histories passed the [registered
thermal and ionization checks](PROTOCOL.md) for
[#546](https://github.com/arm2arm/openmhd-rs-/issues/546). **The
fixed density for star formation missed its nominal pressure
target at all nine epochs.** Keep it as a common eligibility
criterion when comparing the two histories. The calculation
does not establish pressure continuity or authorize a new
density calibration.

[![Temperature, ionization, integrated energy and convergence for two UV histories](history.png)](history.png)

[Observation table](history.csv) · [Full comparison](report.json) ·
[Error locations](epochs.json) · [Run records](runs.json) ·
[Replay](REPLAY.md) · [Input policy and physical assumptions](SOURCES.md)

## What was measured

One kilogram of primordial gas with one hydrogen nucleus per
cubic metre starts at 20,000 K and stays at constant volume.
Redshift sets the time, the microwave background and the
external radiation. For q = log₁₀(1 + z), both histories agree
exactly from q = 1.25 through q = 1. The synthetic UV source
turns on after z = 9. There is no separate heating impulse.
Both histories evolve hydrogen and helium in instantaneous
ionization equilibrium. The reference solves for electron
abundance directly and integrates with fourth-order Runge–Kutta.
The Rust driver uses the actual `Interstellar::advance` with
backward Euler and evaluates the radiation at the end of each
interval.

| At z = 0, finest Rust step | Synthetic UV | Zero UV |
| --- | ---: | ---: |
| Temperature (K) | 8,756.57 | 11,289.66 |
| Independent temperature (K) | 8,756.52 | 11,289.36 |
| H II / H | 0.999935 | 0.008402 |
| He II / He | 0.012819 | 5.004 × 10⁻⁸ |
| He III / He | 0.987180 | 6.164 × 10⁻³⁰ |
| Specific energy (MJ/kg) | 184.226 | 115.516 |
| Integrated photoheating (MJ/kg) | 178.926 | 0 |
| Integrated atomic loss (MJ/kg) | 21.549 | 8.831 |
| Integrated CMB loss (MJ/kg) | 340.912 | 243.414 |

UV leaves the gas with **more thermal energy and a lower
temperature**. Photoionization produces many more free electrons,
so the energy is shared by more particles. It also strengthens
Compton cooling when the gas is warmer than the CMB. Starting
from 367.761 MJ/kg, the final energy equals the initial energy
plus photoheating less both losses. The largest residual over
all ten Rust trajectories, including the independent accounting
of transfers at every step, was 1.12 × 10⁻¹⁴ in the
[specified units](PROTOCOL.md#error-limits).

## Convergence and controls

The independent 2,048 and 4,096 step references agreed within
3.58 × 10⁻¹² in state and 1.67 × 10⁻¹² in cumulative terms.
The Rust results below use the finer reference at 41 observations.
State errors are relative for temperature and specific energy
and absolute for each ionic fraction and electrons per H.
Channel errors use the larger of initial specific energy and
the reference integral's magnitude.

| Steps per 0.25 in q | State, both histories | Integrated terms, both | State, synthetic q < 1 | Integrated terms, synthetic q < 1 |
| ---: | ---: | ---: | ---: | ---: |
| 512 | 5.3214e−3 | 2.7958e−3 | 3.4586e−3 | 6.3419e−4 |
| 1,024 | 2.6693e−3 | 1.4025e−3 | 1.7294e−3 | 3.1726e−4 |
| 2,048 | 1.3368e−3 | 7.0241e−4 | 8.6469e−4 | 1.5867e−4 |
| 4,096 | 6.6893e−4 | 3.5149e−4 | 4.3235e−4 | 7.9346e−5 |
| 8,192 | 3.3460e−4 | 1.7582e−4 | 2.1618e−4 | 3.9676e−5 |
| Order, finest three | 0.99913 | 0.99911 | 0.99999 | 0.99986 |

The first two columns are the registered errors. Their curves
overlap in the figure. Both maxima occur at the first observation
after startup (q = 1.21875), during the common dark interval.
The largest state error is in specific energy and the largest
channel error in CMB loss. Both orders exceed 0.9 and both
finest errors are below 10⁻³. Coarser state errors exceed that
value through 2,048 steps per quarter.

A [supplemental reduction](epochs.py) after scoring located
the peaks on either side of the switch using the same inputs,
normalization and unrestarted histories. For the illuminated
interval alone, the largest state error occurs at q = 0.8125,
the largest channel error at q = 0.875. In the zero-UV control
both later peaks occur at q = 0.96875. They reach 6.99 × 10⁻⁵
and 2.89 × 10⁻⁵ respectively on the finest grid. The larger
of the two intervals reproduces each registered maximum exactly.

* The separate limiter probe from z = 63 reached the dark
  endpoint and all four remaining knots. Its 722 illuminated
  intervals had maximum Δq of 0.004153 and maximum logarithmic
  rate change of 0.0100000000000054 dex within the registered
  roundoff allowance. The maximum relative interpolation error
  was 1.49 × 10⁻¹⁴. The thermal ladders impose smaller steps.
  Their accuracy does not certify taking the largest allowed
  step in a cosmological calculation.
* The 10 K probes showed CMB cooling at q = 0.5 and heating at
  q = 0.75. Both agreed with the independent signed exchange
  within 2.23 × 10⁻¹⁶ relative. In both hot histories nuclear
  and charge residuals were below 4.45 × 10⁻¹⁶. At each measured
  energy the Rust temperature and species agreed with the
  instantaneous independent solution within 2.28 × 10⁻¹⁵.

## A fixed density does not maintain the pressure target

The common zero-UV, z = 0 threshold is 0.13028607 H cm⁻³.
Each row compares the two-phase equilibrium at this density to
the nominal energy of fully ionized gas at 10⁴ K. At fixed
density the relative energy excess is also the relative pressure
excess. The last column gives the actual energy of ordinary
gas at 10⁴ K at the **recalibrated** density, divided by the
same nominal energy.

| q | Fixed pressure excess | Recalibrated H cm⁻³ | Ordinary / ionized |
| ---: | ---: | ---: | ---: |
| 1.000 | −0.4409% | 0.129012 | 0.48290 |
| 0.875 | −0.1319% | 0.129906 | 0.51332 |
| 0.750 | +2.3005% | 0.136844 | 0.80179 |
| 0.625 | +4.4762% | 0.142946 | 0.85139 |
| 0.500 | +8.3081% | 0.153566 | 0.89074 |
| 0.375 | +4.4895% | 0.142982 | 0.85137 |
| 0.250 | +2.3454% | 0.136970 | 0.80171 |
| 0.125 | +0.7661% | 0.132485 | 0.71046 |
| 0.000 | +0.2449% | 0.130991 | 0.63042 |

The Rust and independent dense calculations agreed within
1.63 × 10⁻¹⁵. Recalibration recovered the nominal target to
4.45 × 10⁻¹⁶ at each epoch. **All nine fixed residuals exceed
10⁻⁸**, including the dark endpoint where the CMB has changed.
Even recalibration to the ionized convention leaves a gap to
ordinary gas. The [comparison](report.json) distinguishes each
`fixed_continuous` flag from its overall convergence verdict.
No density, calibration or default was changed in the code.

## Evidence boundary

The solver source was `798447dc4`. All 34 workflows ran on
REANA, including one build, 30 independent controls, trajectories
and comparisons, one joint score, one figure export and one
supplemental error reduction. The remote format, Clippy and
release build steps succeeded. Clippy warned about excess digits
in the benchmark Mpc constant. The full workspace test suite
was outside this run.

This experiment tests a public synthetic source in an isolated
cell. Expansion work, transport, star formation, shielding, MPI,
checkpoint recovery and realistic cosmic histories require
separate evidence. The registered private FG20 member was
identified by digest only. Its execution policy remains
[unverified](SOURCES.md#private-execution-remains-blocked).
No private data entered the jobs.
