# Minimum common scale for a conservative momentum exchange

The [first-step trial](../entropy-viscosity/RESULTS.md) passed every
registered entropy bound while converting more than twice the minimum
local heat deficit. The two clocks stopped at different physical times.
This follow-up compares them at exactly one coarse interval and tests
a smaller, explicitly dissipative exchange. Keep the original errors,
preset K₀ and all initial gas and dark-matter integrals. Do not add
the [unresolved cell energy](../entropy-projection/README.md) to the gas.

## What changes

In the same [periodic layer problem](../entropy-viscosity/PROTOCOL.md)
let λ, ΔJ and Δq refer to the unscaled simultaneous prescription after
the accepted fluid step. Define

    Aᵢ = ½ Σⱼ λᵢⱼ (qᵢ−qⱼ)²
    Bᵢ = (ΔJₓ,ᵢ)²/(2mᵢ).

Multiply each face impulse and its work by the same s across the entire
periodic domain. Each plane gains heat sAᵢ−s²Bᵢ. The full certificate
bounds Bᵢ ≤ Aᵢ/2 and Aᵢ−Bᵢ ≥ dᵢ, where d is the local thermal
deficit below K₀. Hence the gain is nondecreasing on [0,1] and the
smallest feasible common scale is

    s_min = maxᵢ 2dᵢ/(Aᵢ + √(Aᵢ²−4Bᵢdᵢ)).

Use zero for each zero-deficit root, including Aᵢ = Bᵢ = 0. Check
the original feasibility condition first. Reject an infeasible
exchange. With rule `full` use one. With `scaled` use s_min.
Scaling preserves antisymmetry, total momentum and energy, reflection
and constant-boost invariance. The maximum makes this a nonlocal
diagnostic. It does not minimize heat over arbitrary independent face
coefficients. The closing paired impulse is recomputed from the
actual post-exchange states and measured transport work.

## Common time and checks

Use the original two flux reconstructions at sides 8, 16 and 32,
with softening 1/16. For each flux, size and rule run both
(C,J) = (192,1) and (384,2). C subdivides the original log interval
from 0.25 to 0.625. J is the last accepted step. Both paths end at
a = 0.25 × 2.5^(1/192). The second interval must recompute transport,
both species' positions and forces and each impulse from the actual
first accepted state. No continuation or checkpoint output.

At each boundary retain the [paired controls](../paired-impulse/PROTOCOL.md#controls)
and [viscous ledger limits](../entropy-viscosity/PROTOCOL.md#checks-and-reporting)
for finite data, positive mass and pressure, the two gravity kicks,
dark-matter drift, gas transfers, work, momentum, expansion, binding
energy, CFL and exchange. Require the previous full-rule first steps
to reproduce the archived trajectories within their original limits.
Reconstruct each unscaled edge and each plane's quadratic response from
the pre-exchange rows. Compare summed masses, momenta, energies, heat
changes and impulses to 10⁻¹⁴ absolute and ratios and velocities to
10⁻¹⁰. Retain the previous 10⁻¹¹ work and energy residual bounds.
Require each minimum K/K₀ and global thermal ratio ≥ 1 − 10⁻¹⁰.
Keep numerical account failures separate from physical verdicts.

Record the integrated heat against initial thermal energy, summed
deficits and excess, peak velocity changes, and minimum and central
entropy ratios. Compare clocks at fixed mesh and meshes at fixed clock.
Do not infer a convergence order from these levels. No longer shock
history or common 3D potential is released.

## Execution

Use one locked Linux release with LTO off and 16 codegen units after
formatting and strict Clippy. Verify source and executable digests.
Run the following exact tests separately on REANA with four CPUs,
four Rayon threads, 10 GiB and single-threaded BLAS and OpenMP. Use
`--exact --nocapture` in the sheet-force example test binary.

* `infall::viscosity::common::tests::minimum_common_scale_and_boost`
* `infall::viscosity::common::tests::reject_wrong_clock_or_restart`
* `infall::viscosity::common::tests::full_matches_first_step`
* `infall::viscosity::common::tests::half_steps_reach_common_epoch`
* Repeat the four original viscosity controls, the two face-ledger
  tests and both paired controls on the same binary.

Require the [independent reader controls](test_common.py) with
one CPU and 1 GiB per test on REANA. Before releasing any trajectory,
check all twelve original viscosity inputs against the saved report
and verify the analytical scaled gain on those states. If all controls
pass submit the 24 cases in separate simultaneous REANA workflows with
the same Rust resources. For limited linear insert `--limited-linear`
before `--paired-impulse`. For Drift run

```sh
./sheet-force --infall --threads 4 --paired-impulse --common-viscosity "$RULE" exchange.visc "$N" "$C" 0.0625 --stop-at-step "$J"
```

Name stdout and ledger files POLICY-RULE-N-C.csv and POLICY-RULE-N-C.visc,
with POLICY equal to drift or linear and RULE equal to full or scaled.
The ledger contains both kick fields, all mass and energy transfers,
the opening and closing impulses and the plane states on every step.
Retain all failures and run `python3 -B check_common.py rows` here.
