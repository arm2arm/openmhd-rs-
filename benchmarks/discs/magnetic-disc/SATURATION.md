# A channel breaks up, but transport depends on grid spacing

26 December 2026 · [Setup and linear tests](README.md) · [Registered limits](PROTOCOL.md#nonlinear-test) · [Solver revisions](REVISION.md) · [Heat correction and further trials](RECOVERY.md)

**Version 4 fails the saturation test.** All four magnetic runs and the control
without a field reached Ωt = 60. Each magnetic case developed variation
along the orbit and transported angular momentum outwards in all four
intervals. The two grids disagree and both fine runs exceed the energy
residual limit. The earlier linear growth test still passes.

![Magnetic energy, variation along the orbit, gas pressure and stress from the five measured runs](transport.png)

In an [accounting-only repeat](rows/heat/) of N = 16, seed 29, the
peak energy residual fell from 1.265 × 10⁻⁹ to 1.937 × 10⁻¹¹.
All 241 physical samples and both endpoint cell payloads are unchanged.
Run `python3 -B heat.py` to check the comparison against the archived
rows and hashes. The figures and verdict below retain the original
accounting and resolution failures.

## Which checks failed?

- Averaging the two seeds on each grid, the fluctuation magnetic energy E
  increases from 0.14457 to 0.29859. The fine-to-coarse ratio is **2.065**.
  The mean stress divided by mean pressure increases from 0.00698 to
  0.01768, a factor **2.534**. The allowed range was 0.5 to 2 for each.
- The largest absolute energy budget residuals on the fine mesh are
  **1.148 × 10⁻⁹** at Ωt = 51.25 and **1.265 × 10⁻⁹** at Ωt = 44.75.
  The limit is 10⁻⁹ in box units after accounting for the sources.
  Both coarse cases and the control stay within it. No tolerance changed.
- Pressure falls by a factor of about four to five between the two
  halves of the averaging window. Even in runs with persistent Maxwell
  stress the ratio to pressure changes substantially. This experiment
  gives no stationary or converged stress to use in a disc model.

## What survives the initial growth?

The gas orbits in the [unstratified box](PROTOCOL.md#system) with
sliding radial boundaries, periodic vertical and azimuthal boundaries,
net vertical field, periodic volume gravity and thermal cooling with
β = 10. The early channel has nearly no azimuthal structure at Ωt = 10.
Its energy peaks at 12.75–13.50, then falls as modes with nonzero
azimuthal wavenumber grow. This measures loss of channel symmetry.
It does not identify a particular secondary instability.

For each seed the 160 samples in 20 < Ωt ≤ 60 form four disjoint
blocks of 40. The mean fractions varying in y range from 45.2% to
78.1% across the 16 blocks, above the required 10%. The Maxwell stress
and the sum of Maxwell and Reynolds stress are positive in every block.
Each run meets the late-to-early ratio limits for E and Maxwell stress.
The absolute stress in the unmagnetized control is 6.22 × 10⁻⁷, below
20% of the smaller coarse magnetic mean. All averages below use the
[registered definitions](PROTOCOL.md#nonlinear-test). The two grids have
12 and 16 cells per initial vertical wavelength, respectively.

<!-- replay: python3 diagnostics.py transport -->

| Grid | Seed | E | Maxwell | Total stress | Stress / pressure | Varying in y | Late / early E | Late / early Maxwell |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 24² × 12 | 11 | 0.10858 | 0.038086 | 0.040696 | 0.0054715 | 66.1% | 0.7527 | 1.235 |
| 24² × 12 | 29 | 0.18057 | 0.05591 | 0.066072 | 0.0084885 | 73.7% | 0.6064 | 0.8391 |
| 32² × 16 | 11 | 0.30567 | 0.21466 | 0.2755 | 0.017466 | 50.9% | 1.146 | 1.128 |
| 32² × 16 | 29 | 0.29152 | 0.20496 | 0.26184 | 0.017904 | 53.2% | 0.7908 | 0.6988 |

| Run | First peak time | Peak E | Peak pressure | Early pressure | Late pressure | Largest budget residual | Largest RMS face ratio in window |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| m12s11 | 13.25 | 13.017 | 46.46 | 12.576 | 2.2997 | 3.103e-10 | 0.02568 |
| m12s29 | 13.50 | 13.295 | 47.16 | 12.962 | 2.6055 | 2.838e-10 | 0.02188 |
| m16s11 | 13.00 | 31.5 | 97.68 | 25.358 | 6.1891 | 1.148e-09 | 0.01908 |
| m16s29 | 12.75 | 29.019 | 88.29 | 23.876 | 5.3736 | 1.265e-09 | 0.01794 |
| h12s11 | — | 0 | 1 | 0.057785 | 0.0078221 | 4.539e-12 | 0 |

Early and late here mean (20, 40] and (40, 60]. The peak in E is sought
before 20. The pressure maximum and budget residual use the full run.

## Independent checks

The [centred and arithmetic-face operators](README.md#diagnostics)
are distinct. Across the four magnetic runs, the maximum centred
divergence times h is 1.94 × 10⁻¹⁵. The peak local arithmetic-face
value times h is 0.320. The registered face limit of 0.1 applies to
the RMS value divided by RMS field during the averaging window. Its
largest value is 0.0257. The table covers the complete histories.

<!-- replay: python3 diagnostics.py full -->

| Recorded quantity | Four magnetic runs | Hydrodynamic control |
| --- | ---: | ---: |
| Lowest density | 0.5245 | 0.8037 |
| Lowest pressure | 0.309 | 0.001718 |
| Largest local field magnitude | 12.89 | 0 |
| Largest RMS cleaning scalar | 3.874 | 0 |
| Centred divergence times h | 1.943e-15 | 0 |
| Peak face divergence times h | 0.3196 | 0 |
| Relative RMS face diagnostic | 0.02573 | 0 |
| Largest budget residual | 1.265e-09 | 4.539e-12 |
| Mean field error | 5.168e-14 | 0 |
| Net gravitational impulse | 4.868e-18 | 5.412e-19 |
| Gravity work identity residual | 1.601e-08 | 4.871e-11 |
| Gravitational work | 0.00318 | 0.0005563 |
| Heat removed | 764.9 | 5.985 |
| Radial boundary work | 788 | 0.0003471 |
| Orbital work | 0.08153 | 6.275e-05 |

We matched the input of each continuation byte for byte to its pilot
checkpoint and checked the repeated sample at Ωt = 10. The [manifest](rows/v4/manifest.json)
records their hashes. Independently, at Ωt = 10 and 60, we reconstructed
the field from the saved potentials by centred differences with integer
shear shifts. A Fourier sum over nonzero y modes gives the fraction varying
along the orbit. This check and the independent reductions of energy,
pressure, stresses and extrema agree with the printed samples to within
6 × 10⁻¹³ in absolute value. The original and expanded window reducers
and a third array reduction give the same failed verdict. This checks
the reductions, without establishing convergence of the evolution.
The raw checkpoints are outside the public archive.

## Replay

Run `python3 -B audit.py` to verify the archived executions, including
the rejected versions. Run `python3 -B plot.py` with Matplotlib to draw
the figure. The following command exits with status 1 for the recorded
scientific failure. The first table refers only to the initial pilots.
The grouped failure message for the two fine runs refers to energy
conservation. The mean field, positivity and centred divergence pass.

<!-- replay: python3 check.py saturation rows/v4 -->

```text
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
Run checks FAIL
Failed budgets, mean field, centred divergence and positivity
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
Run checks FAIL
Failed budgets, mean field, centred divergence and positivity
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
```
