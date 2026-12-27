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
work records. The largest absolute closure error in the signed
decomposition was 9.46 × 10⁻¹⁵ per area. Closure measures agreement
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

## Replay

From this directory, the first two commands use the receipts for
the six-unit release. The [roadmap replay](../../../roadmap-20261227/replay_recent.py)
reconstructs that exact manifest from the archived subgroups
when later rows have been added.

    python3 -B balanced.py rows --through 6
    python3 -B ridges.py rows --through 6
