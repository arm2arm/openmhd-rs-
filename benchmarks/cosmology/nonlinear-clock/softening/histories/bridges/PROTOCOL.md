# Which particle links connect the two pairs in the failed clock comparison?

30 December 2026 UTC, after `ef7858cbc` for issue #66. This diagnostic
uses only archived end states at a = 1. [Earlier matching](../matched-objects/RESULTS.md)
found two large gains in membership on the failed edge. The two coarse
groups in each pair share a counterpart under local-only and PM-only
refinement, and separate again under joint refinement. The counts
and group matches are known. The responsible links have yet to be
measured here. No solver setting, halo definition or limit changes.
The [failed comparison](../RESULTS.md) stands.

## Inputs and measurements

Use the original periodic cube of side 100 comoving Mpc/h, all 64³
ordered particle IDs and their binary64 coordinates. Require the exact
[previously checked input hashes](../matched-objects/spatial.json).
Include all four Rust clocks at ε = 0.02 and all three GADGET-4 controls.
GADGET-4 uses ε = 0.01 and a different force resolution. Use coarse
members of 742 and 234278 as the first pair and 5580 and 1549 as the
second. Fix these four ID sets across all seven catalogues.

1. Reconstruct the periodic FoF graph at the original 0.3125 comoving
   Mpc/h linking length, including every possible intermediary. Require
   the same majority component for each ID set as the archived
   largest-overlap match, including its leader, size and overlap.
   Require a strict majority of the original set for each match.
2. Sort minimum-image edges by length, breaking ties by ordered endpoint
   IDs. Measure the first length at which **one component contains a
   strict majority of each original set**. This avoids counting a
   single exchanged particle as a join. Search through 1.5 times the
   original length. Report a lower bound if the event lies beyond it.
   Record the two sides just before union, their contributions from each
   original set, and any ties. Check the transition independently by
   graph traversal below and at the critical distance. A critical edge
   need not be necessary at the registered length.
3. At the registered length, in each joined case find **every single
   edge whose deletion would separate those majorities**. Count the
   resulting pieces, record their overlap and whether the primary would
   remain in [256,512). This is a sensitivity test on connectivity.
   Keep the halo count and the original graph unchanged.
4. For every critical and indispensable edge, measure the separation of
   the same two IDs in all seven snapshots. Report signed margins
   relative to the original length. Distinguish shared physical links
   from connections through different particles. A reversal on joint
   refinement or a change of controlling IDs cannot by itself identify
   an error in the kick or drift. A common direction across independent
   controls would motivate checking those trajectories separately.

## Execution

Run synthetic checks for the periodic seam and inclusive boundary,
connections through outsiders, redundant routes, strict majority and
malformed records. Give each its own concurrent REANA workflow with one
CPU, one thread and 1 GiB. Require these controls before the seven
independent catalogue jobs, one concurrent workflow per snapshot with
one CPU, one thread and 2 GiB. Retain the commands, input hashes, clock
identities and receipts. Check the two coarse ID sets per pair exactly
against a fresh traversal. Stop interpretation on a mismatch. Reading
archived particle files, staging and summarising measurements are local
reductions. No new evolution, fit, tolerance or validation claim.
