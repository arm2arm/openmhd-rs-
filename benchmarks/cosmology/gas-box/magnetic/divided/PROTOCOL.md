# Carrying a field on the divided gas mesh

Register the controls for [#561](https://github.com/arm2arm/openmhd-rs-/issues/561)
before measurement. Reference revision `8f1bc4620` contains the single-process
expanding gas from #550 and the integration changes in draft #551.
The distributed option is separate. Keep the existing defaults. This
comparison cannot qualify a magnetic shock, a galaxy or a field strength.

## What must agree

Use the single-process carried-field equations in
[carried.rs](../../../../../crates/galaxy-sim/src/magnetic/carried.rs)
and its force, damping and heat modules. The cosmological variables are
comoving position, u = a² dx/dt, ds = dt/a², gas energy per unit mass in
units of u², and √a times the comoving magnetic field. Use binary64,
γ = 5/3, a periodic cube, a fixed number of cells, the common gravity
clock and no stellar source, sink, refinement or coarsening. Compare
zero and nonzero fields, including a nonuniform periodic potential on
moving cells. Retain the single-process path, including the failed
external growth comparisons in [the main study](../README.md).

1. Split a deterministic periodic 16³ gas lattice (4,096 sites) into 1,
   2 and 3 ranks. The three-rank partition has 1,024, 1,024 and
   2,048 owners. Include a smaller empty-owner layout as a control.
   At initialization and after motion compare owned potentials, fitted
   fields, gas contents, mass, magnetic work, heat given and taken,
   expansion gain, and gas plus magnetic energy. Require a real change
   of ownership in the sorted case. The ordered stable cell labels must
   be a permutation of the original labels and match the reference.
2. Keep the original two-ring, radius 4 V^(1/3) quadratic reconstruction,
   in ascending global row order. Match every cross-rank pair at the
   common face with equal and opposite momentum and energy transfer.
   Check the two existing volume-weighted divergence diagnostics
   Σ V h |D| / Σ V |B| using the linear-gradient trace and arithmetic
   face flux respectively. The zero-field ratio is undefined and its
   numerator must be zero. Count fallback fits separately.
3. For identical input require identical reconstructed rows, pair
   transfers and labels. For evolved states require relative or absolute
   error at most 1e-11, normalized by max(1, |reference|), including
   reported diagnostics. Reject nonfinite states and require positive
   mass and internal energy. Compare aggregate change of conservative
   quantities and energy ledgers to the reference under the same test.
   A failed step must leave owned records and accounting unchanged.
   A changed-layout restart must meet the same limits as continuation.
4. Reject stale or inconsistent records, incompatible ranks and
   unsupported modes before advancing. Preserve all old restrictions
   outside the opt-in path. No gathering of the gas or potential for
   reconstruction, transport or force evaluation. Report owned and
   ghost counts, reconstruction support and MPI traffic, together
   with complete step times. Keep comparison-only reads and file I/O
   separate from solver memory and timings. Report any cases where
   a stencil spans the domain.

The galaxy stage follows periodic parity and reuses the same operator,
without feedback or changes to the cell count. Account for all remaining
global phases separately. No performance threshold or scaling claim.

## Execution

Compile, format, lint and run each check on REANA. Submit independent
ready cases separately, with one thread per MPI rank, and retain every
failure. Use no external radiation data. An incomplete stage remains open.
