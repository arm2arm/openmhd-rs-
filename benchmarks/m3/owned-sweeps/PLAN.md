# Owner rows for synchronized periodic sweeps (#556)

Frozen before measurement, 30 December 2026. Compare to SharedSweeps3 at
a0bf966983b82d04b23be664dd34d7952eaf9d73. Retain the reference, historical
failures, defaults and all limits in the #553 protocol (78750b0f8).
No timing or physics qualification from this implementation alone.

## Inventory before changing the solve

* SharedSweeps3 builds whole-domain IDs, change, scales and both volume
  extrema per step. The near path limits the face union and edge list to
  incident faces. rows.rs sends every completed row to every rank. During
  unpack, messages overlap full offsets, entries, defects and scales.
  The entries and row boundaries survive as a full graph with diagonal.
  Each refinement publishes all remainders. Corrections stay incident.
* lattice.rs constructs a global averaged Fourier inverse, work arrays
  and full Krylov vectors per rank. It spreads the rounded mean and
  shifts the solution to potential zero at the first ID. If unsupported
  or unsuccessful, near peers gather all edges. The general component
  search, indices, RHS, potentials and dense factors or sparse.rs CSR
  and PCG vectors are then local copies of global data. The general
  grounded solve omits the first unknown of each component.
* The mixed-clock gas path uses LocalSweeps3 with a common ordinal and
  owner directory, a condition witness and small dense pivot broadcasts.
  Reuse exact scalar summation and sparse PCG. Keep synchronized Euler
  and Heun endpoint weights, refinement and face history separate.

## Required comparisons

1. Use #554 two_rank_sites on the periodic unit cube, f64 in code units.
   Cover stationary, rigid wrap, deformation from the lattice, irregular
   contact, birth/death, dropped trial and retry. Compare Euler and Heun
   to the full reference by both ID words and relative trajectory image.
   Require exact key sets, endpoint presence, raw and weight, exactly one
   lower-ID producer and identical signed transfer magnitude across cuts.
   Allow at most 1e-12 of the larger adjacent endpoint volume in the
   per-face correction difference. Require exact replay for a fixed build.
2. Independently sum signed sweeps per cell. Require GCL at most 1e-12
   relative to max endpoint volume, global compatibility within
   128 eps times the sum of endpoint volumes and absolute incidences,
   and equal/opposite global transfers. Test transport of constant mass,
   momentum, total and magnetic energy densities at the same relative
   limit. This tests geometric transport only. Keep the full wave gate.
3. Ground the smallest ID. Use the existing f64 PCG true residual
   test (1e-13 times RHS infinity norm plus 32 eps times operator and
   solution infinity norms), two refinements at most. Check irregular
   and parallel-image graphs, uneven and empty ranks, incompatible and
   disconnected inputs and one-sided missing edges. Require collective
   rejection without partial publication. No global repair on failure.
4. Record local rows, entries, distinct ghost columns, graph and temporary
   bytes, logical traffic, iterations, residual and worst rank solve time.
   For distributed credit require no fallback, no global graph, no global
   Krylov vector even transiently and fewer owned plus ghost columns than
   cells on each rank of the two-rank fixture. Report replicated inputs
   and single-rank controls separately.
5. Before qualification run #553's 16³ matrix and compare the complete
   STATE, divergence (cell LS, arithmetic-face and limited-face), energy,
   budgets, iterations, restart and sealed checkpoint evidence under its
   exact rules. A correction within tolerance does not excuse a byte
   mismatch. Only after parity, pair the 64³ and 128³ layouts as frozen
   there. Preserve the AVX2 and launcher failures. No new runs authorized.
