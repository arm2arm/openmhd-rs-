# Paired pressure increases early heating and changes the sampled jump

At a = 0.3990756424, just before the cold fold, applying the
dissipative pressure to pairs of material layers raised the excess
thermal energy from **2.494% to 8.906%**. Both calculations retained
128 gas layers and 128 dark matter particles.
The [original 64-layer calculation](../refine/RESULTS.md)
gave 8.950% at clock 384. Changing the support of the stress alone
therefore recovered most of the early heating difference between
the two grids. After the fold, the live motion offset **99.5%**
of the source increase predicted on the original paths. The
apparent jump on native cells disappeared when both calculations
used the same physical intervals.

![Entropy gap and jump ranges on native cells and shared intervals](support.png)

The [plot](plot_support.py) shows the right side at clock 768,
sampled at the epochs of clock 384. For the shared intervals it
uses K = ⟨p⟩/⟨ρ⟩^(5/3). Panel A covers the first 60 shared post-fold
epochs. Panel B shows all 188, including those without usable
flanks. The 64-layer intervals move with the coarse solution.

## Thermal energy before the fold

Each excess below is the total gas internal energy divided by that
of the smooth 128-layer solution at the same clock, minus one.
The central density and pressure use the two central gas intervals
of each solution. They can change width independently. The [first
release](through-98.json) contains 588 accepted intervals over the
two clocks. The two initial states matched the smooth and original
dissipative calculations byte for byte.

| Clock | Original excess | Paired excess | Paired central density change | Paired central pressure change |
| ---: | ---: | ---: | ---: | ---: |
| 384 | 2.49363% | 8.90628% | −8.96054% | −0.20395% |
| 768 | 2.49365% | 8.90634% | −8.96049% | −0.20381% |

## How much of the source change survives the live response?

For K = P/ρ^(5/3), use the mass mean of ΔK/K₀ from the initial
state to the same epoch. The [registered decomposition](PROTOCOL.md#discriminating-measurements)
first changes the dissipation on the recorded paths and then solves
for the new paths. All rows use the discrete endpoint convention.
The [continuous affine work](../budget/affine/RESULTS.md) is a
separate diagnostic.

| Clock | Original 128 | Paired on original paths | Live paired 128 | Original 64 |
| ---: | ---: | ---: | ---: | ---: |
| 384 | 0.01697035 | 0.06746540 | 0.06255442 | 0.06286731 |
| 768 | 0.01697051 | 0.06746601 | 0.06255502 | — |

At clock 384 the direct increase was 0.05049505. Solving again
offset 0.00491098, or 9.73% of that increase. The remaining distance
to the original coarse calculation was 0.00031289. At clock 768
the offset was also 9.73%. This attribution depends on the order
of the comparison. The K source, internal energy and central pressure
are different observables.

## Engineering checks through the first release at a = 0.399076

All [30 Rust](rust-controls/provenance.json) and [nine independent
Python controls](controls/provenance.json) passed before the
[first two workflows](launch-98.json). The [archived trajectories](rows/provenance.json)
use the same executable. Both clocks took at most 14 iterations.
The largest undamped velocity residual was 4.999 × 10⁻¹³ against
5 × 10⁻¹³. The largest normalized pair identity error was
4.79 × 10⁻¹⁶ or less. The maximum absolute mechanical residual
was 6.72 × 10⁻²⁰ or less. The signed expansion residual summed to
−1.3242 × 10⁻¹⁰ and −3.3105 × 10⁻¹¹ on the two clocks.

The two clocks produced 206 and 410 pair intervals with opposite
signs of the child width changes. In 86 and 172 layer intervals,
respectively, contraction received no extra pressure because the
pair did not contract. The sums of child excess energy minus the
merged value were +5.060 × 10⁻¹⁰ and +5.028 × 10⁻¹⁰ in code units.
The pair identity constrains mass-weighted K, allowing these
differences in thermal work. Neither clock had a particle reversal
before this endpoint.

## First reversals and the effect of flank selection

The [next two runs](launch-128.json) reached a = 0.460504. Both
passed the [engineering checks](through-128.json), including every
earlier step byte for byte. Interpolated central particle reversal
occurred at a = 0.43384693 and 0.43384685. In the interval from
step 197 to 256 on clock 384, the direct change in the K source
was +0.038978 and the live response was −0.009404. The original
64-layer result exceeded the paired value by 0.000503.

On each side the native 128-layer samples admitted a common jump
at all 60 boundaries on clock 384 and all 119 on clock 768 after
a = 0.4. This included 25 and 50 samples after particle reversal.
When both clocks used the [same four physical intervals](../refine/WIDTHS.md)
as the 64-layer calculation, entropy ruled out a common jump at
**all 60 shared epochs per side** for both entropy averages.

Overlap is a necessary condition. It does not show that one pair
of gas states satisfies every shock relation simultaneously.
A [later calculation](states/RESULTS.md) found such a pair at every native overlap.
For clock 768 at the 60 shared epochs, the median signed lower bound
on the entropy gap
was −12.36% on the native flanks, +27.13% with the equation of
state on the shared intervals and +27.29% with mean log entropy
on those intervals. A positive gap rules out a jump. A negative
gap alone cannot establish one. With the equation of state the gap
fell at all 36 epochs with a defined value in both versions. The
other 24 original samples lacked separated flanks or compatible jumps.

## Full histories through a = 0.625

The [last two workflows](launch-192.json) passed the same engineering
checks over 384 and 768 steps. Both [full histories](through-192.json)
reproduced the shorter records through both earlier endpoints.
The following rows cover common steps 197 to 384, excluding the
interval that straddles the cold fold. The clock-768 row includes
both native substeps in each common interval.

| Clock | Original 128 | Paired on original paths | Live paired 128 | Original 64 | Direct increase offset by motion |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 384 | 0.619246 | 1.844402 | 0.624844 | 0.663865 | 99.54% |
| 768 | 0.619580 | 1.844947 | 0.625041 | — | 99.55% |

At clock 384 the direct support change was +1.225156, the live
response was −1.219558 and the remaining change to 64 layers was
+0.039021. In the last 96 common intervals the offset exceeded
100% on both clocks. At clock 768 this reduced the measured
increment from 0.589744 to 0.543783. Those last 96 intervals are
already included in the post-fold row.

| Sample on each side | Frames | Overlap | Disjoint entropy | Incompatible jump | Inseparable flanks |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native, clock 384 | 188 | 140 | 4 | 2 | 42 |
| Native, clock 768 | 375 | 279 | 10 | 3 | 83 |
| Shared intervals, either clock and either average | 188 | 0 | 68 | 110 | 10 |

The native overlaps include 105 and 210 frames after the measured
central particle reversal. The [original native calculation](../refine/RESULTS.md)
had zero overlaps on both clocks. The shared intervals yielded
the same decision counts with either entropy average on each side.
These results leave the shock and its propagation speed unresolved.

The largest iteration counts were 21 and 15. The maximum absolute
mechanical residual was 1.03 × 10⁻¹⁸. The signed expansion residuals
summed to −4.3600 × 10⁻¹⁰ and −1.0900 × 10⁻¹⁰. The largest
normalized pair identity error stayed below 4.79 × 10⁻¹⁶.
Across the post-fold window the pair pressure suppressed damping
in 72 and 144 individual compressing layer intervals respectively.

The [original iteration stop](../RESULTS.md#the-final-group-stopped-at-the-iteration-limit)
and the [failed jump measurements](../refine/RESULTS.md) remain
on record.

## Replay

From this directory use Python with NumPy and one BLAS thread.
The last command also requires Matplotlib.
The [reader](paired.py) reconstructs the gravitational fields, both
quadratures, local and total work and the [paired pressure](support.py)
directly from the saved states. It compares scalar and vector gravity
and checks both native and compressed digests.

    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 -B paired.py rows --through 98
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 -B paired.py rows --through 128
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 -B paired.py rows --through 192
    python3 -B plot_support.py
