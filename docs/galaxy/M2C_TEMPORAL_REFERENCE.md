# Moving 3D MHD at fixed spatial resolution

This campaign compares the production Heun update with a separately implemented classical four-stage Runge–Kutta integration of the same spatial equations. The target is the time discretization of the smooth prescribed-path system in [the stage specification, equations S17–S19](MOVING_MHD_STAGE_SPEC.md#82-conditional-smooth-topology-proof-for-the-revised-sequence). The independent physical cell-average comparisons are documented for the [advected helix](M2C_SPATIAL_REFINEMENT.md) and [laboratory-stationary helix](M2C_STATIONARY_HELIX.md).

## Registered numerical experiment

Use a periodic unit cube, the existing nonuniform product of moving planes, the ideal-gas equation of state with γ = 5/3, unboosted code units and final time T = 1/32. The translating force-free helix has k = (1,1,1) and the stationary helix has k = (1,1,2). Both have amplitude 0.05. For each case hold the spatial mesh, fixed gauge, initial state, generator velocities and build fixed across all time integrators. Every trial recomputes the curl, reconstruction, auxiliary flow, face Riemann problems and screened response at its actual geometry.

| Experiment | Heun steps to T | RK4 steps to T |
| --- | --- | --- |
| 4³ translating and stationary helices | 8, 16, 32, 64, 128 | 512, 1024, 2048 |
| 6³ confirmation after both 4³ comparisons pass | 16, 32, 64, 128, 256 | 512, 1024, 2048 |

The previously published 4³ advection run had an initial CFL limit of 0.0047284. The coarsest registered step is 0.00390625 at 4³ and 0.001953125 at 6³. At each level compare the *actual Euler predictor* of the first production step at t = T / steps, then compare the corrected production state at T. The RK4 trajectories land exactly on all six output times. The reference advances gas integrals from the oriented instantaneous ALE flux, potential from the instantaneous screened rate, the cleaning scalar from its stage source, and the auxiliary origin from the stage bulk velocity. Its four stages carry no finite-step Heun swept-volume correction. Ordinary production stepping retains its existing allocations. Both methods rebuild moving geometry before closing each trial and commit only after closure succeeds.

## Error and reference checks

Pair cells by persistent owner. Verify the periodic volume, the independent midpoint plane formula for every cell volume and lifted centroid, positive density and gas pressure, periodic mean field, all five gas budgets, initial analytic potential and conserved state, fixed-gauge origin and the true solve residuals. Read all four RK4 residuals and both Heun stage records at every step. Reconstruct the complete cell integrals and fields from each original stdout.

Measure the volume-weighted root-mean-square norm of differences in gas densities (Q/V), vector potential, cleaning scalar and reconstructed B. For gas use scales 1, c, c, c, c² where c = √(5/3). For A, φ and B use a = 0.05/(2π|k|), ac, and 0.05. Divide the gauge-offset difference by a and use the unit-box lifted origin distance. The combined state error is the square root of the sum of these six squared norms. All six component errors are retained.

Use the 2048-step RK4 state as the reference. At *each measured time* record both successive RK4 differences. Set the floor for each norm to the larger of 256 binary64 epsilons and four times the 1024-to-2048 difference. That difference must be at most the larger of 256 epsilons and the 512-to-1024 difference. For the combined state, A and B require all five errors above ten times their own floors, strict decrease at every halving, and an ordinary least-squares log–log order of at least 1.8 using **all five** levels. Apply these gates to both the first predictor and the corrected final state. A failed control, reference separation or slope is retained with its original source and measurements.

Each regression test has its own 1-CPU, 2-GiB REANA workflow. Each physical step count has its own 2-CPU, 8-GiB workflow with a two-hour limit. A separate 1-CPU, 4-GiB reduction joins the eight original workflow UUIDs and hashed stdout streams for each field and mesh. Preflight builds, formats and lints the exact source and discovers the tests without execution.

These checks measure the coupled solution on the stated smooth trajectories. A full S-ORDER decision also requires the labelled comparison with the old endpoint rule and examination of stencil, limiter, donor and auxiliary branch histories. Topology-changing paths and magnetic–thermal partition accuracy have separate roadmap gates.
