# Rank-owned clipping on moving, irregular Voronoi meshes

14 December 2026 UTC · [Mixed clocks](../../METHOD.md) · [Earlier assembly comparison](../projection/assembly/README.md)

## Question

The moving solver already distributes mixed-clock ledgers, face work,
matrix entries and parts of gas reconstruction. Exact irregular clipping
and validation against every candidate plane still run on every rank
at every drift. Can one rank certify each generator and send just the
contact planes and original vertex definitions to the other ranks?

## Required checks

* Use the current cell owners, with the same Peano–Hilbert cut and
  scheduled commits as the assembly control. Preserve the lifted
  path, all-pairs versus indexed choice and Cartesian product path.
  Keep both orientations of periodic faces and all vertex contacts,
  including planes that do not support positive area.
* Validate the full constraint set at the owner. Reconstruct the
  vertices by exact intersection in the original defining order.
  Keep the original predicate ledger and limits. Match opposite
  polygons exactly in one chart. Publish only after the usual moment,
  manifold, volume, face and smooth-path checks. Bound the number
  of simultaneous packets. Preserve the synchronized parent if
  exchange fails. Never call MPI inside a Rayon worker.
* Test all-pairs and indexed certificates, periodic images, extra
  vertex contacts, mismatched inputs and corrupt packets. Compare
  geometry, quality records and support lists against serial.
  Verify pending restart on a different rank count. Test one-rank
  failure and retry. Keep existing policies and native format intact.
* After Rust and MPI preflight on nnewl2, run the regular wave and
  plane-constrained gas as independent controls. Run a freely moving
  Lloyd case with the previous assembly control and the new mode
  against serial. Require exact agreement on every tick and every
  final native checkpoint. Reject nonpositive states, rejected
  steps, geometric conservation errors above 1e-12, budget errors
  above 1e-10 or projection residuals above 1e-9.
* Report work, payload, time and memory, including negative results.
  Separate the cost of clipping from the remaining replicated geometry
  and operators. This is a fixed-incidence test. A speedup alone cannot
  qualify general distributed geometry or a production default.
