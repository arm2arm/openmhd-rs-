# Paired compression restores most of the coarse sheet's early heating

At a = 0.3990756424, just before the cold fold, applying the
dissipative pressure to pairs of material layers raised the excess
thermal energy from **2.494% to 8.906%**. Both calculations retained
128 gas layers and 128 dark matter particles.
The [original 64-layer calculation](../refine/RESULTS.md)
gave 8.950% at clock 384. Changing the support of the stress alone
therefore recovered most of the early heating difference between
the two grids. Neither early trajectory reaches the shock measurement
window.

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

## Engineering checks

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

The [next two submissions](launch-128.json) follow the same release
rule. The [original iteration stop](../RESULTS.md#the-final-group-stopped-at-the-iteration-limit)
and the [failed jump measurements](../refine/RESULTS.md) remain
on record.

## Replay

From this directory use Python with NumPy and one BLAS thread.
The [reader](paired.py) reconstructs the gravitational fields, both
quadratures, local and total work and the [paired pressure](support.py)
directly from the saved states. It compares scalar and vector gravity
and checks both native and compressed digests.

    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 -B paired.py rows --through 98
