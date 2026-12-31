# Adaptive dark pair clocks in an expanding magnetized volume

30 December 2026 UTC, before implementation or execution. Start from
`6b24245a4`. Test whether the validated C1 dyadic clock can subcycle
one interaction in the [live gas and dark reference](../PROTOCOL.md)
without upsetting the measured field, energy and gravity checks.

## Scope and factorization

Keep the existing 8³ + 8³ moving-plane volume calculation, binary64,
G = H₀ = 1, Einstein–de Sitter expansion from a = 1/4 to 5/16 in a
periodic unit cube. Keep γ = 5/3, comoving total density 3/(8π),
16% gas, fundamental amplitude 0.001, initial sound speed 0.12,
transverse Bc = √ρg/4 or zero, the product HLLD reconstruction,
live generators, topological curl and mesh-scaled induction
correction. Keep ε = 1/16, the 32³ compensated TSC mesh and
fully opened reciprocal tree. The homogeneous controls use the
same equations with amplitude zero.

At each synchronized opening use the *full* acceleration on each
dark particle. Reuse the C1 acceleration rule with the parent
width Δ = ln(a₁/a₀) and select the smallest b ≥ 0 satisfying

    Δ / 2ᵇ ≤ H(a₁) √(2η ε a₀³ / |g|).

Zero acceleration requests bin zero. Exceeding the requested
maximum must reject the step. The faster particle owns the pair
clock. Apply equal and opposite short dark kicks at that cadence.
Drift every dark particle on the finest occupied interval. Recompute
the short force at the actual positions. Use the existing scale-factor
quadrature at every level. Count scheduled pair half kicks, including
any fused operations. Record their kinetic changes, force work and net
momentum separately.

Keep the dark PM term, both directions of the exact slab cross force
and both gas volumes at the parent endpoints. Never apply the short
dark force again in the parent kick. Keep gas CFL, moving volumes,
magnetic expansion, full endpoint potentials and measured gas mass
transport unchanged. Save only after the parent step, with the
clock policy bound to the checkpoint. Recompute bins on restart.
No general individual magnetic clock, MPI or performance claim.

## Prerequisites and decisions

Require formatting, locked Linux build, targeted strict Clippy and
independent REANA controls of the reused dyadic dynamics, unsplit
limit, mixed clocks, work, invalid states, synchronized restart,
configuration rejection and preserved volume path. Stop on failure.
Then run two ordinary moving warm guide controls (32 and 64 parents)
and two adaptive homogeneous controls (zero and guide, 32 parents,
η = 1.9 × 10⁻⁸, maximum bin 8). Require the ordinary physical rows
to reproduce the previous archives exactly, apart from build-specific
restart fingerprints. Require all original homogeneous limits and
only bin zero in each null. Stop on failure.

Next run moving warm guides with S = 32 and 64 parent intervals.
At each S use the following independent short clocks.

- Use uniform bin zero as the factorization control. Require
  endpoint RMS differences in periodic dark x and specific q below
  10⁻¹⁰ in code units against the ordinary synchronized trajectory.
- Set η = 1.9 × 10⁻⁸ (32/S)², η/4 and η/16, maximum bin 8. This
  puts the first two nonzero rates on opposite sides of the
  archived initial accelerations near 0.000164 and 0.000232.
  Require at least three occupied bins at the first warm step,
  a mixed clock and nonzero short work at more than one pair
  level. Independently reconstruct the chosen bins from accelerations.
- Use common bin 5 as the finer local reference. Quantify changes
  in both species, force, positions, specific momenta and magnetic
  field against it. Compare each local refinement and report any
  nonmonotone result. Do not select η by that comparison.

Retain the [earlier volume](../PROTOCOL.md) and
[moving mode](../../PROTOCOL.md) limits for **every** trajectory.
Use the original independent quadrature, two-fluid growth, energy,
geometry and divergence reader. Require both species' growth errors
and phase below 0.02 and relative change below 0.001 on doubling
S. Check mass, total momentum and net force, pressure, expansion
and all three normalized magnetic divergences to 10⁻¹⁰, energy
and work identities to 10⁻¹², geometric conservation to 10⁻¹²
and moving-stage residuals to 10⁻⁹. Require short work discrepancies
and net impulse below 10⁻¹² in absolute code units and positive
density and pressure. Keep the uncorrected gravitational energy
defect even when the arithmetic ledger closes. Require byte-identical
synchronized checkpoints starting at halfway and exact continuation
of clock decisions, short work and native diagnostic rows. No
full-history acceptance or production defaults change.

All new tests and evolutions use separate concurrent REANA workflows
for independent ready cases. Use one CPU and thread, 2 GiB and
240 seconds per control, 900 seconds per case. Keep one Rayon,
OpenMP and BLAS thread. Use one locked x86-64 Linux release with
LTO disabled and 16 release codegen units. No longer escalation.
