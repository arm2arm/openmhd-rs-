# Does the radial pressure reconstruction preserve a supported sheet?

Registered on 27 December 2026 UTC before the source controls. The
[stage replay](../extended/stages/RESULTS.md) found large differences
between trace and Riemann powers. These differences do not by themselves
establish a cause. A pressure gradient supporting a cloud can drive mass
and transverse momentum through an interface if the Riemann problem sees
the pressure jump without the opposing force.

## One experimental operator

Select `ShearingBox::step_balanced_contact_dyadic` on each interval.
The [trace-contact](../trace/PROTOCOL.md) scope, shared flux, HLL
fallback, CFL tests, rollback and restart rules apply. This choice
changes no stored fields or defaults. Use binary64 and the existing
affine Voronoi mesh, radial sliding images and periodic azimuth.

Let h be the radial spacing, v the **peculiar** azimuthal velocity and
g the sheet acceleration at the current stage. Define

    sᵢ = Σᵢ(gₓᵢ + 2Ωvᵢ)
    rᵢ = Dₓpᵢ − (sᵢ₋₁ + 2sᵢ + sᵢ₊₁)/4 .

The neighbour values in the centred derivative and the source average
use the same linear interpolation at fixed physical y. The slope r is
the average of the two pressure differences per length after subtracting
trapezoidal support. For each radial contact from i to j with offset
(h,d), the two low-order pressures and two unlimited high-order
predictions are

    a = pᵢ + h sᵢ/2                    b = pⱼ − h sⱼ/2
    l = a + (h rᵢ + d Dᵧpᵢ)/2          r = b − (h rⱼ + d Dᵧpⱼ)/2 .

Clamp l and r to the interval spanned by a and b. If any of a, b, l
or r is nonpositive or nonfinite, restore the original trace-contact
states on **both** sides and at **both** orders for this face. No
pressure floor is applied. The blend sensor always uses the original
cell averages and original clamped traces. Retain the largest signal
speed of the active solves. The work observer uses the same pressure
predictions as the solver. No second source is added. Gravity and its
mass-transfer work, orbital terms, cooling, explicit transport, and
the SSPRK update remain unchanged.

## Source controls

Use 16² cells of unit depth, side 8, h = 1/2, Ω = 1, shear S = 1.5,
γ = 5/3, G = 0.2 with no smoothing, zero field and vertical speed,
and Δt = 1/256 unless specified. Turn off physical transport and
cooling for the analytical checks. Use k = π/2 and the following
individual Rust controls under `shearing::balanced::tests`.

* `static_fourier_sheet_balances_on_sliding_faces` uses A = 0.75,
  θ = k(x−h), Σ = 1 + A cos θ and zero peculiar velocity. For this
  Fourier mode gₓ = −2πGA sin θ. The discrete pressure is

      p = 1 + πGh [A cot(kh/2) cos θ + (A²/2) cot(kh) cos(2θ)] .

  Thus pⱼ − pᵢ = h(sᵢ+sⱼ)/2. Both pressures at the shared face
  coincide, the two tilted contacts have cancelling azimuthal
  projections, and the radial pressure divergence balances s. Start
  at times 0, 1/8, 1/2 and 2. Require peak absolute cell-integral
  rates, forward changes to each conserved integral and all stage
  high-order and applied shear powers below 10⁻¹¹.
* `coriolis_support_uses_peculiar_velocity` uses Σ = 1,
  p = 1 + 0.2 cos(kx), v = −0.2 tan(kh/2) sin(kx)/h and zero radial
  speed. Require the same rate bound at t = 0 only. Tangential flow
  crosses inclined faces at later phases. In both force controls the
  original trace-contact rate must exceed 10⁻⁸ somewhere at t = 0.
* `zero_force_keeps_the_trace_contact_trajectory` takes Ω = 0 with
  alternating radial (Σ,p) = (1,0.5), (3,1.5) and velocity
  (1/8,1/4,0). The signed radial Nyquist derivative vanishes. Require
  identical stage limits, work and checkpoint bytes with trace contact.
* `inadmissible_pressure_restores_both_sides_and_orders` checks a
  positive bounded pair and its reversal, unchanged sensor inputs
  and complete fallback for a zero base, negative trace or infinite
  prediction.
* `accepted_work_closes_and_preserves_observer_identity` uses β = 20,
  ν = 0.001 and conductivity 0.06 on a moving, nonuniform sheet.
  Require both an active blend and a change of high-order power from
  the old solve above 10⁻¹² at the opening stage. Check laboratory
  and peculiar energy changes plus cooling against the accepted
  SSPRK powers to 10⁻¹¹ per area, positive density and pressure,
  absolute budget errors below 10⁻¹⁰ and identical checkpoint bytes
  with observations disabled.

Use a locked offline Linux release with LTO off and 16 codegen units.
Require format and strict Clippy checks. Run each control separately
and concurrently on REANA with one CPU, one thread including Rayon,
BLAS, OpenMP and the Rust harness, and 2 GiB. Keep commands, receipts
and native outputs. With the library test binary named `solver`, run

    ./solver shearing::balanced::tests::NAME --exact --nocapture

These controls cannot release a longer run or establish resolution
of a contracting ridge. The original 22 energy failures and all
physical limits remain in force. A trajectory comparison requires
separate registration.
