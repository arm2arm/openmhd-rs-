# Gravity, compression and the location of the gas front

29 December 2026 UTC. **Items 5 and 6 remain open.** On the original
softened sheet we can now integrate through the previously stalled step
with compatible work and positive pressure. The joint shock test still
rejects every frame. In a separate cold, fixed-mass calculation the
new pressure law removes most of the excess heat before crossing.
The early gas front is still **47.82% too far out** against 30%.
The archived 3D runs retain all their failures. No 128³ run was made.

[Replay instructions](REPLAY.md) and [75 REANA records](provenance.json)
identify the three builds, controls, outputs and resource checks.
The comparisons below use binary64, periodic boundaries, γ = 5/3 and
16% gas. The two initial waves, force kernels and clocks differ.

## The softened sheet reaches a = 0.625

The [strain solve](../../../coupled-box/material/crossing/strain/RESULTS.md)
stopped at step 346 on 128 layers with clock 384. Its velocity change
was 7.2 × 10⁻¹³ at trial 32. The [registered mixer](PROTOCOL.md) combines
two relaxed gas iterates after trial 15. The same step took **17 trials**
and the change was **5.8564 × 10⁻¹⁴**. We still require the undamped
maximum across both species ≤5 × 10⁻¹³, accept the full candidate and
allow at most 32 trials. No change to force, pressure, clock or defaults.

[Independent replay](mixed.json) checked all 1,536 accepted steps
including both force quadratures and local work. For each run, both
earlier endpoints reproduced the archived bytes after restoring the
header and end marker. This retains the pre-fold heat excess of
0.532% at 64 and 0.039% at 128 over the smooth solve at END 98,
against 8.950% and 2.494% with local stress.

| Layers / clock | Max trials | Final heat / adiabat | Central density | Central pressure | Central K/K₀ | Pressure variation / single peak |
|---|---:|---:|---:|---:|---:|---:|
| 64 / 384 | 16 | 1.65703 | 0.57903 | 0.00109658 | 1.001953 | 1.00000 |
| 128 / 384 | 19 | 1.57201 | 0.56788 | 0.00105980 | 1.000226 | 1.07887 |
| 128 / 768 | 16 | 1.57214 | 0.56847 | 0.00106165 | 1.000237 | 1.05893 |

Across all three histories, the largest absolute net momentum was
9.17 × 10⁻¹⁹, impulse error 3.04 × 10⁻¹⁷, local work error
1.46 × 10⁻¹⁹ and mechanical residual 2.48 × 10⁻¹⁸.
The smallest step entropy ratio was 0.9999999999999994. Positive
widths, masses, pressures, cumulative entropy and reflection passed
the [original tests](../../../coupled-box/material/crossing/refine/PROTOCOL.md).
The 128 / 384 summed expansion residual was −4.36025 × 10⁻¹⁰.
This is separate from stepwise mechanical closure.

For each side separately the first separated samples were at
a = 0.61026, 0.53648 and 0.53584 in table order. Of 188, 188 and 375
frames after a = 0.4, respectively, 177, 123 and 245 lacked separated
flanks. The other 11, 65 and 130 were incompatible with the jump.
On the original common physical intervals both 128 clocks gave 170
without flanks and 18 incompatible out of 188, for either entropy
average. The common coarse group in mixed.json is the historical
relaxed reference. The native 64 row above is the new strain solve.
The final maximum absolute differences on nested gas intervals for
density and mean log K were 0.03630 and 0.4840 on doubling the grid,
0.001097 and 0.001028 on doubling the clock. Spatial differences and
the oscillatory pressure at 128 remain concerns.

## What persists in the original 3D calculation

The [reduction](archive.json) of the native 32³ and 64³ half-mass
tables reproduces every stored 64³ profile, including the finer clock
from 6943ebedf. The [third registration](../HALF.md) also missed exact
trial reproduction. The earlier breakdowns and that miss stand.
Each pair below gives the standard and halved time step, in percent.

| a | Density, limit 15 | Heat profile, limit 20 | Dark fold distance, limit 10 |
|---|---:|---:|---:|
| 1.20 | 12.57 / 12.40 | 25.69 / 23.41 | 24.71 / 24.69 |
| 1.35 | 17.69 / 17.43 | 29.19 / 28.13 | 10.82 / 10.94 |
| 1.50 | 17.85 / 17.53 | 20.03 / 18.92 | 6.53 / 6.56 |

On the standard clock the [inner four of 16 mass bins](ARCHIVE.md)
contribute 90.34%, 74.05% and 72.90% of the density error, and
69.09%, 44.88% and 49.54% of the heat error. The two bins straddling
the nearest edge to the reference front mass contribute 12.44%,
27.18% and 22.89% of the heat error. These selections can overlap.
At 1.50 total heat is low by only 0.185%, but the central bin has
23.26 times the reference heat per mass and density 41.50 against
962.24 in units of the mean. The two runs joined 58,761 and 57,068
cells. Preserving mass resolution near the plane is worth testing.

A particle discrepancy already exists before the first merge. At
a = 0.95 the fitted displacement amplitude exceeds the cold analytic
wave by 0.0528% / 0.0551%. RMS residuals are 0.000239 box lengths on
both clocks, and the measured folds are already 0.0000344 / 0.0000345.
After crossing, signed fold offsets are +0.002524 / +0.002523,
+0.002152 / +0.002177 and +0.001902 / +0.001910. The timing and
clock comparison rule out assigning the entire discrepancy to joins
or resolving it by the tested time refinement.

At a = 0.90 thermal energy exceeds pure compression by 0.187% / 0.110%.
The separately owed energies are −5.235% / −5.257% of that same
compression value. At a = 1.00 heat is 2.519 / 3.765 and owed energy
+7.989 / +5.951 in units of 10⁻⁶. The [epoch logs](epochs.txt)
give final open energy / kinetic of 0.000462 / 0.000449, relative
momentum 1.4 × 10⁻¹⁶ / 8.0 × 10⁻¹⁷ and 2 / 401 and 4 / 676
repeats. A small global residual with this ledger cannot establish
local entropy conservation.

## Cold gas on fixed mass intervals

The [independent control](COLD.md) keeps the cold wave and original
4096-layer profile. It uses gas boundaries with inertia and unsmoothed
dark sheets. Pair forces integrate over the fraction of the path on
each side of a crossing. Equal and opposite pressure impulses use
the same secant pressure as the internal work. No transfer, floor,
owed energy or mesh steering enters. Changing the representation,
pressure and force together precludes attributing the difference
from 3D to any one of them.

Across 11 distinct cases and 47,039 accepted steps, the solver used at
most 12 trials, no retries and positive widths and pressure (minimum
pressure 2.086 × 10⁻⁸). The worst step or cumulative fractional entropy
loss was 1.33 × 10⁻¹⁴ or less. Maximum absolute momentum change,
impulse error, potential chain error and mechanical residual were
below 1.42, 3.54, 1.66 and 1.79 times 10⁻¹⁶ respectively. Rust
checked every step. The reader separately checks the saved states
and budgets at the ten epochs. Final open energy relative to kinetic
was at most 3.52 × 10⁻⁷ against 0.02. For example, with curvature
64 / 1, kinetic plus internal increased by 0.01511427792422.
The integrated potential term with kick / drift was −0.01511427792422,
with arithmetic mean scale factor −0.01511428098151.

The [first eight cases](cold.json) failed as a series. At 64 layers
local stress missed all four early heat checks. Subtracting shared
strain still missed 0.80 and 0.90 on both clocks. At 0.90 the excess
fell from 2719.57% to 51.36% against 10%. At 1.20 total heat was high
by 10.39% and 11.17% against 10%. Gas front distance failed at all
three epochs with local stress, and the first two with strain.
At 128 layers the strain excess at 0.90 was 3.16%, while local stress
again failed all four early checks. Both laws at 128 failed total
heat at 1.20 and gas front distance at all three epochs. All tested
grid and clock difference checks passed. These were at most 256
moving points, independent of the failed 3D ladder.

### Subtract the linear part of compression

A minimum over neighbours leaves dissipation even on a linearly
varying compression rate. The [curvature control](CURVATURE.md) uses
only positive excess over their mean. The two old 64-layer outputs
reproduced byte for byte before running this change. At 64 layers
the early excesses were −0.0040%, +0.0964% and +0.5341%.
At 0.95 the excess divided by the reference heat at 1.10 was
+0.00391% against 1%. No gas fell below the cold entropy bound.
The finer clock gave +0.5339% at 0.90.

| Measure, 64 / 1 | 1.20 | 1.35 | 1.50 | Limit |
|---|---:|---:|---:|---:|
| Density (%) | 6.61 | 6.47 | 7.71 | 15 |
| Speed (%) | 0.933 | 0.956 | 0.909 | 2 |
| Heat profile (%) | 9.87 | 13.25 | 11.23 | 20 |
| Entropy (dex) | 0.110 | 0.120 | 0.121 | 0.40 |
| Total heat (%) | +7.31 | +4.87 | +4.47 | ±10 |
| Front mass error | 0.00733 | 0.00394 | 0.00251 | 0.031 |
| Gas front distance (%) | **47.82** | 29.88 | 25.12 | 30 |
| Dark fold distance (%) | 0.273 | 0.150 | 0.207 | 10 |

[Both 64-layer clocks](curvature.json) miss only the gas front
distance at 1.20 among applicable screens. The final jump proxy
is 1.04356 on the standard clock, within 0.85–1.10. All four profile
errors decrease from 32 to 64 at each scored epoch. The largest
clock differences were 1.052 × 10⁻⁵ relative total heat and
1.115 × 10⁻⁶ front mass against 0.03 and 0.016.

The [signed breakdown](distance.json) at 1.20 gives +5.881 percentage
points from centre interpolation, +15.547 from the front mass offset
and +26.391 at fixed mass. Their sum is +47.819, versus +47.817 on
the finer clock. Even removing the first term would leave 41.94%.
The [identity](DISTANCE.md) changes no score. The fixed-mass term
includes the reference's own interpolation. Resolving the width
and velocity structure through this mass interval remains necessary.
The series stops here.

## What still blocks the cosmological calculation

The [nonmagnetic AREPO audit](../../arepo/APERTURES.md) retains 5/7.
At 64³ the native mass gap is 7.74% against 5%, 80.3% of the
absolute difference in dark matter. The temperature gap is 12.94%
against 10%. Fixing both centre and radius leaves 13.11% in temperature.
At common radius about each centre the dense gas temperature difference
alone contributes +2.444 million K to the +2.078 million K total.
The midpoint comparison cannot replace the registered halo definition.

The three failed face-work positivity cases, local entropy failures
with reflected impulses and increased force errors with corrective
impulses [remain on record](../../../coupled-box/RESULTS.md).
No 3D force or mass-transfer update was qualified here. The original
gas front and dark fold need independent spatial checks in the moving
mesh, including physical local heat through mass changes. This work
has no magnetic field, no adaptive clocks and no rank comparison.
It does not qualify cosmological MHD, resolve the independent magnetic
AREPO comparison or open C3.
