# Compact certificates for predictive Lloyd meshes

Registered 15 December 2026 UTC. Compare the current `--potential
--sync-rows` owner pipeline against the additional `--compact-lloyd`
option on the same release executable. Retain the same Peano–Hilbert
assignment, volume integrals, per-rank work limits, ordered sums,
motion, sound-speed cap, timestep bins and conservative exchanges as
the [prediction experiment](README.md). Keep full vertex supports for
accepted drifts, topology proofs and all magnetic operators.

The temporary geometry in the Lloyd iteration provides the cell
centroid offsets and generator windings. Reuse the validated exact
clipping and contact set, pair both views of every polygon, check
cell closures and box sums, then return the validated geometry by
value. Avoid building a vertex-support catalogue on irregular
predictive meshes. Charge all original support lookups to the same
work budget. A separate sealed packet format can use three 10-bit
defining-plane indices per 32-bit word for up to 1,024 retained
planes including the six box planes. Reject unused bits and out-of-range
indices. Keep three full indices for larger sets. Reject packets from
a different generation, owner or mode. Cartesian products keep
their existing geometric path.

## Tests

1. Compare complete geometry, quality and census against the supported
   rebuild on a non-product fixture including exact degeneracies,
   lifted images and both all-pairs and indexed clipping. Require the
   original work limits. Exercise the codec boundary and malformed
   messages. Check product geometry and inactive paths.
2. Run the locked workspace and MPI build checks before physical trials.
   Use one rank team and a single BLAS thread. Preserve rollback,
   mismatched-mode rejection and the old restart format.
3. On nnewl2 compare the 64-cell periodic irregular gas fixture with
   one 0.1 sound-speed-limited Lloyd correction and the 8³ switching
   wave. Use binary64 code units, γ = 5/3 and unit permeability. Match
   each MPI result to the serial scientific ticks and final native file.
   Split four ranks with two workers each across two nodes. Check a
   pending irregular image from two ranks resumed on four. Compare
   accepted clocks, ownership, work and communication. Require less
   prediction payload for irregular Lloyd motion. Use the same
   forecast and keep rank placement records. Report timing separately.
   A payload reduction cannot establish faster end-to-end execution.
   Stop the affected path on failed checks.

This step leaves the replicated site catalogue, reconstructed
geometry, rollback state and remaining synchronized operations open.
