# Do projection weights explain the two Figure 15 discrepancies?

Registered 30 December 2026 UTC, before running the sweep, from
`29dcc7456` for [#9](https://github.com/arm2arm/openmhd-rs-/issues/9).

## Intervention

Follow the [fixed gas and face replay](../frozen/PROTOCOL.md), including
its original initial conditions, periodic 1 × 1 × 2 box in code units,
fixed cubic Voronoi cells, ideal gas with γ = 5/3, μ₀ = 1, binary64,
Cartesian Drift HLLD gas history and topological shared-face curl C.
At every Heun stage of the second history, change only the scalar λ in

    (Cᵀ V C + λ D) δA = Cᵀ V d,    D = diag(Cᵀ V C).

V contains the cell volumes and d is the induction defect times the stage
interval. Keep **two** solves, the second on d − C δA. Rebuild the
rectangular Fourier candidate for that same weight. Use the existing
sparse residual check. Carry both A and the cleaning scalar forward.
The reference always uses s = (1/(2N³))^(2/3). The shadow uses one of
s/4, s, 1/64, 1/8, 1 or 8, fixed in time. The first two vary with grid
spacing. The other four test fixed weights across grids. A weight of 1
with two passes differs from the earlier single-pass method. No new
production mode or tuning against the printed curves.

## Gates and measurements

Use the same release test executable for all Rust cases. Give every
independent control or trajectory its own REANA workflow. Submit ready
cases concurrently with ancillary library threading disabled.

1. Repeat the three [replay controls](../frozen/PROTOCOL.md). Check
   invalid weights, identical s replay over consecutive steps and the
   squared residual for a single periodic mode against the normal
   equation to absolute 1e−10. One CPU and 3 GiB per control.
2. Run all six weights to t = 1/16 at both N = 16 and 32. Require identical
   reference face hashes, stage diagnostics and saved reference fields
   across weights on each grid, positive reference density and pressure,
   finite fields, zero static geometric change, both nonzero increments
   and true residual at most 1e−9. Require s to reproduce the actual
   predictor and corrected fields and potentials. Check both local energy
   transfers to 1e−11 of initial energy. Use Δt = 1/(64N), one process,
   four Rayon threads and four CPUs, with 4 GiB at 16 and 12 GiB at 32.
3. After the N = 16 short checks, run the five nonidentity weights at
   N = 16 through t = 1, saving the short prefix and every quarter
   crossing. Require identical short prefixes and a common full reference.
   The reference supplies s. Keep the same resources. This matches the
   previous replay's time coverage. There is no full N = 32 prediction.

Use the [previous definitions](../frozen/PROTOCOL.md) of energy retention,
absolute axial field, translation error and three independent divergence
measures. Record the norms of the two increments and solve diagnostics.
Compare against all ten unique readable nonzero ordinates from the
[extracted Figure 15 paths](../figure-15/README.md), keeping the stroke
intervals and omitting clipped values. Report separately whether a weight
reduces **both** absolute centre-line errors on both short grids, whether
it improves every readable value and whether values enter their stroke
intervals. Retain all cases regardless of outcome. This tests sensitivity
along one gas history per grid, without feedback from the second field or
a qualification of the coupled method.
