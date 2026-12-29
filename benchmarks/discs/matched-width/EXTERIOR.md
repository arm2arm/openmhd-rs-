# Which sampled stresses could account for the energy discrepancy?

Registered 29 December 2026 UTC after measuring the [original and
matched energy failures](README.md) and before this analysis. Retain
all verdicts. Use only archived D and W histories and the same 52
pictures. The driver integrates gravitational stress over cells
inside the reflecting walls. [Gravity](../../../crates/galaxy-sim/src/layer.rs)
extends beyond both walls. Long horizontal modes in a larger box
can have significant stress there. Estimate its sign and scale for
the observed mass distribution. This is a continuum diagnostic.
It cannot measure discrete face work or repair the archived test.

1. Reproduce the signed residual over 20–100 and 50–100 on both
   histories, retaining the registered 0.1 trapezoid. Compare left,
   right and composite Simpson on that cadence and trapezoids at
   steps 0.2, 0.5, 1 and 2, always including both endpoints for
   trapezoids and Simpson. Show the separate contributions of
   Reynolds and in-box gravity, stored energy, owed work and floor.
   These differences are sensitivity estimates, with no bound on
   unresolved variations.
2. On each simultaneous pair at 50, 52, …, 100 use the gas plus
   dust mass at every centroid. At these times the shear offset
   is an integer number of boxes. For each non-axis-aligned mode
   k = (2π/L)(n,m), n positive, m signed nonzero, s = |k|, form

       S± = Σⱼ Mⱼ exp[−i k·xⱼ − s (3 ∓ zⱼ)] / L².

   Here z is relative to the midplane. In vacuum at distance h
   beyond a wall the potential amplitude is −2πG S± exp(−sh)/s.
   Integrating mean gₓgᵧ/(4πG) in h from zero to infinity gives
   the following stress including the conjugate and both walls,

       T = πG kₓ kᵧ (|S+|² + |S−|²) / s³.

   Axis modes have zero product. Use πG = 1. Sum at wavelengths
   ≥20, ≥10 and ≥5 H₀ in each box, with the same physical cuts
   and no extrapolation. Report signed results. Ignore Gaussian
   softening, grid interpolation and the pair cutoff at this step.
   Use the registered picture hashes. Require a preflight sinusoidal
   layer of known amplitude for both signs, a uniform layer, and
   polynomial stress quadrature on REANA before reducing the archive.
3. Form 1.5 times the 2-spaced trapezoid integral of each exterior
   stress over 50–100, divided by the recorded heat lost. Report all
   five ten-unit blocks as well as the full interval and the W minus
   D difference. Compare with the original 0.1 residual and report
   the algebraic remainder for orientation only. A coarse estimate
   close to the observed discrepancy would motivate direct sampling
   at every history row. It does not show convergence or identify
   the physical cause of the dust-height difference.
