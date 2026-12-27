# Limiting remote TreePM cells on mixed clocks

Register before the first run. This comparison extends the
[rank-owned method](../PROTOCOL.md) in the synchronized collisionless
box. The baseline already owns particles, drifts and migrates them,
builds local trees and distributes the FFT. The question here is how
many remote particle rows a rank needs between two full solves.

## Method

The default `DistributedTreePm::block_step_to` imports each cell with a
possible neighbour inside the short cutoff. The opt-in
[`block_step_with_active_imports`](../../../../../crates/cosmology/src/domain/evolve.rs)
also checks the slowest active bin k after each drift. For F the
finest occupied bin and j the positive drift number, k = F − v₂(j),
where v₂ counts factors of two in j. At the synchronized endpoint,
on a shared step or with one occupied bin the full tree is required.
Use the physical k even when the work estimate groups bins 7–16.

A pair uses the faster particle clock. Both the sending and receiving
[tree traversals](../../../../../crates/cosmology/src/domain/forest.rs)
can skip a node pair if both highest bins are below k. Shared moments
already bound the highest bin in every subtree. A fast source must
reach a slow target and a slow source must reach a fast target. Send
the whole source cell if any target on the rank can need it. Keep
the opening, pair order, weights, deposition and force kernels. The
[walk](../../../../../crates/cosmology/src/domain/walk.rs) rejects a
full force or a slower nonzero kick on a restricted forest. All ranks
agree on the requested method before modifying state. Full endpoint
trees, the snapshot representation and the default API stay unchanged.

Count sums of received and sent **particle rows** at interior drift
endpoints, and separately at the synchronized endpoint. Exclude the
initial tree, changes of bins at the opening, migrating owned rows,
shared upper moments, packet headers and PM exchanges. Each imported
particle occupies 33 payload bytes in the cell message. This metric
does not measure total communication, peak memory or speed.

## Fixtures and gates

Use the [Rust harness](../../../../../crates/cosmology/tests/rank_owned_treepm/main.rs)
and its [fixture code](../../../../../crates/cosmology/tests/rank_owned_treepm/active.rs).
All runs start at scale factor a = 0.5 in the periodic cube of side
2, with H₀ = G = 1, Ωₘ = 0.3, a flat background, binary64 comoving
positions and canonical momentum q = a v_pec. Use the existing 32³
Gaussian-split TSC particle mesh, Plummer-equivalent spline softening
0.01, the default eight-width cutoff, quadrupole opening angle 0.5 and
maximum bin 16. Use counted work for paired trajectories so elapsed
time cannot move the rank boundaries. Use one worker per simulated
rank, with uneven interleaved initial slices.

At **each synchronization** require exactly one row per particle ID.
Against full imports require identical binary64 bits for the epoch,
masses, positions, momenta, short and total accelerations and short
potential. Compare exact, accepted and covered pair counts, all bin
populations, scheduled pair kicks, finest interval counts and PM
evaluation counts exactly. Require equal globally received and sent
particle counts separately for each reported traffic category.

1. `active_imports_mixed_clocks` compares 1, 3 and 8 ranks to one
   full-import rank on the existing deterministic 600-particle
   clustered catalogue, including the periodic seam. Advance to
   0.51 with η = 0.02, to 0.515 on a shared step, then to 0.53
   with η = 0.02. On both block steps require at least two occupied
   bins and strictly fewer interior receives on **each** parallel
   layout. The shared step must clear the counters. Each `IMPORTS`
   line reports ranks, zero-based step, full and active interior
   receives, full and active endpoint receives and the bin report.

   A second control places four groups of 16 coincident particles
   across the x and y seams at (±0.14, ±0.10, 0.625) modulo 2.
   Particles at y = +0.10 have ten times the mass of those at
   y = −0.10. All cell pairs are inside the cutoff. Advance on
   four ranks to 0.5001 with the shortest-step ratio R = 160
   defined below. Require 32 particles each in bins 7 and 8 and
   256 finest intervals. With one group per rank full imports
   receive 255 × 64 × 3 = 48,960 interior rows. On each of the
   128 odd drifts omit only the two directed slow–slow transfers.
   Require exactly 44,864 receives. The `DEEP` line reports both
   counts and the bin report. This control distinguishes using the
   physical clock from capping it at the last work-estimate slot.
2. `active_imports_restore_across_layouts` compares the same
   600-particle catalogue on two consecutive η = 0.02 block steps
   to 0.51 and 0.53. Restore the synchronized 2-rank particles
   in reverse ID order on 4 ranks with neither tree nor bin history.
   Use active then full imports, and full then active. Require both
   endpoints to match the uninterrupted one-rank full run.
   `RESTORE` reports both layouts, interior receives on each step
   and the final bin report. This checks restart from the physical
   fields in memory. It does not exercise snapshot file I/O.
3. `active_imports_collective_and_single_clock` places 64 equal
   masses at (±0.25, ±0.25, ±0.25) modulo 2 with zero momentum.
   At 0.501 and R = 3 require all particles on bin 2 and unchanged
   nonzero interior traffic on four ranks. `SINGLE` reports both
   counts and the bin report. Repeat with nine deterministic uniform
   particles using the same η. Require three empty owners and full
   agreement with one rank. On four ranks deliberately request full
   imports on rank 1 and active imports elsewhere. All ranks must
   reject the call with epoch, particles and field intact. Require
   an immediate consistent retry with the one-rank bin report.
   `COLLECTIVE` records rank and empty-owner counts and the checks.

For the two prescribed ratios, evaluate the initial one-rank peak
acceleration g_max before choosing η. Use the same η on both paths,
η = g_max [ln(a_end/a_start)/(H(a_end) R)]² / (2 ε a_start³),
where ε = 0.01. This sets the coarse interval divided by the shortest
allowed interval without fixing the solver's actual bin assignments.
The rectangle and cube start at rest. The random fixtures use the
existing deterministic generator and mass normalization.

## Execution

Compile one locked release test binary on Linux and verify its digest
in each independent REANA workflow. Use a single test thread and
`RAYON_NUM_THREADS=1` with no nested teams. Allow 4 GiB per runtime,
eight CPUs for the first name and four for each other name. Retain the
source revision, compiler, binary digest, command, status and complete
stdout including failures.

```sh
cargo test --locked --release -p cosmology --test rank_owned_treepm -- NAME --exact --nocapture
```

These in-memory collectives test the actual distributed solver with a
thread for each rank. They do not measure native inter-node performance.
The shared directory, all-particle drifts and per-drift rebuilds remain.
No conclusions about matched cosmological power or halo counts follow.

## Replay

Save each test's full stdout as `<test_name>.txt` under `rows/`. From
this directory run `python3 check.py rows` with Python 3.9 or later.
The [reader](check.py) verifies the printed bin reports, layouts,
traffic rules and test completion. With the standard `provenance.json`
archive it also checks the archived digests, exit codes and arguments.
It relies on Rust's assertions for the individual particle fields,
collective agreement and conservation of sent and received row counts.
