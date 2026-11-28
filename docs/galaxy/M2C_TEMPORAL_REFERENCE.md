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

## Registered finite-endpoint control

At each predictor and corrector of the historical proposal, the conservative face exchanges give a finite target B_T on the actual endpoint volume. The control solves once with the endpoint operator for

    (C₁ᵀ V₁ C₁ + D₁) z = C₁ᵀ V₁ (B_T − B_mean − C₁ A_raw),    A_end = A_raw + z.

This is the earlier [endpoint-increment projection, equations in the original spec](https://github.com/arm2arm/openmhd-rs-/blob/23ab618/docs/galaxy/MESH_3D_SPEC.md#L658-L667). Its comparison holds the mesh motion, reconstruction, face induction targets, gas sweeps, and raw potential rates fixed across the two algorithms. Each stage reevaluates its own state. The current covariant solver uses S11/S12 and remains the production entry point.

For each admitted fixed-mesh-resolution ladder, run all five historical step counts in their own workflows. Repeat the coarsest current Heun trajectory and the 512-step RK4 reference using the control build. Their complete original stdout and all parsed state points must reproduce the parent build bit for bit. Fixed-metric unit controls require agreement within 5e-12. On deforming cells the first-stage gas, cleaning variable, origin, and constant gauge must agree exactly. Require a resolved difference above 1e-11 in B between the algorithms somewhere on each of the two ladders (first predictor and final state). Retain both algorithms’ full error curves against the original 2048-step RK4 solution. The historical curve has no required order or prescribed winner.

## Original regression failure

The original RK4 build passed 18 of 19 independent selections. The original finite-endpoint build passed 20 of 21. Both failed the same rollback test during initial geometry construction. Changing one generator velocity on a multiply supported product vertex made its instantaneous velocity inconsistent. The constructor returned `InvalidTopology("non-simple moving periodic vertex")` before the intended timestep rejection. Both releases stopped before running a physical ladder. [Original RK4 executions](results/m2c_temporal/b60c7a07ae/original-controls.json) · [Original finite-endpoint executions](results/m2c_temporal/f7ce890ed5/original-controls.json).

The corrected test starts from the already exercised 27-site irregular input with a well-defined initial velocity. It checks the specific error for each invalid timestep, checks the separate event-resolution error for a small nonseparable step, and compares the full checkpoint bytes and geometry epoch after each rejection. The change affects the test fixture only. The two original scientific implementations are retained at commits `b60c7a0` and `f7ce890`.
