# Explicit transport on an affine magnetic sheet

Registration for M6a, before execution. These are engineering controls. They
do not establish nonlinear convergence or a reproduction of turbulent discs.

## Physical terms and units

[Riols & Latter, §2.1, Eqs. 4–6](https://arxiv.org/pdf/1605.01873)
specify magnetic diffusion, viscous stress, dissipation and conduction.
Their Eq. 6 uses the velocity perturbation u, while the heating expression
uses v. Here we explicitly choose the **full** rotating-frame velocity
v = u − S x e_y + W e_z for both stress and work. A laminar shear therefore
heats, and draws that energy from its radial boundary. This choice needs
a separate comparison before matching their run series.

Use binary64, magnetic permeability and gas constant equal to one, and
surface density Σ on a unit-depth sheet. The gas is ideal with internal
energy per area p/(γ−1) and temperature T = p/Σ. Length, time and mass
are code units L, t and M. Magnetic diffusivity η and kinematic viscosity
ν have units L²/t. Conductivity κ has units M/t with T in velocity squared.
The [solver](../../../crates/mhd-vector-pot/src/shearing.rs) takes these
coefficients directly in `Transport { resistivity, viscosity, conductivity }`
through `ShearingBox::new_with_transport`. The two existing constructors
leave them zero. All coefficients are uniform, finite and nonnegative.
Nonzero coefficients require nz = 1 and Lz = 1. No Hall, ambipolar or
anisotropic terms enter the update.

The [operator](../../../crates/mhd-vector-pot/src/shearing/transport.rs)
uses the existing [affine mesh and image map](../magnetic-shear/README.md).
At each SSPRK stage let D denote the centred derivative used for curl.
The x derivative interpolates the two neighbouring rows at fixed physical
y. The y derivative uses the neighbouring labels of the same column.
Each coefficient of a positive offset has an opposite coefficient at the
negative offset. The z derivative is zero. Keep all three components.

    J = curl_D B,     Z = −η J,     dA/dt |_Ohmic = Z
    Π = Σ ν [D v + (D v)ᵀ − (2/3) tr(D v) I]
    H = η |J|² + Π : D v

Apply D to periodic peculiar velocities and add the exact derivative
∂x v_y = −S of the background. The imposed magnetic mean and cleaning
scalar receive no resistive increment. This centred composition has a
Nyquist null space. It does not replace the separate, optional numerical
regularization. Compare smooth modes at matched grid resolution.

## Conservative form and explicit bound

For a link from i to j with positive derivative weight w along axis a,
let V be the common area times unit depth. Into i transfer momentum
V w (Π_i + Π_j) along tensor row a and energy

    V w [ Π_i[a] · v_j + Π_j[a] · v_i + (Z_i × B_j + Z_j × B_i)_a ]
    + κ (face area / centre distance) (T_j − T_i).

Use the actual Voronoi geometry for the last term. The link leaves j
with the opposite increments in the common chart. Across +x, map v_j
into the image before taking work and transform the received energy back
by +S Lx times the received y momentum. Record this difference as seam
work. No mass crosses a link in this operator. Summing the links gives

    dE/dt = v · div_D Π + Π : D v + B · curl_D Z − Z · J + conduction

per unit volume. Thus the local thermal rate after subtracting kinetic
and magnetic rates is H plus conduction. Both heat accounts use the
same SSPRK weights as total energy. They are diagnostics, with no second
addition to the gas. Finite-step heating and the integral of the stage
powers can differ by time discretization error.

The explicit step consumes the ordinary face Courant number plus
Δt times the following upper bound, with total at most 0.9 at every stage.

    (η + 2 ν max Σ / min Σ) (1/Δx² + 1/Δy²)
    + (γ−1) κ sum_faces(area / distance) / (V min Σ)

The sum counts both sides. Each derivative symbol is bounded by the
reciprocal spacing, since the radial interpolation weights sum to one.
The deviatoric stress map has norm 2 Σ ν, giving the viscous bound in
the mass norm. The thermal term bounds the outgoing fraction of internal
energy. Keep all cleaning, orbit, phase, positivity and budget checks.
Failure publishes neither stage state nor history. Checkpoint version 5
stores all coefficients and both heat integrals when active. With no
transport the original version 4 layout is unchanged. Both require the
original build.

## Frozen short controls

All use unit boxes, no limiter or extra regularization, γ = 2, periodic y,
shear-periodic x and no vertical variation. Use zero mean B, initial φ and
W unless specified. The two operator tests bypass ideal rates, eliminating
numerical diffusion from the comparison. The four integrated tests use the
unchanged ideal face and cleaning operators together with the new terms.
No simulation result has been assumed in these limits.

[Operator controls](../../../crates/mhd-vector-pot/src/shearing/transport/tests.rs)

- `fourier_symbols_and_heat_recovery` uses N = 8, 16, 32, no shear,
  Σ = 1, (η, ν, κ) = (0.017, 0.013, 0.019). With s and c the sine and
  cosine of 2πx, use v = (0.2c, 0.1s, 0.3c), B = (0, 0.1c, 0.2s),
  p = 1 + 0.1c. Compare all momentum and field rates to the squared
  centred symbol [N sin(2π/N)]², including the 4/3 longitudinal factor.
  Subtract kinetic, magnetic and analytic heating rates cell by cell to
  test the thermal rate against [2N sin(π/N)]². Absolute stencil, heating
  and budget errors must be at most 2 × 10⁻¹². For By, vz and temperature,
  compare rates to the continuum value after dividing by coefficient,
  amplitude and (2π)². Maximum absolute error must decrease with order
  above 1.7 per doubling and finish below 0.02.
- `sliding_cell_heating_and_pair_balance` evaluates N = 8 at times 0.37,
  2/3 and 1.13 with Ω = 1, S = 1.5, (η, ν, κ) = (0.021, 0.037, 0).
  Use the oblique manufactured velocity, field and variable density in
  the test. This algebra check allows arbitrary input B. Compare local
  thermal rates to the expanded strain and current squares, integrated
  heating to their sum, and all five global rates to seam exchange.
  Require absolute errors at most 2 × 10⁻¹² and positive seam power.

[Integrated controls](../../../crates/mhd-vector-pot/tests/sheet_transport.rs)

- `laminar_viscous_heating_matches_seam_work` uses 8², Ω = 1, S = 1.5,
  Σ = 1, p = 0.5 and ν = 0.01 only. Take 96 steps of 1/128. Require
  unchanged shear and pressure increase, viscous heat and seam work equal
  to ν S² t, with zero Ohmic heat.
- `circular_modes_thermalize_without_external_work` uses 16², Ω = S = 0,
  Σ = 1, p = 0.5. Separately set v or B to 0.2 (0, s, c), the other
  to zero. Initialize A using the discrete wavenumber. Use ν or η = 0.02
  alone for 32 steps of 1/512. For z = −Δt times the coefficient times
  the squared centred symbol, require amplitude ratio (1 + z + z²/2 +
  z³/6)³², all lost mode energy in pressure, zero seam work, zero
  inactive heat and absolute integrated active heat error below 10⁻¹⁰.
- `diffusion_restart_boost_and_rollback` uses the 8² mixed oblique wave
  with Ω = 1, S = 1.5, sheet G = 0.05, cooling β = 5 and (η, ν, κ) =
  (0.013, 0.011, 0.02). Take 12 steps of 1/256. Require positive
  cooling and both heat totals, unchanged primitives after removal of
  W = 0.25, byte-identical restart at step 6 and rejection of corruption.
  With each coefficient separately set to 10 and the others zero,
  require rejection on the transport bound with identical checkpoint bytes.
- `ideal_defaults_and_invalid_coefficients` compares the original and zero
  transport paths after one 1/256 step on the same initial wave without
  cooling or gravity. Require identical bytes. Reject each negative,
  infinite or NaN coefficient, nonunit depth and multiple layers.

Except where stricter or separately specified above, the integrated
absolute limits are 10⁻¹¹. Require positive density and pressure, the five
box budgets including boundary and source terms, mean B and centred
divergence within limits in the three evolution controls. Record the
independent arithmetic-face divergence for the mixed wave and require
finite maximum and RMS throughout these endpoint checks. That operator
has no zero-divergence guarantee.

Build on Linux with the locked workspace and project toolchain. The
26 December pre-execution amendment uses the same Slurm build host as
[the linear modes](../sheet-instability/PROTOCOL.md#execution). Verify each
exported binary by SHA-256 on REANA before running it. Run each named
control independently there with one
CPU, one thread and 2 GiB. Keep the revision, build identity and original
logs, including failures. Use the exact test name with `--exact --nocapture`.
The library prefix is `shearing::transport::tests::`. The integrated test
target is `sheet_transport`. No long physical campaign is released here.
