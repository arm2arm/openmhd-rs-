# Origin of the pressure stop in 8168

Registered 1 January 2027, Berlin, after inspecting the printed histories
at 40f566f2d. The peak already differs by step 3, reaches 53.5 seeds
by step 190 and first shows linear fallbacks much later. Preserve all
[original results](../../README.md) and [the rejected trial](../README.md).

1. Compare printed states at equal a, recording both steps. Include the
   first difference and first doubling of peak, volume RMS and pressure
   ratio relative to the original. Mark unmatched rows. These crossings
   describe timing only. Verify archived state hashes. Cross both fits
   with both histories at each of the nine common snapshots. Record A RMS,
   field RMS, peak, pressure maximum and the densities and indices of both
   extrema. Compute the local vector difference on the same mesh. Distinguish
   sensitivity of the readout from a change that survives a common readout.
   The latter includes state and geometry differences.
2. On a jittered 12³ periodic mesh (seed 11, ±0.2 cell per coordinate),
   translate gas and generators together by 0.4 cells per step for 96
   steps. Compare rest, longitudinal Aₓ = sin(6πx)/(6π) and transverse
   Aᵧ of the same form, each fit. Density and pressure one, γ = 5/3,
   no expansion, force, heat, damping, shear or remeshing. Measure A RMS
   and B RMS and change from the same material cells at steps 0, 1, 16,
   32, 64 and 96. Exact B is zero longitudinally and conserved on each
   cell transversely. In this limit origin = 0 and map = I. Only the
   gauge term can change the longitudinal mode, by +u dt ∇Aₓ.
   Measure its first-step norm and cross term. Check the same rigid boost
   along x on original a = 1/8 sites and potential, 32 steps with drift
   0.4 times the minimum cell width per step. A spatially constant change
   from the uniform field has zero curl. A boost-specific secular change of
   B, larger for the local fit, would show an evolution mechanism sufficient
   for amplification without feedback. It would not prove it unique in 8168.
3. Use the actual 8168 source 2b2b74b8087cd685b87c49c2ffe336d149a3d725.
   Newton pilot only. Initial estimate under 30 seconds for the history
   audit (one CPU, 2 GiB, cap 2 min), 1–2 min for the Rust replay and
   boost (12 CPUs, 16 GiB, cap 6 min). Prior total 32,273 core seconds.
   Do not run any alternative before a separate decision.
