# Energy conservation and MRI transport across resolutions

26 December 2026 · [Protocol](PROTOCOL.md) · [Registered revisions](REVISION.md) · [Original result](SATURATION.md) · [Stratified tests](../stratified-magnetic/README.md)

**The energy accounting error is fixed. The saturation test still fails.**
The original transport method passes the time comparisons for all four
magnetic runs, but the grid ratios are 2.065 and 2.534 against a limit
of 2. Separating the horizontal and vertical differences (v6) brings
both grid ratios into range while losing time stability in three runs.
In the last trial (v7) the stress ratio of 0.488 falls below 0.5 and
one coarse run is unsteady. We retain the original periodic transport
with the corrected heat sum.

All comparisons use the same 2 × 2 × 1 box with a net vertical field,
shear-periodic radial boundaries and periodic y and z. There is self-gravity
and thermal cooling with β = 10. The gas has no imposed stirring after
initialisation. The 24² × 12 and 32² × 16 meshes each use seeds 11 and 29.
A fifth run on the coarse grid has identical velocities to seed 11 and
no magnetic field. The short runs to Ωt = 10 must pass before continuing
to 60. The [four-block reducer](check.py) and all limits are unchanged.

The two grid ratios compare averages over seeds. The next two columns
show the range of late-to-early ratios over individual magnetic runs.
All ten ratios must lie between 0.5 and 2. The last column uses the
largest absolute energy residual in box units, including the control.
Its limit is 10⁻⁹. Other checks include three-dimensionality, transport
in every block, field divergence and a bound on the unmagnetized stress.

<!-- replay: python3 tables.py -->

| Method | Fine / coarse E | Fine / coarse stress ratio | Late / early E | Late / early Maxwell | Peak energy residual |
| --- | ---: | ---: | ---: | ---: | ---: |
| v4 | 2.0653 | 2.5337 | 0.606–1.146 | 0.699–1.235 | 1.265e-09 |
| v5 | 0.7552 | 3.3828 | 0.352–1.053 | 0.195–1.261 | 1.594e-11 |
| v6 | 0.9881 | 0.6615 | 0.445–2.540 | 0.403–2.761 | 1.992e-11 |
| v7 | 1.2315 | 0.4878 | 0.528–3.673 | 0.529–5.611 | 1.566e-11 |

![Two seed and grid comparisons with the original limits shaded](comparison.png)

## Isolating the accounting error

The original budget added every cell's cooling loss directly to an
ever larger running sum. Once the box had heated strongly, later small
increments lost precision. The revised method at [0bd1ac94](rows/heat/)
uses compensated sums over cells and adds one loss per cooling half
step. The same summation is used for the conserved totals. Neither the
cooling law nor the cell update changed. The uniform control starts at
thermal energy 768 and spans eight decay times.

We repeated the worst original energy case (N = 16, seed 29) without
changing transport. All 241 physical samples match the old calculation,
including stresses, extrema, the gravity terms and both divergence
diagnostics. The two intervals share the sample at Ωt = 10. At both
endpoints every cell's mass, momenta, total energy, potential components
and cleaning scalar match byte for byte. The checkpoint headers and
cumulative heat can differ. This first repeat covers one seed only.

After the three transport trials, we built the same periodic method
with corrected heat alongside the reflecting-wall solver at
[2ba5de8c](rows/reference/). The last table below compares that
executable with all five original histories. Each comparison includes
both checkpoints and 241 samples with the restart time counted once.

<!-- replay: python3 heat.py -->

Uniform cooling error 1.514e-09 before and 7.958e-13 after compensation.
Corrected uniform budget residual 7.639e-13.

| Interval | Samples | Old peak residual | New peak residual | Endpoint cells |
| --- | ---: | ---: | ---: | --- |
| 0–10 | 41 | 1.648e-12 | 8.527e-14 | identical |
| 10–60 | 201 | 1.265e-09 | 1.937e-11 | identical |

| Case | N | Growth / Ω | Relative mode error | Max face diagnostic |
| --- | ---: | ---: | ---: | ---: |
| channel | 8 | 0.6662184 | 0.162293 | 1.47e-17 |
| channel | 16 | 0.7372380 | 0.0313672 | 1.63e-17 |
| channel | 32 | 0.7480120 | 0.00618562 | 1.96e-17 |
| boost | 16 | 0.7372380 | 0.0313672 | 1.67e-17 |
| half | 16 | 0.7372380 | 0.0313672 | 1.58e-17 |
| stable | 32 | — | 0.0387839 | 1.79e-17 |

Order 2.357. Rate changes with half steps 2.53e-10 and boost 2.3e-13.

| Run | Samples | Old peak residual | New peak residual | Matched cell arrays |
| --- | ---: | ---: | ---: | ---: |
| m12s11 | 241 | 3.103e-10 | 4.434e-12 | 2 / 2 |
| m12s29 | 241 | 2.838e-10 | 4.427e-12 | 2 / 2 |
| m16s11 | 241 | 1.148e-09 | 1.505e-11 | 2 / 2 |
| m16s29 | 241 | 1.265e-09 | 1.937e-11 | 2 / 2 |
| h12s11 | 241 | 4.539e-12 | 3.708e-14 | 2 / 2 |

The residual above compares the change of conserved gas energy, including
kinetic and magnetic energy, with radial boundary work, orbital work,
gravity work and radiated heat. The separate gravity check compares
ΔW with the mass-flux work after accounting for the background velocity
and the shear derivative of the force kernel. The short smooth work
test has a 10⁻⁸ limit. The long histories report the separate drift
in this identity. A closed source budget alone says nothing about a
stationary stress or a converged temperature.

## How well do the grids sample the initial disturbance?

The [driver](../../../crates/mhd-vector-pot/examples/magnetic-disc.rs)
adds the same four velocity modes to both grids. The seed changes their
phases. With the background shear alone, each mode would have radial
index mₓ + 1.5 Ωt mᵧ before folding into the sampled band. It reaches
the radial Nyquist boundary when the absolute index equals N on the 2N
radial rows. The number of radial cells per wavelength is 2N divided
by that absolute index. The peak times below use the largest sampled
E before Ωt = 20 in seed order 11, 29. The last column is measured
from the actual fields.

<!-- replay: python3 sampling.py -->

| Initial mode | Radial index at Ωt = 10 | First crossing at N = 12 | First crossing at N = 16 |
| --- | ---: | ---: | ---: |
| (1, 1, 1) | 16 | 7.333 | 10.000 |
| (1, -2, -1) | -29 | 4.333 | 5.667 |
| (2, 1, -2) | 17 | 6.667 | 9.333 |
| (0, 1, 2) | 15 | 8.000 | 10.667 |

| Method | N | Peak times | Most radial cells per wavelength at either peak | Largest y fraction at Ωt = 10 |
| --- | ---: | ---: | ---: | ---: |
| v4 | 12 | 13.25, 13.50 | 1.208 | 3.12e-09 |
| v4 | 16 | 13.00, 12.75 | 1.673 | 5.79e-08 |
| v5 | 12 | 14.00, 14.00 | 1.143 | 1.27e-08 |
| v5 | 16 | 12.50, 12.00 | 1.778 | 9.42e-08 |
| v6 | 12 | 13.50, 13.50 | 1.185 | 4.87e-09 |
| v6 | 16 | 12.75, 12.50 | 1.707 | 1.39e-07 |
| v7 | 12 | 13.00, 13.25 | 1.231 | 1.05e-08 |
| v7 | 16 | 13.00, 12.75 | 1.673 | 4.22e-09 |

All four passively sheared modes cross the radial sampling boundary
before the first magnetic peak on either mesh. The pattern can remain
attached to the moving labels, but the unsampled radial wavenumber
cannot be distinguished from its aliases by the physical radial
differences on the lattice.
The calculation does not predict the evolved spectrum. MHD couples the
modes, creates other wavelengths and changes their amplitudes. The
result therefore cannot assign the late stress discrepancy to aliasing
alone. A new measurement needs finer radial sampling and a separately
registered comparison of the mode amplitudes. The original runs and
limits stand.

## Which magnetic structures survive?

Define E as the mean of |B − mean B|²/2 and M as the mean of −Bx By.
R is the Reynolds stress in the local shear frame. The stress ratio
is (mean M + mean R) / mean pressure. The early and late intervals are
(20,40] and (40,60] in Ωt. The fraction varying along the orbit is
the energy in nonzero azimuthal modes divided by E, averaged over
time. The next table instead uses **one endpoint**, Ωt = 60. Its
last column gives the energy in the vertical mean of B − mean B divided
by E. These two fractions refer to different directions.

<!-- replay: python3 modes.py -->

| Version | N | Seed | Final E | Fraction independent of height |
| --- | ---: | ---: | ---: | ---: |
| v4 | 12 | 11 | 0.065315 | 16.4% |
| v4 | 12 | 29 | 0.14634 | 22.7% |
| v4 | 16 | 11 | 0.15664 | 28.0% |
| v4 | 16 | 29 | 0.10198 | 19.2% |
| v5 | 12 | 11 | 0.23968 | 98.4% |
| v5 | 12 | 29 | 0.19739 | 87.3% |
| v5 | 16 | 11 | 0.26943 | 10.5% |
| v5 | 16 | 29 | 0.39336 | 94.0% |
| v6 | 12 | 11 | 0.10003 | 55.0% |
| v6 | 12 | 29 | 0.067805 | 12.6% |
| v6 | 16 | 11 | 0.12865 | 9.5% |
| v6 | 16 | 29 | 0.24624 | 15.1% |
| v7 | 12 | 11 | 0.16813 | 19.9% |
| v7 | 12 | 29 | 1.0458 | 4.2% |
| v7 | 16 | 11 | 0.1331 | 12.7% |
| v7 | 16 | 29 | 0.84825 | 6.4% |

52 endpoints. Maximum absolute difference 5.071e-13.
The zero-field control agrees across all four magnetic methods.

The [independent reader](fields.py) verifies both checkpoint seals,
the final state digest and the cell payload. It computes the sheared curl
by shifted arrays, reconstructs pressure and both stresses, and uses an
azimuthal Fourier transform for the non-axisymmetric fraction. The
reported maximum absolute difference covers all eight compared quantities
at both endpoints of the twenty comparison runs, the five integrated
reference runs and the accounting-only repeat.
It also sums the final cell energies and the signed work and heat entries
independently with Python's math.fsum and checks their difference against
the solver's reported residual to 2 × 10⁻¹¹.
The maximum centred divergence times h and the RMS divergence from
arithmetic face fields times h divided by RMS field use different
operators. The latter must stay below 0.1 in the averaging window.
Local face extrema are reported without that normalization.

## Suppressing damping on long wavelengths

At [27344827](rows/v5/) the original fourth difference L² acts on
the part of the potential and cleaning scalar left after three binomial
averages. Each average uses the weights (1, 2, 1)/4. Along z this changes
the leading decay rate of a smooth mode from order h³ to h⁵ while
retaining the alternating mode damping. The [mode test](rows/v5/controls/filter.txt)
checks the rate. Both coarse runs lose Maxwell stress between halves.
Much of their remaining energy is independent of z. The endpoint
composition alone does not establish why the stress changed.

![Fluctuation energy, azimuthal structure, pressure and transport for v5](transport-v5.png)

<!-- replay: python3 diagnostics.py v5 transport -->

| Grid | Seed | E | Maxwell | Total stress | Stress / pressure | Varying in y | Late / early E | Late / early Maxwell |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 24² × 12 | 11 | 0.75204 | 0.059855 | 0.052256 | 0.0049484 | 77.5% | 0.3519 | 0.195 |
| 24² × 12 | 29 | 0.51508 | 0.061817 | 0.06289 | 0.0056906 | 74.6% | 0.5257 | 0.4049 |
| 32² × 16 | 11 | 0.46963 | 0.2974 | 0.36197 | 0.028608 | 48.2% | 1.053 | 1.261 |
| 32² × 16 | 29 | 0.48724 | 0.051445 | 0.052281 | 0.0073813 | 70.1% | 0.8987 | 1.019 |

| Run | First peak time | Peak E | Peak pressure | Early pressure | Late pressure | Largest budget residual | Largest RMS face ratio in window |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| m12s11 | 14.00 | 18.114 | 61.62 | 18.03 | 3.0908 | 5.578e-12 | 0.01193 |
| m12s29 | 14.00 | 18.621 | 64.21 | 18.822 | 3.2815 | 1.594e-11 | 0.01215 |
| m16s11 | 12.50 | 25.229 | 72.03 | 18.971 | 6.3349 | 1.073e-11 | 0.0202 |
| m16s29 | 12.00 | 18.483 | 52.16 | 12.106 | 2.0597 | 4.984e-12 | 0.01243 |
| h12s11 | — | 0 | 1 | 0.057785 | 0.0078221 | 3.708e-14 | 0 |

<details>
<summary>Six linear controls</summary>

<!-- replay: python3 check.py rows/v5/linear -->

| Case | N | Growth / Ω | Relative mode error | Max face diagnostic |
| --- | ---: | ---: | ---: | ---: |
| channel | 8 | 0.6806878 | 0.133052 | 1.44e-17 |
| channel | 16 | 0.7394330 | 0.0262692 | 1.52e-17 |
| channel | 32 | 0.7483024 | 0.00549537 | 1.86e-17 |
| boost | 16 | 0.7394330 | 0.0262692 | 1.71e-17 |
| half | 16 | 0.7394330 | 0.0262692 | 1.6e-17 |
| stable | 32 | — | 0.0380236 | 1.75e-17 |

Order 2.299. Rate changes with half steps 3.12e-10 and boost 1.71e-13.
Linear controls pass.

</details>

<details>
<summary>Short run diagnostics</summary>

<!-- replay: python3 diagnostics.py v5 -->

| Recorded quantity | Six linear runs | Five short runs |
| --- | ---: | ---: |
| Lowest density | 1 | 0.6858 |
| Lowest pressure | 0.8187 | 0.3108 |
| Largest local field magnitude | 0.1541 | 4.806 |
| Largest RMS cleaning scalar | 1.462e-10 | 0.7903 |
| Centred divergence times h | 1.384e-17 | 7.772e-16 |
| Peak face divergence times h | 1.858e-17 | 0.001154 |
| Relative RMS face diagnostic | 3.924e-17 | 0.003641 |
| Largest budget residual | 3.553e-15 | 7.105e-14 |
| Mean field error | 7.91e-15 | 5.168e-14 |
| Net gravitational impulse | 3.106e-28 | 2.967e-18 |
| Gravity work identity residual | 1.339e-27 | 8.925e-11 |
| Gravitational work | 1.336e-21 | 0.0004962 |
| Heat removed | 0.2719 | 10.33 |
| Radial boundary work | 2.52e-09 | 104.8 |
| Orbital work | 2.98e-17 | 0.003198 |

</details>

<details>
<summary>Full run extrema, including both divergence operators and the gravity identity</summary>

<!-- replay: python3 diagnostics.py v5 full -->

| Recorded quantity | Four magnetic runs | Hydrodynamic control |
| --- | ---: | ---: |
| Lowest density | 0.4803 | 0.8037 |
| Lowest pressure | 0.1747 | 0.001718 |
| Largest local field magnitude | 11.5 | 0 |
| Largest RMS cleaning scalar | 2.867 | 0 |
| Centred divergence times h | 1.776e-15 | 0 |
| Peak face divergence times h | 0.488 | 0 |
| Relative RMS face diagnostic | 0.04124 | 0 |
| Largest budget residual | 1.594e-11 | 3.708e-14 |
| Mean field error | 5.168e-14 | 0 |
| Net gravitational impulse | 4.009e-17 | 5.412e-19 |
| Gravity work identity residual | 3.074e-08 | 4.871e-11 |
| Gravitational work | 0.01075 | 0.0005563 |
| Heat removed | 607.8 | 5.985 |
| Radial boundary work | 630.4 | 0.0003471 |
| Orbital work | 0.1175 | 6.275e-05 |

</details>

<details>
<summary>Four blocks, standard deviations, control and original verdict</summary>

<!-- replay: python3 check.py saturation rows/v5 -->

~~~text
| Case | N | Seed | End or stop Ωt | Last sample | Min density | Min pressure | Last E | Last y fraction |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| turbulent | 12 | 11 | 10 complete | 10.00 | 0.769 | 0.387 | 3.5585 | 1.27e-08 |
| turbulent | 12 | 29 | 10 complete | 10.00 | 0.769 | 0.387 | 3.555 | 9.88e-09 |
| turbulent | 16 | 11 | 10 complete | 10.00 | 0.686 | 0.311 | 6.7601 | 9.42e-08 |
| turbulent | 16 | 29 | 10 complete | 10.00 | 0.686 | 0.311 | 6.8405 | 6.96e-08 |
| hydro | 12 | 11 | 10 complete | 10.00 | 0.993 | 0.368 | 0 | 0 |
m12s11
Peak E / initial E 238370 at 14.00
Maximum relative RMS face diagnostic in window 0.011932
Late / early E 0.351909
Late / early Maxwell 0.194972
Run checks FAIL
Failed half-window ratio for E
Failed half-window ratio for Maxwell
Interval    E    Maxwell    total stress    y fraction    stress / pressure
block 1 1.28035 0.137334 0.110708 0.777476 0.00430238
block 2 0.944768 0.0630213 0.0578627 0.812135 0.00560252
block 3 0.495033 0.0296596 0.0287519 0.788555 0.00662252
block 4 0.288006 0.00940398 0.0117028 0.723455 0.00636023
mean 0.752039 0.0598548 0.0522565 0.775405 0.00494836
block standard deviation 0.446332 0.0561845 0.0433787 0.0375279 0.00104049
m12s29
Peak E / initial E 245041 at 14.00
Maximum relative RMS face diagnostic in window 0.0121524
Late / early E 0.525706
Late / early Maxwell 0.404862
Run checks FAIL
Failed half-window ratio for Maxwell
Interval    E    Maxwell    total stress    y fraction    stress / pressure
block 1 0.799228 0.132736 0.132309 0.772595 0.00492866
block 2 0.551182 0.0432726 0.0394797 0.754517 0.00365606
block 3 0.452365 0.0469096 0.0539931 0.741467 0.012216
block 4 0.257554 0.0243499 0.0257797 0.714943 0.0120286
mean 0.515082 0.0618172 0.0628905 0.74588 0.00569062
block standard deviation 0.225312 0.0483028 0.0476914 0.0242548 0.00455101
m16s11
Peak E / initial E 318797 at 12.50
Maximum relative RMS face diagnostic in window 0.0202046
Late / early E 1.05335
Late / early Maxwell 1.26071
Run checks pass
Interval    E    Maxwell    total stress    y fraction    stress / pressure
block 1 0.400024 0.187727 0.222461 0.488537 0.0084932
block 2 0.51484 0.338475 0.420938 0.436091 0.0358283
block 3 0.478721 0.332356 0.417203 0.479441 0.0599406
block 4 0.484953 0.331032 0.387296 0.525458 0.067833
mean 0.469635 0.297397 0.361974 0.482382 0.0286081
block standard deviation 0.0490114 0.0731853 0.0942198 0.0367195 0.0267446
m16s29
Peak E / initial E 233557 at 12.00
Maximum relative RMS face diagnostic in window 0.0124289
Late / early E 0.898697
Late / early Maxwell 1.01869
Run checks pass
Interval    E    Maxwell    total stress    y fraction    stress / pressure
block 1 0.541358 0.0669006 0.0618491 0.614911 0.00354166
block 2 0.485108 0.0350378 0.0328528 0.736602 0.00486799
block 3 0.45113 0.0301346 0.0362975 0.723493 0.0135692
block 4 0.471352 0.0737088 0.0781229 0.727657 0.0540879
mean 0.487237 0.0514454 0.0522806 0.700666 0.00738129
block standard deviation 0.0386853 0.0220445 0.0215429 0.0574311 0.0238
Hydrodynamic stress -6.21785e-07, control checks pass
Absolute control stress 6.21785e-07 against 0.0104513 pass
Fine / coarse energy 0.755154 (0.478436 / 0.633561) pass
Fine / coarse stress / pressure 3.38279 (0.0179947 / 0.00531949) FAIL
Saturation checks FAIL.
~~~

</details>

## Separating horizontal and vertical differences

At [be1451ec](rows/v6/) the periodic solver uses H² + Z² for the
horizontal and vertical parts H and Z of the graph Laplacian. This
restores the original damping of the channel and of the modes independent
of z and removes the mixed term 2HZ for oblique perturbations.
The [periodic](rows/v6/controls/filter.txt) and [wall](rows/v6/controls/wall.txt)
tests exercise the two stencils. The separate reflecting-wall solver
keeps the residual filter verified in the stratified layer. In the
coarse seed 29 run a second burst raises the late energy and Maxwell
stress to 2.54 and 2.76 times the early values. Both exceed two.
The finer Maxwell stress falls to 0.403 of its early value for seed
11 and rises to 2.364 for seed 29. Both grid ratios pass after
averaging over seeds, but three runs fail the time comparison.

![Fluctuation energy, azimuthal structure, pressure and transport for v6](transport-v6.png)

<!-- replay: python3 diagnostics.py v6 transport -->

| Grid | Seed | E | Maxwell | Total stress | Stress / pressure | Varying in y | Late / early E | Late / early Maxwell |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 24² × 12 | 11 | 0.45177 | 0.33475 | 0.44806 | 0.03978 | 42.4% | 0.5973 | 0.5554 |
| 24² × 12 | 29 | 0.23509 | 0.16789 | 0.22146 | 0.024559 | 56.7% | 2.54 | 2.761 |
| 32² × 16 | 11 | 0.31298 | 0.22455 | 0.28887 | 0.021127 | 55.1% | 0.4455 | 0.4029 |
| 32² × 16 | 29 | 0.3657 | 0.21002 | 0.26167 | 0.02143 | 56.3% | 1.438 | 2.364 |

| Run | First peak time | Peak E | Peak pressure | Early pressure | Late pressure | Largest budget residual | Largest RMS face ratio in window |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| m12s11 | 13.50 | 14.212 | 52.89 | 17.517 | 5.0106 | 7.162e-12 | 0.02846 |
| m12s29 | 13.50 | 13.615 | 49.16 | 13.488 | 4.5478 | 5.457e-12 | 0.02428 |
| m16s11 | 12.75 | 26.721 | 81.35 | 22.162 | 5.1837 | 1.992e-11 | 0.01939 |
| m16s29 | 12.50 | 25.449 | 74.3 | 18.875 | 5.5458 | 8.299e-12 | 0.01673 |
| h12s11 | — | 0 | 1 | 0.057785 | 0.0078221 | 3.708e-14 | 0 |

<details>
<summary>Six linear controls</summary>

<!-- replay: python3 check.py rows/v6/linear -->

| Case | N | Growth / Ω | Relative mode error | Max face diagnostic |
| --- | ---: | ---: | ---: | ---: |
| channel | 8 | 0.6662184 | 0.162293 | 1.37e-17 |
| channel | 16 | 0.7372380 | 0.0313672 | 1.75e-17 |
| channel | 32 | 0.7480120 | 0.00618562 | 2.04e-17 |
| boost | 16 | 0.7372380 | 0.0313672 | 1.63e-17 |
| half | 16 | 0.7372380 | 0.0313672 | 1.67e-17 |
| stable | 32 | — | 0.0387839 | 1.92e-17 |

Order 2.357. Rate changes with half steps 2.54e-10 and boost 0.
Linear controls pass.

</details>

<details>
<summary>Short run diagnostics</summary>

<!-- replay: python3 diagnostics.py v6 -->

| Recorded quantity | Six linear runs | Five short runs |
| --- | ---: | ---: |
| Lowest density | 1 | 0.6891 |
| Lowest pressure | 0.8187 | 0.309 |
| Largest local field magnitude | 0.1541 | 4.722 |
| Largest RMS cleaning scalar | 1.438e-10 | 0.77 |
| Centred divergence times h | 1.386e-17 | 7.216e-16 |
| Peak face divergence times h | 2.042e-17 | 0.0009812 |
| Relative RMS face diagnostic | 4.561e-17 | 0.003008 |
| Largest budget residual | 3.331e-15 | 2.416e-13 |
| Mean field error | 7.883e-15 | 5.168e-14 |
| Net gravitational impulse | 3.138e-28 | 3.603e-18 |
| Gravity work identity residual | 3.496e-27 | 1.729e-10 |
| Gravitational work | 1.333e-21 | 0.0004738 |
| Heat removed | 0.2719 | 10.15 |
| Radial boundary work | 2.518e-09 | 101.5 |
| Orbital work | 3.627e-17 | 0.002974 |

</details>

<details>
<summary>Full run extrema, including both divergence operators and the gravity identity</summary>

<!-- replay: python3 diagnostics.py v6 full -->

| Recorded quantity | Four magnetic runs | Hydrodynamic control |
| --- | ---: | ---: |
| Lowest density | 0.5242 | 0.8037 |
| Lowest pressure | 0.309 | 0.001718 |
| Largest local field magnitude | 11.73 | 0 |
| Largest RMS cleaning scalar | 3.093 | 0 |
| Centred divergence times h | 1.564e-15 | 0 |
| Peak face divergence times h | 0.3539 | 0 |
| Relative RMS face diagnostic | 0.02846 | 0 |
| Largest budget residual | 1.992e-11 | 3.708e-14 |
| Mean field error | 5.168e-14 | 0 |
| Net gravitational impulse | 3.603e-18 | 5.412e-19 |
| Gravity work identity residual | 5.674e-09 | 4.871e-11 |
| Gravitational work | 0.002325 | 0.0005563 |
| Heat removed | 657.2 | 5.985 |
| Radial boundary work | 666.4 | 0.0003471 |
| Orbital work | 0.1695 | 6.275e-05 |

</details>

<details>
<summary>Four blocks, standard deviations, control and original verdict</summary>

<!-- replay: python3 check.py saturation rows/v6 -->

~~~text
| Case | N | Seed | End or stop Ωt | Last sample | Min density | Min pressure | Last E | Last y fraction |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| turbulent | 12 | 11 | 10 complete | 10.00 | 0.777 | 0.386 | 3.3263 | 3.65e-09 |
| turbulent | 12 | 29 | 10 complete | 10.00 | 0.777 | 0.386 | 3.316 | 4.87e-09 |
| turbulent | 16 | 11 | 10 complete | 10.00 | 0.689 | 0.309 | 6.4823 | 1.39e-07 |
| turbulent | 16 | 29 | 10 complete | 10.00 | 0.689 | 0.309 | 6.5267 | 6.67e-08 |
| hydro | 12 | 11 | 10 complete | 10.00 | 0.993 | 0.368 | 0 | 0 |
m12s11
Peak E / initial E 187019 at 13.50
Maximum relative RMS face diagnostic in window 0.0284642
Late / early E 0.597288
Late / early Maxwell 0.555359
Run checks pass
Interval    E    Maxwell    total stress    y fraction    stress / pressure
block 1 0.731921 0.566231 0.792025 0.35669 0.034658
block 2 0.399412 0.294669 0.371012 0.49924 0.0304589
block 3 0.261397 0.171274 0.230548 0.45587 0.0387235
block 4 0.414334 0.306835 0.398666 0.385977 0.098014
mean 0.451766 0.334752 0.448063 0.424444 0.0397797
block standard deviation 0.199055 0.166026 0.240831 0.0649421 0.0318793
m12s29
Peak E / initial E 179168 at 13.50
Maximum relative RMS face diagnostic in window 0.0242839
Late / early E 2.54027
Late / early Maxwell 2.76147
Run checks FAIL
Failed half-window ratio for E
Failed half-window ratio for Maxwell
Interval    E    Maxwell    total stress    y fraction    stress / pressure
block 1 0.103966 0.0520462 0.0604261 0.704489 0.00313828
block 2 0.161658 0.126494 0.162968 0.590199 0.0211083
block 3 0.38978 0.321268 0.462825 0.423105 0.108805
block 4 0.284974 0.171765 0.199632 0.55207 0.0412312
mean 0.235094 0.167893 0.221463 0.567466 0.0245588
block standard deviation 0.127806 0.113539 0.171354 0.116002 0.046189
m16s11
Peak E / initial E 337656 at 12.75
Maximum relative RMS face diagnostic in window 0.0193888
Late / early E 0.445452
Late / early Maxwell 0.402902
Run checks FAIL
Failed half-window ratio for E
Failed half-window ratio for Maxwell
Interval    E    Maxwell    total stress    y fraction    stress / pressure
block 1 0.49907 0.372571 0.489252 0.459905 0.0159842
block 2 0.367043 0.267684 0.333814 0.517971 0.0243375
block 3 0.262828 0.188782 0.24191 0.605997 0.0360634
block 4 0.122984 0.0691781 0.0905023 0.618281 0.0247311
mean 0.312981 0.224554 0.28887 0.550538 0.0211271
block standard deviation 0.159338 0.12805 0.167061 0.0751437 0.00824383
m16s29
Peak E / initial E 321578 at 12.50
Maximum relative RMS face diagnostic in window 0.0167321
Late / early E 1.43754
Late / early Maxwell 2.36357
Run checks FAIL
Failed half-window ratio for Maxwell
Interval    E    Maxwell    total stress    y fraction    stress / pressure
block 1 0.250174 0.0586835 0.0594441 0.662816 0.00220707
block 2 0.349936 0.191076 0.24332 0.567977 0.0224931
block 3 0.502062 0.336448 0.417112 0.514714 0.0638579
block 4 0.360618 0.253877 0.326805 0.507018 0.0716733
mean 0.365697 0.210021 0.26167 0.563131 0.0214297
block standard deviation 0.103626 0.117145 0.152356 0.0717713 0.0332023
Hydrodynamic stress -6.21785e-07, control checks pass
Absolute control stress 6.21785e-07 against 0.0442926 pass
Fine / coarse energy 0.988088 (0.339339 / 0.34343) pass
Fine / coarse stress / pressure 0.661452 (0.0212784 / 0.0321692) pass
Saturation checks FAIL.
~~~

</details>

## Fitting the electric field from induction fluxes

At [22cb6fc6](rows/v7/) the periodic solver uses the original fourth
difference and the revised cooling sum. Instead of completing a normal
electromotive term from the intermediate state of each face it uses the
measured tangential induction fluxes. The [weighted fit](REVISION.md#fit-the-electromotive-term-to-the-induction-flux)
has no adjustable coefficient. Its derivative was checked for
[uniform sliding rows](rows/v7/controls/tangential.txt) and for
[an advected transverse field](rows/v7/controls/upwind.txt).
The three-dimensional wall solver retains its earlier flux convention.
At N = 12 with seed 29, late E and Maxwell stress are 3.673 and
5.611 times the early values. This rules out stationarity by the
original criterion.

![Fluctuation energy, azimuthal structure, pressure and transport for v7](transport-v7.png)

<!-- replay: python3 diagnostics.py v7 transport -->

| Grid | Seed | E | Maxwell | Total stress | Stress / pressure | Varying in y | Late / early E | Late / early Maxwell |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 24² × 12 | 11 | 0.42019 | 0.30988 | 0.42573 | 0.04561 | 43.9% | 0.664 | 0.5289 |
| 24² × 12 | 29 | 0.20486 | 0.14642 | 0.20164 | 0.024913 | 47.7% | 3.673 | 5.611 |
| 32² × 16 | 11 | 0.42788 | 0.31692 | 0.40176 | 0.024978 | 49.0% | 0.679 | 0.6399 |
| 32² × 16 | 29 | 0.34188 | 0.10341 | 0.1171 | 0.0094224 | 74.8% | 0.5275 | 1.351 |

| Run | First peak time | Peak E | Peak pressure | Early pressure | Late pressure | Largest budget residual | Largest RMS face ratio in window |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| m12s11 | 13.00 | 11.059 | 39.88 | 12.475 | 6.1931 | 5.159e-12 | 0.01907 |
| m12s29 | 13.25 | 12.473 | 46.43 | 12.756 | 3.4317 | 6.452e-12 | 0.0237 |
| m16s11 | 13.00 | 29.733 | 89.79 | 24.887 | 7.282 | 6.423e-12 | 0.01771 |
| m16s29 | 12.75 | 27.524 | 78.29 | 21.249 | 3.6059 | 1.566e-11 | 0.01309 |
| h12s11 | — | 0 | 1 | 0.057785 | 0.0078221 | 3.708e-14 | 0 |

<details>
<summary>Six linear controls</summary>

<!-- replay: python3 check.py rows/v7/linear -->

| Case | N | Growth / Ω | Relative mode error | Max face diagnostic |
| --- | ---: | ---: | ---: | ---: |
| channel | 8 | 0.6649058 | 0.170671 | 1.45e-17 |
| channel | 16 | 0.7369503 | 0.0329313 | 1.65e-17 |
| channel | 32 | 0.7479729 | 0.00639683 | 2.06e-17 |
| boost | 16 | 0.7369503 | 0.0329313 | 1.72e-17 |
| half | 16 | 0.7369503 | 0.0329313 | 1.63e-17 |
| stable | 32 | — | 0.0410558 | 1.72e-17 |

Order 2.369. Rate changes with half steps 2.55e-10 and boost 5.74e-13.
Linear controls pass.

</details>

<details>
<summary>Short run diagnostics</summary>

<!-- replay: python3 diagnostics.py v7 -->

| Recorded quantity | Six linear runs | Five short runs |
| --- | ---: | ---: |
| Lowest density | 1 | 0.6968 |
| Lowest pressure | 0.8187 | 0.3131 |
| Largest local field magnitude | 0.1541 | 4.598 |
| Largest RMS cleaning scalar | 1.454e-10 | 0.7684 |
| Centred divergence times h | 1.383e-17 | 8.049e-16 |
| Peak face divergence times h | 2.062e-17 | 0.0008019 |
| Relative RMS face diagnostic | 4.245e-17 | 0.002529 |
| Largest budget residual | 4.219e-15 | 1.137e-13 |
| Mean field error | 7.91e-15 | 5.168e-14 |
| Net gravitational impulse | 3.27e-28 | 6.826e-18 |
| Gravity work identity residual | 3.021e-27 | 2.361e-10 |
| Gravitational work | 1.331e-21 | 0.0004718 |
| Heat removed | 0.2719 | 10.05 |
| Radial boundary work | 2.517e-09 | 99.33 |
| Orbital work | 1.865e-17 | 0.002055 |

</details>

<details>
<summary>Full run extrema, including both divergence operators and the gravity identity</summary>

<!-- replay: python3 diagnostics.py v7 full -->

| Recorded quantity | Four magnetic runs | Hydrodynamic control |
| --- | ---: | ---: |
| Lowest density | 0.5059 | 0.8037 |
| Lowest pressure | 0.3131 | 0.001718 |
| Largest local field magnitude | 12.46 | 0 |
| Largest RMS cleaning scalar | 3.914 | 0 |
| Centred divergence times h | 1.776e-15 | 0 |
| Peak face divergence times h | 0.291 | 0 |
| Relative RMS face diagnostic | 0.02439 | 0 |
| Largest budget residual | 1.566e-11 | 3.708e-14 |
| Mean field error | 5.168e-14 | 0 |
| Net gravitational impulse | 6.826e-18 | 5.412e-19 |
| Gravity work identity residual | 2.763e-08 | 4.871e-11 |
| Gravitational work | 0.003061 | 0.0005563 |
| Heat removed | 747 | 5.985 |
| Radial boundary work | 765.8 | 0.0003471 |
| Orbital work | 0.09116 | 6.275e-05 |

</details>

<details>
<summary>Four blocks, standard deviations, control and original verdict</summary>

<!-- replay: python3 check.py saturation rows/v7 -->

~~~text
| Case | N | Seed | End or stop Ωt | Last sample | Min density | Min pressure | Last E | Last y fraction |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| turbulent | 12 | 11 | 10 complete | 10.00 | 0.776 | 0.391 | 3.1334 | 1.03e-08 |
| turbulent | 12 | 29 | 10 complete | 10.00 | 0.776 | 0.39 | 3.1226 | 1.05e-08 |
| turbulent | 16 | 11 | 10 complete | 10.00 | 0.697 | 0.313 | 6.1815 | 4.22e-09 |
| turbulent | 16 | 29 | 10 complete | 10.00 | 0.697 | 0.313 | 6.2171 | 2.1e-09 |
| hydro | 12 | 11 | 10 complete | 10.00 | 0.993 | 0.368 | 0 | 0 |
m12s11
Peak E / initial E 145537 at 13.00
Maximum relative RMS face diagnostic in window 0.0190662
Late / early E 0.663994
Late / early Maxwell 0.528934
Run checks pass
Interval    E    Maxwell    total stress    y fraction    stress / pressure
block 1 0.471431 0.374771 0.470361 0.530888 0.0278385
block 2 0.538644 0.435947 0.640245 0.304658 0.0794902
block 3 0.481879 0.304883 0.418942 0.361471 0.0550844
block 4 0.188805 0.123933 0.173363 0.559564 0.0362624
mean 0.42019 0.309883 0.425728 0.439145 0.0456096
block standard deviation 0.157058 0.135037 0.192997 0.125217 0.0229125
m12s29
Peak E / initial E 164139 at 13.25
Maximum relative RMS face diagnostic in window 0.0237038
Late / early E 3.67302
Late / early Maxwell 5.61078
Run checks FAIL
Failed half-window ratio for E
Failed half-window ratio for Maxwell
Interval    E    Maxwell    total stress    y fraction    stress / pressure
block 1 0.0838404 0.040331 0.0464544 0.728068 0.00254161
block 2 0.0915149 0.0482615 0.0604813 0.40017 0.00836077
block 3 0.251325 0.187823 0.25532 0.434055 0.0664462
block 4 0.392758 0.30925 0.444309 0.347615 0.147076
mean 0.20486 0.146416 0.201641 0.477477 0.0249132
block standard deviation 0.147148 0.127956 0.187775 0.170804 0.0671596
m16s11
Peak E / initial E 375721 at 13.00
Maximum relative RMS face diagnostic in window 0.0177123
Late / early E 0.679027
Late / early Maxwell 0.639913
Run checks pass
Interval    E    Maxwell    total stress    y fraction    stress / pressure
block 1 0.231834 0.158447 0.202227 0.456839 0.00597786
block 2 0.787516 0.614581 0.767473 0.494971 0.0481338
block 3 0.413099 0.289829 0.373765 0.454779 0.040831
block 4 0.279067 0.204842 0.263567 0.55289 0.0487185
mean 0.427879 0.316925 0.401758 0.48987 0.024978
block standard deviation 0.251751 0.20576 0.253929 0.0458984 0.0202783
m16s29
Peak E / initial E 347797 at 12.75
Maximum relative RMS face diagnostic in window 0.0130882
Late / early E 0.527535
Late / early Maxwell 1.35144
Run checks pass
Interval    E    Maxwell    total stress    y fraction    stress / pressure
block 1 0.562626 0.106447 0.100433 0.791574 0.00329124
block 2 0.332624 0.0694646 0.0616481 0.808328 0.00514458
block 3 0.192298 0.046026 0.0446985 0.818996 0.00923613
block 4 0.279978 0.191708 0.261608 0.574413 0.110279
mean 0.341882 0.103411 0.117097 0.748328 0.00942236
block standard deviation 0.158136 0.0639034 0.099125 0.116491 0.052253
Hydrodynamic stress -6.21785e-07, control checks pass
Absolute control stress 6.21785e-07 against 0.0403282 pass
Fine / coarse energy 1.23152 (0.38488 / 0.312525) pass
Fine / coarse stress / pressure 0.487791 (0.0172002 / 0.0352614) FAIL
Saturation checks FAIL.
~~~

</details>

## Integrated periodic reference

We retain the periodic version 4 update and the corrected thermal sum.
It is the only one of the four magnetic discretisations to meet both
time comparisons for each of the four runs. Its grid comparisons remain
failed. This is a conservative choice for further experiments. It
does not qualify a turbulent stress for production use.

<details>
<summary>Extrema of the corrected reference histories</summary>

<!-- replay: python3 diagnostics.py reference full -->

| Recorded quantity | Four magnetic runs | Hydrodynamic control |
| --- | ---: | ---: |
| Lowest density | 0.5245 | 0.8037 |
| Lowest pressure | 0.309 | 0.001718 |
| Largest local field magnitude | 12.89 | 0 |
| Largest RMS cleaning scalar | 3.874 | 0 |
| Centred divergence times h | 1.943e-15 | 0 |
| Peak face divergence times h | 0.3196 | 0 |
| Relative RMS face diagnostic | 0.02573 | 0 |
| Largest budget residual | 1.937e-11 | 3.708e-14 |
| Mean field error | 5.168e-14 | 0 |
| Net gravitational impulse | 4.868e-18 | 5.412e-19 |
| Gravity work identity residual | 1.601e-08 | 4.871e-11 |
| Gravitational work | 0.00318 | 0.0005563 |
| Heat removed | 764.9 | 5.985 |
| Radial boundary work | 788 | 0.0003471 |
| Orbital work | 0.08153 | 6.275e-05 |

</details>

<details>
<summary>Integrated comparison with the unchanged reducer</summary>

<!-- replay: python3 check.py saturation rows/reference -->

~~~text
| Case | N | Seed | End or stop Ωt | Last sample | Min density | Min pressure | Last E | Last y fraction |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| turbulent | 12 | 11 | 10 complete | 10.00 | 0.777 | 0.386 | 3.3163 | 2.29e-09 |
| turbulent | 12 | 29 | 10 complete | 10.00 | 0.777 | 0.386 | 3.3101 | 3.12e-09 |
| turbulent | 16 | 11 | 10 complete | 10.00 | 0.689 | 0.309 | 6.4817 | 5.79e-08 |
| turbulent | 16 | 29 | 10 complete | 10.00 | 0.689 | 0.309 | 6.5118 | 1.72e-08 |
| hydro | 12 | 11 | 10 complete | 10.00 | 0.993 | 0.368 | 0 | 0 |
m12s11
Peak E / initial E 171302 at 13.25
Maximum relative RMS face diagnostic in window 0.0256833
Late / early E 0.752716
Late / early Maxwell 1.2347
Run checks pass
Interval    E    Maxwell    total stress    y fraction    stress / pressure
block 1 0.164877 0.0536479 0.0439898 0.662896 0.0024249
block 2 0.0829212 0.0145243 0.0173473 0.683219 0.00247429
block 3 0.113119 0.0494825 0.0592465 0.67287 0.0199979
block 4 0.0734033 0.0346899 0.0421995 0.623473 0.025783
mean 0.10858 0.0380862 0.0406958 0.660615 0.00547147
block standard deviation 0.0411734 0.0176894 0.0173435 0.0261142 0.0120356
m12s29
Peak E / initial E 174953 at 13.50
Maximum relative RMS face diagnostic in window 0.0218827
Late / early E 0.606383
Late / early Maxwell 0.839059
Run checks pass
Interval    E    Maxwell    total stress    y fraction    stress / pressure
block 1 0.239341 0.0592335 0.0653248 0.743042 0.00354293
block 2 0.21028 0.062373 0.0732333 0.755198 0.00978313
block 3 0.152351 0.0443937 0.0554449 0.780785 0.0162937
block 4 0.120292 0.0576414 0.0702853 0.668114 0.038872
mean 0.180566 0.0559104 0.0660721 0.736785 0.00848854
block standard deviation 0.0540572 0.00792545 0.00780022 0.0484078 0.0154056
m16s11
Peak E / initial E 398051 at 13.00
Maximum relative RMS face diagnostic in window 0.0190755
Late / early E 1.14596
Late / early Maxwell 1.12846
Run checks pass
Interval    E    Maxwell    total stress    y fraction    stress / pressure
block 1 0.136079 0.0889424 0.114885 0.559646 0.00318788
block 2 0.433674 0.314474 0.397857 0.451751 0.0271052
block 3 0.331583 0.232848 0.297971 0.526981 0.0386739
block 4 0.321329 0.22239 0.291285 0.497065 0.0623271
mean 0.305666 0.214664 0.275499 0.508861 0.0174659
block standard deviation 0.123912 0.0933781 0.117647 0.0458553 0.0246012
m16s29
Peak E / initial E 366689 at 12.75
Maximum relative RMS face diagnostic in window 0.0179405
Late / early E 0.790845
Late / early Maxwell 0.698766
Run checks pass
Interval    E    Maxwell    total stress    y fraction    stress / pressure
block 1 0.334431 0.239079 0.314086 0.499238 0.00935694
block 2 0.316695 0.243523 0.322082 0.495386 0.0227074
block 3 0.266866 0.170469 0.200543 0.562238 0.0287361
block 4 0.248074 0.166757 0.210642 0.57295 0.0558959
mean 0.291517 0.204957 0.261838 0.532453 0.0179039
block standard deviation 0.0407043 0.042033 0.0651598 0.0408426 0.0195686
Hydrodynamic stress -6.21785e-07, control checks pass
Absolute control stress 6.21785e-07 against 0.00813916 pass
Fine / coarse energy 2.06533 (0.298591 / 0.144573) FAIL
Fine / coarse stress / pressure 2.53365 (0.0176849 / 0.00698) FAIL
Saturation checks FAIL.
~~~

</details>

## Replay and provenance

Use Python 3 in this directory. The audit checks the build identifiers,
receipts, hashes, stored failure records, restart inputs and measured
verdicts. A failed physical limit gives exit status 1 from the verdict
command. Incomplete evidence gives status 2. A passing archive audit can
therefore preserve an unsuccessful experiment.

~~~sh
python3 -B audit.py
python3 -B heat.py
python3 -B modes.py
python3 -B tables.py
python3 -B tables.py paper
python3 -B sampling.py
python3 -B test_check.py
python3 -B check.py saturation rows/v5
python3 -B check.py saturation rows/v6
python3 -B check.py saturation rows/v7
python3 -B check.py saturation rows/reference
~~~

With Matplotlib run `python3 -B comparison.py`, `python3 -B plot.py v5`
and `python3 -B plot.py v6` or `v7`. With the original sealed files and NumPy,
`python3 -B fields.py v6 DIRECTORY endpoints.json` recomputes the
endpoint record. DIRECTORY contains pilots and extensions subdirectories
with files named m12s11.bin, m12s29.bin, m16s11.bin, m16s29.bin and
h12s11.bin. The corresponding records for v4, v5, v7, reference and heat use the same
layout. Heat includes only m16s29. The public rows preserve digests
and reduced quantities without distributing the binary checkpoints.
