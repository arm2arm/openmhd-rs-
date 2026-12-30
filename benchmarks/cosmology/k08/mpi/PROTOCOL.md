# One black hole on divided gas

Registered against `6db8f337c`, before running the new controls. This is a
short source-operator experiment in the units, EOS and physical conventions
of [the serial model](../../../../docs/galaxy/COSMIC_BLACK_HOLE.md). It
changes no driver default or prior failure. The driver must choose the
potential minimum, supply a common clock, maintain the sink orbit and
refresh gravity. Those steps, SFR, winds, restart, hydro and magnetic
evolution are outside this experiment.

* Every rank starts with its own periodic cells and any face copies, its
  unique live stars and the same sink state. Reduce the nearest 41 centroids
  by squared minimum-image distance and global gas index. Keep 40 donors.
  Use the next representable radius above the 41st distance. Only owners
  contribute donor states. Copy the completed donor updates to any local
  replicas. No global gas or star catalogue may be assembled by the source.
  Communication payloads must be bounded by the fixed kernel size per
  tree level plus constant-size collective reductions.
* Within the host aperture, sum nonnegative stellar masses exactly and
  round once to binary64 on the divided path. This can differ in the last
  bits from the serial sequential sum for general star sets. Check ties,
  subnormals, partition independence and overflow. Use exactly matching
  stellar sums in the serial versus MPI comparison.
* Preflight the five existing serial K08 tests and new deterministic local
  peer checks. Require agreement with the serial source, including empty
  owners, plus rejection without a partial commit for mismatched state
  or invalid input. Retain the existing serial rate, boost, donor limit,
  activation, growth and clock criteria.
* Then run a fresh 16³ periodic Cartesian box (1 comoving Mpc/h, γ = 5/3,
  h = 0.678, f64) in independent serial and real MPI jobs at 1, 2, 3 and
  4 ranks. Place the sink on a periodic seam with tied distances. Vary
  gas velocities, use nonzero metals, clouds and deferred energy. Exercise
  a pre-seed call, seed at a = 0.1, a frozen interval, activation at
  the stellar threshold and a subsequent heating interval. Include
  an active donor-limited trial and verify the largest debit fraction.
  Stars are assigned cyclically. Isolate the source on frozen geometry.
* Require bitwise agreement on all sink fields including budgets, sampled
  quantities and a digest over every global index and conserved gas state
  at every checkpoint. No ghost contributes to a total. Check copies
  independently against owners, and require a transfer shared by distinct
  owners for each multi-rank box. Check mass, metals, all momentum
  components and scaled energy including swallowed energy and heat to
  2e−11 times max(1, |before|, |after|, |exchange|). No donor may lose
  more than half its mass within 2e−14 absolute fraction. Deferred work
  must stay unchanged.
* Gate each stage on the previous checks. All tests run on REANA, one
  independent workflow per case submitted concurrently within a stage,
  one CPU per rank, one thread per process, 4 GiB per workflow. Keep
  executable and output hashes and receipts, including any failed trials.
  No long integration and no claim of a coupled cosmological run.
