# Sampling at the matched source location

**Partial measurement on 30 December 2026.** The nearest 32³ dark
particle used in the redshift-four experiments belongs to a component
of 23 dark particles. Its component at a = 0.205 contains 25. Both
fall below the 64-member floor. The nearest-location comparison
cannot support a measurement of star formation in a resolved halo
at both resolutions.

[Registration](PROTOCOL.md) · [Controls](evidence/controls.json) ·
[Opening record](evidence/start-32.json) · [Endpoint](evidence/end-32.json) ·
[Receipts](evidence/observers.json)

| 32³ measurement | a = 0.2 | a = 0.205 |
| --- | ---: | ---: |
| Dark rows in anchor component | 23 | 25 |
| Assigned gas sites | 9 | 9 |
| Effective gas count | 6.980 | 7.096 |
| Gas mass (10¹⁰ solar masses/h) | 95.833 | 98.118 |
| Peak gas density / eligibility threshold | 0.05399 | 0.06160 |
| Gas sites above threshold | 0 | 0 |
| Dark rows inside common physical aperture | 38 | 39 |
| Gas sites inside that aperture | 24 | 24 |

The endpoint includes a single seed and no stars. The common
physical aperture is 245 kpc/h around the opening 64³ anchor.
The point assignment and the aperture measure different samples.
The effective count is (Σm)²/Σm². No native group limit is relaxed.

The seven observer controls and both 32³ workers passed on REANA.
A [transfer interruption](evidence/upload-interruption.json)
left the 64³ inputs incomplete. Both original workflow IDs were
retained for recovery. No joint verdict follows from this partial set.

The [published 64³ opening measurement](../dense/evidence/z4.json)
has 203 dark rows and 116 gas sites with four over threshold.
The shared nominal selection requires 64 coarse or 512 fine members.
The published fine target fails that second count as well. This
comparison of existing counts leaves the spatial association and
source-era retention to the registered observer replay.

[How to replay the verified records](REPLAY.md)

## What can be matched

The [earlier check](../../../cooling-tables/coupled/parents/PROVENANCE.md)
recovered all 32,768 initial coarse groups by joining fine sites at
z = 63. At z = 4, the selected 64³ dark row 126830 and its nearest
32³ neighbour 13041 are 0.10273 comoving Mpc/h apart in a box of
width 50 comoving Mpc/h. Our test keeps these two original locations.

* **Initial phases.** In C2, `24caf2695:crates/galaxy-sim/examples/cosmic-box.rs`
  calls `Universe::sort` every 64 steps without stellar sources. The
  parent dumps at steps 237 and 446 follow three and six spatial
  permutations respectively. Each stored dark row contains only mass,
  three coordinates and three velocity components. None of the seven
  words records the initial lattice ID. Row overlap between resolutions
  cannot establish a shared origin.
* **A single source run.** The C3 driver at `9f183e1c2` imports the
  [dark rows in order](../../../../../docs/galaxy/COSMIC_MPI.md#start-with-an-evolved-halo).
  Its source branch skips the periodic sort and
  [the sorting method](../../../../../crates/galaxy-sim/src/cosmic/order.rs)
  rejects an active source model. This contract permits comparisons of
  dark row sets along a single source trajectory. We verify the count
  and mass sequence and retain both membership lists. Constant mass
  by itself could not detect permutations.
* **Between resolutions.** Reconstruct dark friends-of-friends groups
  separately in each frame at 0.2 initial mean spacings. Use a sparse
  periodic breadth-first search and verify all labels against the
  [independent union-find code](../../../../../scripts/cosmic_groups.py).
  Retain the component containing the registered source anchor for
  measurement even if it is too small to enter the halo catalogue.
  Assign each gas site, stellar particle and sink to the closest dark
  row within one native link. The second spatial search checks each
  assignment. These component masses exclude unassociated material.

## Evidence boundary

The a = 0.2 states are exactly the parents of the
[#546 paired experiments](../../../ultraviolet/paired/PROTOCOL.md).
The paired driver deletes its temporary checkpoints after measurement.
The endpoints here come from the [direct H/He runs](../../../cooling-tables/coupled/VOLUME.md)
on those inputs, also with synthetic UV, seed 17, eight MPI ranks,
particle blocks, kinetic winds and a single K08 seed. These runs
advanced 57.93 Myr with a 0.05 dex radiation cap. The lower resolution
used nine source steps and the higher fifteen. An endpoint difference
can reflect both spatial resolution and the timing of source updates
and stochastic draws. These are separate histories from the 27/54-step
experiment and the [zero-UV runs](../README.md).

The gas is primordial with γ = 5/3. There is no magnetic field,
private FG20 input, self-shielding or pre-existing stellar history in
this comparison. The evolving CMB and UV do not recalibrate the
[fixed density criterion](../../../ultraviolet/reference/README.md).
The earlier pressure misses, the [C2 failures](../../../gas-box/arepo/README.md)
and the [original failed source steps](../dense/RETRY.md) stand.
These two grids and one selected location cannot determine population
statistics, physical reionization, a converged rate or zoom contamination.
A material match requires persistent initial IDs or a verified map
through each sort. Resolving this particular target also requires
finer sampling on both sides of a comparison at common physical mass.
