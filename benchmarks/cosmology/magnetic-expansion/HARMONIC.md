# Isolate roundoff in the harmonic guide

The [native comparison](NATIVE.md) failed the 10⁻⁸ waveform
reproducibility check. The first six full-step diagnostic rows of
the two wave trajectories agree except for the accumulation of work.
The first differences in momentum and divergence appear at step 7,
before the step 8 restart. The two paths apply different arithmetic
to the harmonic field before solving the same flux equations.

Compare four paths at 8 × 4 × 4 with exactly the [same limits,
inputs and interval](NATIVE.md). Keep the previous failed result.
Only the arithmetic of the harmonic source is changed. The periodic
potential and cleaning scalar still use the original ratio. There
is no change to ideal fluxes, integration time, gates or solver
defaults. This is a short test of numerical reproducibility.

| Path | Harmonic B* at b | Time and auxiliary origin |
| --- | --- | --- |
| Original reset | √b × Bc₀ | reset |
| New ratio control | √(b/a) × B* at a | reset |
| Previous native trajectory | √(b/a) × B* at a | continued |
| Revised native trajectory | √b × (B* at a / √a) | continued |

For the new source, recover the conserved comoving flux first. On
this problem Bc₀ = 1/4 is exactly representable. Recovery followed
by rescaling can reproduce the reset guide without asking the
production solver to know the initial guide. This observation does
not extend to arbitrary amplitudes.

Repeat the three native source controls on the new build. Require
each to pass before repeating the homogeneous native strip. If it
passes, run three independent wave jobs concurrently on the same
build with the [native resources and commands](NATIVE.md), using
`alfven_8`, `reset_ratio_alfven_8` and `native_alfven_8`. Compare the
new reset to the old reset, the new ratio control to the former
native result, and the revised native to the new reset. Require the
same relative changes below 10⁻⁸ in both fields and absolute changes
below 10⁻¹⁰ in the budget rows. Report the two reset paths' difference
with the same normalization. Check all original analytic limits,
continuation identity and reconstruction invariants. No higher
resolution, longer evolution or new convergence claim is released.
