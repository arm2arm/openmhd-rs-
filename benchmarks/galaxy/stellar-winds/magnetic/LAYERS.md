# Vertical resolution and horizontal spacing

Registered 27 December 2026 after the [two failed full-mesh checks](SUPPORT.md).
The owner agreed to keeping the fivefold collisionless sample and both
feedback prescriptions while redesigning the gas mesh. Preserve the same
compact potential, physical scale lengths of 9 kpc and 125 pc and the
0.1 μG toroidal peak. Keep all [old results](README.md) on record.

## First local question

Can a fine vertical spacing represent the field with fewer cells in the
disc plane? At the same radius and with the same method as the [local
ladder](PATCH.md), cross 40, 60, 80 and 100 pc horizontal spacing with 5
and 10 pc vertical spacing. Each patch has 16 × 16 columns. Use enough
vertical layers to cover ±150 pc plus six extra layers on either side.
Use the same full-volume centroid fit, central four horizontal spacings,
vertical cut, immediate neighbours and two independent divergence operators.
Use the original compact vertical potential only.

For each of these eight choices run three independent cases.

* **regular** uses centred sites in the rectangular lattice.
* **columns** moves each column by at most 10% of its in-plane spacing
  in each horizontal direction. Each vertical line stays straight. The
  z positions are fixed.
* **perturbed** moves every site independently by at most 10% of the
  vertical spacing in each of the three directions. This small departure
  from exact layering tests the sensitivity to alignment. It cannot
  establish robustness during differential rotation.

Use the original deterministic stream. Draw in x, y, z order for the
perturbed layout, and once per column in x, y order for columns. Reuse
the original fixed, nonperiodic synthetic gas with γ = 5/3 and code
density and pressure one. Each job is a geometric measurement at time zero.

Apply the same limits as the isotropic patch, including peak error at
most 1%, relative volume-weighted vector L1 at most 0.1, magnetic energy
ratio between 0.9 and 1.1 and both integrated divergence ratios at most
0.1. Reject a missing, singular or overfull stencil. A spacing pair must
pass in all three layouts to advance. Among passing choices, prefer the
largest nominal volume. Preserve every failed measurement. An isotropic
control, a repeated-column check and the original source controls on
REANA precede the 24 separate jobs, each with one CPU and thread, 4 GiB
and serial native libraries.

This local study alone cannot select a production mesh. A revised
whole-box setup also needs mass, metal, momentum and energy accounting,
unchanged collisionless initial states, atmospheric resolution and
leakage checks, complete owner maps, magnetic coupling gates and matched
nonmagnetic controls before either magnetic galaxy evolves.

## Results

All four choices with 5 pc vertical spacing pass on all three layouts.
Every 10 pc choice fails on the independently perturbed cells. In the
40 × 10 pc case the measured peak is 0.0989953 μG, just below the lower
limit of 0.099 μG. The verdict uses the full recorded precision.

<!-- replay: python3 layers_report.py -->

| xy × z (pc) | Layout | Peak (μG) | Vector L1 | Energy ratio | Gradient L1 | Face L1 | Local screen |
|:---|:---|---:|---:|---:|---:|---:|:---|
| 40 × 5 | regular | 0.0998851 | 0.009412 | 0.9922 | 0.000587 | 0.000587 | pass |
| 40 × 5 | columns | 0.0997846 | 0.02664 | 0.97907 | 0.0027 | 0.00269 | pass |
| 40 × 5 | perturbed | 0.0996538 | 0.04497 | 0.96854 | 0.0466 | 0.0112 | pass |
| 40 × 10 | regular | 0.099633 | 0.0396 | 0.97757 | 0.00335 | 0.00335 | pass |
| 40 × 10 | columns | 0.0994514 | 0.06838 | 0.9519 | 0.0121 | 0.012 | pass |
| 40 × 10 | perturbed | 0.0989953 | 0.08946 | 0.93274 | 0.0637 | 0.0147 | FAIL |
| 60 × 5 | regular | 0.0998383 | 0.01443 | 0.98822 | 0.00073 | 0.00073 | pass |
| 60 × 5 | columns | 0.0998159 | 0.02569 | 0.98 | 0.00275 | 0.00279 | pass |
| 60 × 5 | perturbed | 0.099518 | 0.06223 | 0.95797 | 0.0449 | 0.0131 | pass |
| 60 × 10 | regular | 0.0995445 | 0.05244 | 0.96483 | 0.00462 | 0.00462 | pass |
| 60 × 10 | columns | 0.0993133 | 0.07745 | 0.94053 | 0.0105 | 0.0102 | pass |
| 60 × 10 | perturbed | 0.0988592 | 0.1059 | 0.92497 | 0.107 | 0.0194 | FAIL |
| 80 × 5 | regular | 0.0998265 | 0.01122 | 0.99026 | 0.000415 | 0.000415 | pass |
| 80 × 5 | columns | 0.0997125 | 0.02839 | 0.9771 | 0.00179 | 0.00181 | pass |
| 80 × 5 | perturbed | 0.0993653 | 0.07427 | 0.94576 | 0.0489 | 0.0145 | pass |
| 80 × 10 | regular | 0.0995375 | 0.03825 | 0.97102 | 0.00234 | 0.00234 | pass |
| 80 × 10 | columns | 0.0989885 | 0.09251 | 0.92678 | 0.00828 | 0.00827 | FAIL |
| 80 × 10 | perturbed | 0.0986678 | 0.1389 | 0.91556 | 0.143 | 0.0277 | FAIL |
| 100 × 5 | regular | 0.0996673 | 0.02343 | 0.98065 | 0.000511 | 0.000511 | pass |
| 100 × 5 | columns | 0.099683 | 0.02601 | 0.97873 | 0.00176 | 0.00181 | pass |
| 100 × 5 | perturbed | 0.099096 | 0.08491 | 0.9368 | 0.0484 | 0.0146 | pass |
| 100 × 10 | regular | 0.0990068 | 0.07899 | 0.94279 | 0.00329 | 0.00329 | pass |
| 100 × 10 | columns | 0.0990758 | 0.08599 | 0.93253 | 0.009 | 0.00899 | pass |
| 100 × 10 | perturbed | 0.098387 | 0.1645 | 0.89155 | 0.135 | 0.0301 | FAIL |

4 of 8 spacings pass all three layouts. The largest passing volume has 100 × 5 pc spacing.

The selected test spacing is therefore 100 pc in each horizontal
direction and 5 pc vertically. At this spacing the perturbed peak is
0.099096 μG and the vector error is 8.49%. Both have little margin.
A perturbation here is at most 0.5 pc per coordinate. A moving disc
can develop much larger departures. Only a narrow cut through the
peak has been measured, with no density stratification or atmosphere.

### Reproduction

The release driver at `f2b89a197d69af07fc4a0b50a38a9488c6bad4b8`
has SHA-256 `65b21ae65f03b82be8f8066d41ce493594f65e8dbf25556e6d9cc19643c6ad90`.
All [14 initial controls](layers/controls.json) passed before the
24 separate REANA workflows `oc3-maglayerf2b89a1-LAYOUT-XY-Z.1`.
Invoke `wind-disc magnetic-layers LAYOUT XY Z` with integer pc. The
[receipts and measurements](layers/) include both divergence operators,
their maxima and analytic controls. Every measurement completed with exit
status zero. The [replay](layers_report.py) applies the registered limits.
