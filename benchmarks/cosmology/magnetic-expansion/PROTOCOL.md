# C2 isolated expansion and Alfvén wave

Register these checks before running the
[standalone Rust controls](../../../crates/cosmology/tests/magnetic_expansion.rs).
The existing [coupled box](../coupled-box/README.md) checks expansion at
zero field. Here the homogeneous case tests magnetic work and the wave
requires a nonuniform field to grow from zero transverse flux.

## Equation choice and scope

Use the comoving definitions in [Springel, Mayer & Pakmor, Appendix
A](https://arxiv.org/html/2609.35989v1#A1). Write x = r/a, ρc = a³ρ,
Bc = a²B, Ac = aA, q = a v_pec, and dτ = dt/a². In units with magnetic
permeability one, set γ = 5/3 and use these variables in the usual ideal
MHD fluxes in x and τ at fixed a.

    P* = a⁵P               B* = √a Bc              A* = √a Ac
    E* = P*/(γ−1) + ρc |q|²/2 + a |Bc|²/2

This is an independent choice for the experiment. With no gradients,
adiabatic expansion keeps P*, ρc, q and Bc constant. Differentiating E*
then gives dE*/dt = (da/dt) |Bc|²/2. The printed energy equation (119
in the HTML) has H |Bc|²/2 with H = (da/dt)/a instead. Also the printed
total pressure has Bc²/a in addition to the gas term, while this test
uses Bc²/(2a) in those units. Resolving the pressure and flux factors,
the energy source and the cosmological cleaning equation needs a
separate review. A passing control cannot settle those discrepancies.

At each expansion substep a → b, keep the material energy and momentum
integrals fixed and multiply A* and the harmonic B* by √(b/a). For the
gradient in the vector-potential equation, use φ* = a^(3/2) φc and
scale accordingly. The exact transverse solution has zero cleaning
scalar. This does not test a nonzero gauge or its damping. Rebuild on
the same generators and use the discrete shared-face curl for the new
magnetic energy. Independently accumulate expansion work by integrating
|Bc|²/2 over the old cells and multiplying by b−a. No global repair.

Use equal log(a) intervals from 1/4 to 5/16. Split each around a single
coupled Heun step of duration ∫dt/a² from the cosmology clock, freezing
a at the midpoint in τ. Source reassembly resets the solver's internal
time and auxiliary origin. The external clock and budgets span all
steps. Use stationary sites, zero total peculiar momentum, zero reference
velocity, the topological curl, linear upwind transport, mesh-scaled
residual correction and Cartesian drift HLLD. There is no gravity,
dark matter, refinement, moving mesh, cooling or mixed stepping. This
tests a source split in the test harness and the existing 3D MHD
operator. The coupled magnetic box and matched AREPO comparison stay open.

## Independent solution

Use f64 in an Einstein–de Sitter background with H₀ = 1, G = 3/(8π),
ρc = 1, P* = 0.005, axial Bc = 1/4 and initially zero periodic Ac.
Use N × 4 × 4 cubic cells of side 1/N, periodic in all three directions.
Only x varies. Compare per-volume budgets as the transverse area changes.

The homogeneous case has q = 0. The wave has q_y = ε sin(kx), k = 2π,
ε = 10⁻⁵, initially Bc_y = 0. Use the exact cell average for q and
initialize its discrete kinetic energy from that cell velocity. In the
linear limit q_y = Q sin(kx) and Bc_y = F cos(kx). With y = ln(a/a₀),
Ω = k Bc_x, the ideal induction equation and transverse tension give

    dQ/dy = −√a Ω F             dF/dy = Ω Q / √a
    d²F/dy² + (1/2) dF/dy + Ω² F = 0
    κ = √(Ω² − 1/16)
    F = ε exp(−y/4) Ω sin(κy)/(κ √a₀)
    Q = ε exp( y/4) [cos(κy) − sin(κy)/(4κ)].

This is the standing-wave limit of the expanding Alfvén problem
([Berlok 2022](https://arxiv.org/abs/2203.11887)). Multiply both
amplitudes by sin(π/N)/(π/N) for comparison to cell averages. The
reference is linear, so nonlinear corrections are part of the error.

## Execution and fixed limits

After formatting and strict Clippy, build the locked release on the
Linux Slurm host (LTO off, 16 codegen units). Verify the binary digest
on REANA and run `homogeneous_expansion` alone. Stop on failure. Then run each wave in
its own concurrent workflow on the same build. Use one CPU thread,
2 GiB of runtime memory per case, and `RAYON_NUM_THREADS=1`. Record
the source revision, build and workflow names with the logs. For each
name, save stdout in `<name>.txt` with the test harness output. Record removal of any trailing blank line in the receipt.

```sh
cargo test --locked --release -p cosmology --test magnetic_expansion -- NAME --exact --nocapture
python3 benchmarks/cosmology/magnetic-expansion/check.py LOG_DIRECTORY
```

| Test | N | Intervals | Relative RMS limit for each field |
| --- | ---: | ---: | ---: |
| homogeneous_expansion | 8 | 16 | Uniform limits below |
| alfven_8 | 8 | 16 | 0.1 |
| alfven_16 | 16 | 32 | 0.03 |
| alfven_32 | 32 | 64 | 0.01 |
| alfven_16_half_step | 16 | 64 | 0.03 |

* Require successful closure, positive density and pressure, finite
  diagnostics and 0 < CFL ratio ≤ 1. Each source update must preserve
  cell pressure to 10⁻¹⁰ relative and Bc to 10⁻¹¹ of the guide strength
  per component. At every full step require τ within 10⁻¹³ of
  2(1/√a₀ − 1/√a). Require mass and mean field errors below 10⁻¹⁰
  relative, each canonical momentum density below 10⁻¹⁰ in magnitude
  and |ΔE* − work| below 10⁻¹⁰ of initial energy.
* In the homogeneous case require maximum cell density and pressure
  drift in ρc and P* and guide-field drift in Bc below 10⁻¹⁰ relative.
  Bound spurious transverse Bc by 10⁻¹⁰ of the guide and each speed
  component by 10⁻¹⁰. This corresponds to physical density, pressure
  and magnetic field scaling as a⁻³, a⁻⁵ and a⁻². Require cumulative
  work per volume within 10⁻¹³ of (a−a₀) Bc_x²/2.
* For every endpoint, record three independent maxima of
  h |div B*| / (√a Bc_x), h = 1/N. Use the separate cell least-squares
  trace and finite-volume fluxes of arithmetic and limited face fields.
  Require each below 10⁻⁹. These are symmetry tests on this strip.
* At the final time compute relative RMS over all cells separately
  for q_y and Bc_y, using the full signed waveforms. The joint norm
  (hypotenuse of the two relative errors) must fall by at least a factor
  of two per doubling of N and step count. At N = 16, halving the time
  step must change each field by less than 10⁻³ of its exact RMS. These
  are joint space-time and fixed-grid sensitivity checks. No independent
  spatial order or full cosmological validation follows.
