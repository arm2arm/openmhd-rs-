# What does the induction correction change along one gas trajectory?

Registered 30 December 2026 UTC for [#9](https://github.com/arm2arm/openmhd-rs-/issues/9)
before the new runs, starting from `baf94950f`. The [existing fixed-grid
comparison](../transport/README.md) changes both the gas evolution and
the magnetic update. The earlier [stage budget](../faces/induction/RESULTS.md)
resets the raw calculation to the corrected history at every step. This
experiment follows a second potential through the entire trajectory.

## Single intervention

Use the [original initial condition](../PROTOCOL.md#source-and-controls)
on stationary cubic Voronoi cells, a periodic 1 × 1 × 2 domain, binary64,
μ₀ = 1, unit gas density and pressure, γ = 5/3 and gas velocity (1,1,2).
The tube radius is 0.3 and the field scale is 0.001. Keep the topological
Stokes curl, Cartesian Drift HLLD faces, linear upwind potential donor,
zero mean field and the [rectangular two-pass residual correction](../rectangular/PROTOCOL.md).
No change to the production solver or its defaults.

Advance the usual coupled reference. In the same workflow replay its
two Heun stages while holding the reference conserved gas integrals,
primitive variables, auxiliary velocity, geometry, magnetic inputs to
the Riemann problem and face reconstruction fixed **at that stage**.
Recompute the rates with the shadow's own A and cleaning scalar. Omit
only the screened increment of A at both predictor and corrector. Feed
the resulting shadow state to its own next step. Do not feed its curl
back into the gas, face solve or timestep. This isolates the direct and
accumulated effect of applying the correction conditional on the original
fluxes. It is an intentionally one-way calculation, with no independent
fluid, energy conservation or stability verdict for the shadow.

At every stage distinguish three fields on the same cells.

* Corrected B from the ordinary solver.
* Local raw B from that same solver just before the current increment.
  This includes the corrected predictor in the second evaluation.
* Shadow B with no increments since initialization. Its second evaluation
  uses its own uncorrected predictor and the reference predictor's gas
  and face inputs.

Measure energy divided by initial energy and mean absolute axial field
divided by initial RMS field, with unit axis (−1,0,2)/√5. Record a digest
of the shared face fluxes and verify equality of all eight components
on every face, the stage averages and the CFL limit for both histories.
Check the local raw and corrected magnetic energies against the reported
raw and correction transfers, separately at each stage. Do not sum
predictors into the accepted energy budget. Compare the cumulative local
corrections with the energy difference between the two histories. Record
mean Euclidean B error versus the discrete seed translated by (Nt,Nt,2Nt)
cells, normalized by 0.001. At saved frames measure the RMS cell
least-squares trace, arithmetic-face and limited-face divergence in field
per code length with the original operators.

## Execution and checks

Use a test-only Rust observer. Format, lint and cross-build first. Run
new tests and simulations on REANA only. Each independent control or
paired trajectory has its own workflow. Submit ready cases concurrently.
One thread per ancillary library, the pinned image and the same release
test binary throughout. Record commands, hashes, workflow IDs and receipts.

1. Check the seed and the frozen update on a small grid. Require replay
   with the correction enabled to reproduce both actual stages, including
   the cleaning field, on consecutive steps. Require the first uncorrected
   predictor to match the local raw value. A changed flux must be rejected.
   Run each control with one CPU and 3 GiB.
2. Run N = 16 and 32 through t = 1/16, Δt = 1/(64N), one process with
   four Rayon workers, four CPUs and 4 or 12 GiB respectively. Save at
   start and finish. Compare to the archived coupled endpoints, the
   earlier prescribed transport control and the fixed curves. At each N
   ask whether disabling correction moves the energy and axial ratios
   closer to the published readings, separately and jointly. Retain the
   stroke intervals. Never use them as a fit or an acceptance limit.
3. After the N = 16 short checks, follow that pair through one crossing
   with the same clock, matching its complete short prefix. Also save
   t = 1/4, 1/2, 3/4 and 1. N = 16 permits a longer check of accumulated
   changes. The published energy curve is clipped at later times there.
   The N = 32 comparison in this study is at the common early time only.

Require finite states and diagnostics. Keep the original bounds for
positive density and pressure, geometric conservation defect ≤ 10⁻¹²,
reference projection residual ≤ 10⁻⁹, scaled norm of mean field ≤ 10⁻⁹
and relative changes of the five reference conserved totals ≤ 10⁻¹⁰
at saved frames, using the [original scales](../PROTOCOL.md#preflight-and-reduction).
Use 10⁻¹⁰ of the initial magnetic energy for each aggregate transfer
identity and accumulated closure. Require archived rectangular reference
energy and axial ratios within 10⁻¹¹ absolute at t = 1/16. The old N = 16
full run used the iterative solve. Report its endpoint differences as
measurements. Reject incomplete outputs and any face or prefix mismatch.
Preserve failed checks, with no change to earlier verdicts.
