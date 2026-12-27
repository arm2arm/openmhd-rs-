# The sheet with radial pressure support

## Through Ωt = 6

All twelve [registered runs](TRAJECTORIES.md) passed their first
release on 27 December 2026 UTC. This releases the next length.
The [original late failures](../extended/RESULTS.md#through-ωt--18)
occurred after this interval. They remain unresolved.

The five [library checks](controls/provenance.json) passed, including
the static Fourier and Coriolis balance tests and the fallback when
a pressure prediction is invalid. The [example and reader controls](rows/provenance.json)
passed 16 Rust and six Python checks. The independent [radial
measurements](ridges.py) passed [six more controls](ridge-controls/provenance.json).
The trajectories used the Linux release at `3a8edee14d`. The two
readers were staged separately from their hashed Python files.

The [six-unit histories](through-6.json) contain 32,829 attempts,
32,817 accepted steps, 4,620 full stress samples and 72 integrated
work records. The largest absolute closure errors per area were 9.46 × 10⁻¹⁵
for peculiar energy and 9.87 × 10⁻¹⁵ or less in the lab frame. Closure measures agreement
between the work records and the measured energy change. The
residual against the sampled shear power is a separate comparison.

| Intervals per unit | Largest pressure discrepancy | Largest absolute residual / cooling | Failed windows of 84 |
| ---: | ---: | ---: | ---: |
| 16 | 0.00111828 | 0.076593 | 4 |
| 32 | 0.00027959 | 0.075904 | 0 |
| 64 | 0.00006898 | 0.075695 | 0 |

At 16 intervals per unit the four γ = 2 leading histories again
missed the pressure bound in [4,5]. The peak absolute residual at
64 intervals per unit occurred in [5,6] on the γ = 5/3 shifted
phase with starting cap 1/256. It increased from the earlier
overall maximum of 7.158% of cooling to 7.570%. The first six
units do not demonstrate improvement in that measure.

At Ωt = 6 the [radial density profiles](ridges-6.json) remain
broad. Across both caps the maximum column means are 1.03057 at
γ = 2 and 1.01991 at γ = 5/3. Every column exceeds half of its
own profile's peak. A connected half-peak width is therefore
undefined. The interpolated half-contrast widths are 30.05 and
30.46 columns, respectively. Neither the old nor the new profile
at this time can establish the width of a late contracting ridge.

## Through Ωt = 12

The [twelve longer histories](through-12.json) repeated their six-unit
prefixes exactly. Each of the 180 windows passed at both 32 and 64
samples per unit. The four coarsest pressure misses recur in [4,5].
No new maximum replaced the 7.57% peak residual at the finest sampling
rate. Across 91,197 attempts, 91,185 accepted steps, 9,228 stress
samples and 144 integrated work records, the largest absolute closure
error in peculiar energy was 1.22 × 10⁻¹⁴ per area or less.
The corresponding lab-frame discrepancy was 1.39 × 10⁻¹⁴ or less.

All 16 transport screens for [6,12] passed as diagnostics. For the
unshifted leading wave at cap 1/512 and 64 samples per unit the measured
α was 0.009608 versus a steady prediction of 0.011111 for γ = 2,
and 0.018110 versus 0.020000 for γ = 5/3. These finite windows cannot
establish stationarity. The [original radial energy failures](../extended/RESULTS.md)
occurred later. The next group tests that same interval.

### Radial concentration at 12

The [surface density profiles](ridges-12.json) now have separate
half-peak crossings. At 1/512 the effect of radial pressure support
changes sign with the equation of state. The peak drops by 0.41%
for γ = 2 but rises by 0.87% for γ = 5/3. Widths below are interpolated
in columns on the same 128-column mesh. The two starting caps agree
to within 0.00002 columns for each half-peak width.

| γ | Pressure support | Peak column mean | Half-peak width | Half-contrast width |
| --- | --- | ---: | ---: | ---: |
| 2 | Original | 3.18651 | 9.08678 | 7.44130 |
| 2 | Balanced | 3.17352 | 9.15938 | 7.58367 |
| 5/3 | Original | 1.88206 | 22.13737 | 11.55513 |
| 5/3 | Balanced | 1.89850 | 21.38714 | 11.43760 |

## Replay

From this directory, use the receipts for the corresponding
release. The [roadmap replay](../../../roadmap-20261227/replay_recent.py)
reconstructs that exact manifest from the archived subgroups
when later rows have been added.

    python3 -B balanced.py rows --through 6
    python3 -B ridges.py rows --through 6
    python3 -B balanced.py rows --through 12
    python3 -B ridges.py rows --through 12
