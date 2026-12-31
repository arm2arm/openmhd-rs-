# Collective restart of an expanding box with stellar sources

Registered 30 December 2026 on the source branch at `410071c1d`. These
controls address the [distributed source milestone](../../../docs/galaxy/COSMIC_MPI.md).
Keep the existing single-process G3, wind and K08 bytes unchanged.

Save only at a synchronized endpoint. Require a common path, configuration
and next dark clock. Use a single shared file with an integrity check on
the metadata and each block. Each writer emits its own gas, dark matter
and stars. Persist the draw key, expected stellar mass by parent, stable
IDs and birth data, physical times, source and sink budgets, and the
orbit and activation time of the optional sink. Rebuild the Voronoi mesh
and joint TreePM forces on load. The reader count may differ from the
writer count. Never gather the global catalogue on the root.

## Short controls

Use the existing 4³ dense [collective control](../../../crates/galaxy-sim/tests/cosmic_collective.rs)
in binary64. A periodic 50 Mpc/h box starts at a = 0.01 with 64 gas
cells and 64 dark particles, zero UV, moving gas, γ = 5/3 and the original
force and timestep controls. This includes empty gas owners. Test the
following cases with in-process peers, then compare actual MPI trajectories
in a separate experiment.

1. Reopen the initial G3 state before the first draw. At a synchronized
   endpoint with stars compare the saved records, regenerated force,
   catalogue order and next draw against uninterrupted evolution. Include
   a change in rank count and an ordinary G3 step without a sink.
2. With the optional K08 sink compare the pre-seeding and post-seeding
   states including all budgets and the drawn mass of every parent. Repeat
   a valid step after restart with dark short-range substeps enabled.
3. Refuse a changed draw key, clock, force control or sink selection, also
   on one peer alone. Refuse damaged or incomplete data, including damage
   visible to just one reader. A failed operation must return on all peers
   without replacing a good file. Reopen the intact file after a failure.
4. Check block boundaries, bad rows and a partially filled last block.
   Preserve catalogues exactly, compare new reductions at the existing
   10⁻¹¹ relative allowance, and separately report any force differences.
   No production performance or accuracy qualification is intended.

Run each independent test in its own REANA workflow concurrently, including
the existing serial checkpoint and collective regressions. Use one CPU,
one worker per numerical library, one test worker and 3 GiB per case.
Record workflow, source, executable, command and output hashes and retain
failed checks. Run only the archive readers and build checks locally.
