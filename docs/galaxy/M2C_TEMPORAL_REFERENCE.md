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

## Measured temporal convergence

Halving the timestep reduced the corrected magnetic-field error about fourfold for both the translating and stationary helices at both spatial resolutions. The historical finite-endpoint rule had a second-order first predictor but about first-order accumulated error at the final time. Both rules used the same spatial operators and the independent 2,048-step RK4 reference.

| Cells | Field | Heun predictor order | Heun final order | Endpoint predictor order | Endpoint final order | Finest Heun final B RMS error / 0.05 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 4³ | Translating | 1.998 | 2.038 | 1.998 | 1.096 | 3.836e-08 |
| 4³ | Stationary | 2.000 | 2.002 | 1.999 | 1.001 | 5.368e-10 |
| 6³ | Translating | 2.000 | 2.004 | 2.000 | 1.187 | 4.188e-08 |
| 6³ | Stationary | 2.000 | 2.008 | 2.000 | 1.000 | 2.245e-10 |

The combined state, vector potential and magnetic field each decreased strictly through every timestep halving, for the predictor and the final update. All 24 fitted orders exceeded 1.8. The smallest error divided by its own reference floor across these tests was 26.9. The historical method’s curves were measured without a prescribed passing order. [4³ translating](results/m2c_temporal/5bb4df82c0/advection-4.json) · [4³ stationary](results/m2c_temporal/5bb4df82c0/stationary-4.json) · [6³ translating](results/m2c_temporal/5bb4df82c0/advection-6.json) · [6³ stationary](results/m2c_temporal/5bb4df82c0/stationary-6.json).

![Predictor and final magnetic errors for the two integrators on 6³ moving cells](results/m2c_temporal/9d1c92a4f8/temporal-6.png)

The dotted lines show the reference floor for each measured time. The field error uses the transverse magnetic amplitude as its scale. A second set of curves repeats the comparison at 4³. [4³ figure](results/m2c_temporal/9d1c92a4f8/temporal-4.png) · [Finite-endpoint records at both resolutions](results/m2c_temporal/9d1c92a4f8).

The two repaired builds passed all 19 and 21 independently selected native tests. Their 60 original trajectory workflows and eight independent remote reductions cover both fields and both mesh sizes. The repeated production and RK4 trajectories agreed byte for byte between builds, and offline replay reproduced each remote summary. These measurements qualify timestep accuracy on the two prescribed smooth paths. Recording discrete stencil, limiter, Riemann, donor and auxiliary sampling choices remains part of the full S-ORDER review. [Production build and trajectories](results/m2c_temporal/5bb4df82c0) · [Finite-endpoint build and trajectories](results/m2c_temporal/9d1c92a4f8).

To replay a measured pair, run

```sh
base=docs/galaxy/results/m2c_temporal/5bb4df82c0
historical=docs/galaxy/results/m2c_temporal/9d1c92a4f8
python3 -B scripts/review_m2c_temporal.py "$base/advection-6.tar.gz" advection 6 /tmp/heun.json
python3 -B scripts/review_m2c_endpoint_control.py "$base/advection-6.tar.gz" "$historical/advection-6.tar.gz" advection 6 /tmp/endpoint.json
```

## Nonconstant cleaning on a deforming mesh

Newton job 854 checked one Heun step on 27 deforming periodic cells for
each quadratic stencil. The topological control used $\Delta t=1/256$
and a cleaning amplitude of 0.002. The periodic-metric control used
$\Delta t=1/1024$ to keep the endpoint stencil support and amplitude 0.2
to resolve the cleaning signal on that support.

The difference from a zero-cleaning run isolated the initial magnetic
source. Applying the shared-face curl to the independently reconstructed
scalar gradient reproduced it exactly in both controls. Recomputing the
scalar source from the initial and predictor states, including the
endpoint divergence and cell radius, gave zero recorded error at both
Heun stages. The constant guide offset matched exactly and the largest
component of mean-field drift was $5.55\times10^{-17}$. Using the alternate
stencil, reusing the old source or radius, or omitting the divergence
produced detectable errors. The evidence includes the earlier failed
audits and fixture choices. [Slurm receipts and stage measurements](../../tests/reference/m2c_oblique_wave/c02-deforming-nonconstant-gauge-20261206/verification.json)

The archived $4^3$ and $6^3$ helical comparisons show diagnostic orders
of 1.985–2.016 for the cleaning scalar at the first predictor and final
state. All eight series decreased at every refinement and the smallest
error was 62.5 times its diagnostic reference floor.
[Archived cleaning scalar measurements](../../tests/reference/m2c_oblique_wave/c02-deforming-nonconstant-gauge-20261206/archived-cleaning-temporal.json)
