# A conservative viscosity diagnostic for the first layer step

Register before the first evolution with this option. This is a new,
explicitly dissipative experiment. Keep the unmodified
[paired impulse](../paired-impulse/RESULTS.md), all twelve failed entropy
checks, and the [interface measurements](../entropy-faces/RESULTS.md)
as the baseline. This experiment asks how much kinetic energy would
have to be converted to heat by a specified local prescription. It
does not determine the physical viscosity or establish shock accuracy.

## Frozen setting

Retain the [original paired protocol](../paired-impulse/PROTOCOL.md)
in full through the accepted Heun fluid state. Use its periodic unit
box with 16% gas, G = H₀ = 1, flat matter-only expansion, stationary
gas cells, exact plane gravity, softening 1/16, no magnetic field,
binary64, γ = 5/3 and common initial entropy proxy K₀. Use the same
two face reconstructions, effective sides 8, 16, 32, and 192 and 384
equal log(a) intervals between 0.25 and 0.625. Advance exactly one.
Use the paired gravitational closing kick, recomputed on the modified
velocities with the original measured face work. No restart may be
written or read under this option. Do not extend the history.

## Extra exchange after Heun, before the closing impulse

Use the measured integrals m, J, E in each x plane with volume V = 1/N.
The initial K₀ = 0.018² / (γ ρ̄_g^(γ−1)), with ρ̄_g = 0.16 × 3/(8π).
For q = Jₓ/m let H = E − |J|²/(2m) and B = K₀ (m/V)^γ V/(γ−1).
Set d = max(B−H, 0). For the two x neighbors define

    aᵢⱼ = min(mᵢ, mⱼ)/2
    Sᵢ = Σⱼ aᵢⱼ (qᵢ−qⱼ)²
    rᵢ = 4 dᵢ/Sᵢ when dᵢ > 0, otherwise zero
    λᵢⱼ = aᵢⱼ max(rᵢ,rⱼ).

Reject when 8dᵢ > Sᵢ. A zero velocity jump cannot supply positive heat.
A preliminary evaluation of the archived plane aggregates gave
max(8d/S) = 0.094995 or less on ACCEPT. This is a feasibility
observation on existing data, not a held-out prediction. The limit
one comes from the following inequality.

Send momentum I = λᵢⱼ(qᵢ−qⱼ) and energy W = I(qᵢ+qⱼ)/2 from i
to j on each positive-x face, using only the before states. The sums
are antisymmetric. Mass and transverse momenta are unchanged. The
plane gain in heat is

    ΔHᵢ = ½ Σⱼ λᵢⱼ (qᵢ−qⱼ)² − (ΔJₓ,ᵢ)²/(2mᵢ).

Since Σλ ≤ mᵢ/2, Cauchy–Schwarz bounds the second term by one
quarter of the weighted sum of squared jumps. Thus ΔHᵢ ≥ dᵢ.
A neighbor can gain heat even when its own d is zero. This scheme
dissipates more than the minimum and may broaden smooth features.
It applies no external heat and never sets the pressure directly.
A constant boost adds its speed times I to W and leaves ΔH invariant.

## Checks and reporting

Require the source CSV diagnostics and entry states to match the
archived [face audit](../entropy-faces/results.json). Check that all
plane sums have finite components and positive mass and pressure,
that each face uses exactly the above simultaneous coefficients and
that reconstructed integrated mass, momentum, energy, impulse and
heat changes agree to 10⁻¹⁴ absolute in code units. Use 10⁻¹⁰ for
dimensionless coefficients, velocities, field values and ratios. Require
0 ≤ Σλ/m ≤ 1/2, and the stated heat bound to roundoff. Check the
paired counterfactual against the original unadjusted closing impulse,
including the extra face work in the per-plane energy comparison.
Keep all [earlier controls](../paired-impulse/PROTOCOL.md#controls)
including mass, transport, dark matter, net force, CFL, kick balance,
expansion, potential and energy. Keep minimum K/K₀ and total thermal
ratio ≥ 1 − 10⁻¹⁰ at the endpoint. Record failures. A failed
physical limit is distinct from an invalid ledger.

Report central entropy, the largest velocity change due to viscosity,
ΣΔH relative to the starting thermal and kinetic energies, total
required heat versus total dissipated, and the largest Σλ/m. Compare
clock and spatial changes without a new order threshold. The physical
effect of this added viscosity needs its own convergence check
before it could be used for a longer trajectory or a shock.

## Execution

Compile a locked Linux release with LTO disabled and 16 codegen units
after formatting and strict Clippy. Use the same source revision
for the example and its test harness. Verify the input digests inside
each REANA job, and retain every receipt and output, including failed
runs. Use single-threaded BLAS and OpenMP. Supply 4 CPUs, 4 Rayon threads
and 10 GiB to each Rust job. Run each exact test independently with
`--exact --nocapture` under `infall::viscosity::tests::`.

- `certified_exchange_conserves_energy_and_momentum_under_a_boost`
- `zero_shear_no_op_and_infeasible_deficits`
- `trial_rejects_bad_controls_and_damaged_layers`
- `first_step_is_isolated_from_native_restarts`

Also require both [face audit tests](../entropy-faces/PROTOCOL.md)
and the existing paired checkpoint and quadratic controls to pass.
Run each of the five [synthetic Python tests](test_check.py)
independently on REANA with one CPU, one thread and 1 GiB. They need
only Python 3.9 or later and [the reader](check_viscosity.py).

After all controls pass, submit one workflow per case concurrently.
For each side N and count C, run both commands in separate directories.

```sh
./sheet-force --infall --threads 4 --paired-impulse --entropy-viscosity exchange.visc "$N" "$C" 0.0625 --stop-at-step 1
./sheet-force --infall --threads 4 --limited-linear --paired-impulse --entropy-viscosity exchange.visc "$N" "$C" 0.0625 --stop-at-step 1
```

Name stdout and the sidecar `POLICY-N-C.csv` and `POLICY-N-C.visc`
respectively in a common directory. POLICY is drift or linear.
Each ledger holds the two full plane states, per-plane heat and
coefficient data, and positive-x integrated momentum and energy
transfers at the right face of each plane. A positive entry leaves
the indexed plane and enters its periodic neighbor. From this folder,
run `python3 -B check_viscosity.py DIRECTORY`. The reader needs the
original archived layer trajectories and both earlier first-step
archives. An exception means an invalid input or accounting failure.
A complete report with exit status one preserves a physical failure.
