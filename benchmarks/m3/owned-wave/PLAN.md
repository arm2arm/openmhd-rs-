# Owner wave state comparison (#557, #552)

Freeze before measurement against a0bf966983b82d04b23be664dd34d7952eaf9d73.
Keep the #553 protocol (78750b0f8, benchmarks/m2/shared-solve/profile/PLAN.md)
and #554 geometry fixture (67ae3cb7a). No changes to M2, M3, the historical
launcher and AVX2 failures, or any scientific threshold. No allocation here.

For owned arrays the global ordinal is the prefix sum of smaller ranks'
owner counts plus the local row in increasing CellId order. Empty ranges
participate. The lattice uses whole planes as in projection/team.rs.
Exchange Vec3 defects, increments and both parts of each earlier solution
in this same compact order. Retain the full namespace and counter on the
wire. The stage identity includes step, trial, stage and mesh generation.
Invalidate imports at each change. The lower ID produces the face including
its oriented trajectory image. Apply signed contributions in FaceKey3 order.

1. Compare periodic unit-box f64 rows with the same-build serial reference.
   Start with the #554 two-rank 8³ sparse IDs and repeat on one rank and
   uneven three ranks, also two active plus one idle. Check exact ID/owner
   sets, one solve per face, bitwise stage fields, stage rates, paired
   increments, GCL exchanges, gas totals, magnetic transfers, gauge,
   projection histories with reuse on and off, and diagnostics. Repeat after
   motion, seam crossings, face births and retirements, migration and restart.
   Inject missing, duplicate, stale and wrong-owner records. Require unanimous
   failure without hanging, unchanged accepted scientific state and exact
   retry from a fresh generation. Count fallbacks as separate reference runs.
2. After integration compare the C02 standing 16 jitter sampled reuse 128 3 1 2
   control, eight accepted steps, 1/2/3 ranks. Repeat without reuse. Use the
   original ideal gas, mean field, cleaning, auxiliary origin, face and curl
   definitions, prescribed shear and seed. Require identical STATE, MACRO
   except timing, MEAN, BUDGET, iteration counts and accepted endpoints,
   including cell LS, arithmetic-face and limited-face divergence diagnostics.
   Apply #553 checkpoint seal and byte rules, including a change of layout
   at restart. Keep GCL ≤ 1e-12, driver true residual ≤ 1e-9, solver target
   1e-11, positive density and pressure, scaled gas drift ≤ 1e-10.
3. Record per-rank retained and temporary capacities by array, owner, ghost,
   producer and packet counts through stage, synchronization, rejection,
   migration and retry. No global evolving state or field buffer on any
   distributed rank, including transients. Account for reference, one-rank and
   full output separately. Capture #553 slowest-rank time, mean and maximum
   RSS and worst sum of rank peaks per node. Stop before larger pairs on a
   failed prerequisite. Use #553 pairing and noise rules at 64³/128³.
   Neither a partial kernel nor the eight-step control establishes full-period
   physics, a performance gain or acceptance of the integrated path.
