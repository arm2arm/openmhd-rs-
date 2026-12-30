# How well do the two grids sample the redshift-four source region?

**The anchors select overlapping concentrations of dark matter. The
common mass cut leaves zero eligible haloes in either box at both
epochs.** The lower-resolution group has only 23 dark members at the
start and 25 at the end, below the 64-member catalogue cut. The
higher-resolution group has 203 and 228 members, enough for that
grid's native catalogue but below the equivalent 512-member cut.
The absence of coarse star formation
cannot establish how the same resolved galaxy responds to UV.

[![Projected dark components at the two epochs and peak gas density relative to the star formation threshold](evidence/hosts.png)](evidence/hosts.png)

[Registration](PROTOCOL.md) · [Measurements](evidence/comparison.json) ·
[Observer records](evidence/observers.json) · [Replay and file digests](REPLAY.md)

A [separate ID comparison](ancestry/README.md) traces the same grouped
initial conditions through the AREPO reference runs. It finds 34
matched pairs at the common mass cut by redshift zero. The native
OpenMHD measurements below remain spatial.

## Which locations agree?

At each epoch, take every member of one component and find the nearest
dark particle in the other box within 0.15625 comoving Mpc/h, the finer
friends-of-friends link. The nearest particle may belong to a different
component or be ungrouped. Each direction counts the source mass once.
Since each grid has uniform dark mass, member fractions and mass
fractions coincide.

| Epoch | Direction | In target | Elsewhere | No neighbour | Target mass share | Share at twice the link |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 0.200 | 32³ → 64³ | 20 / 23 | 2 | 1 | 86.96% | 91.30% |
| 0.200 | 64³ → 32³ | 147 / 203 | 1 | 55 | 72.41% | 91.63% |
| 0.205 | 32³ → 64³ | 20 / 25 | 3 | 2 | 80.00% | 80.00% |
| 0.205 | 64³ → 32³ | 149 / 228 | 2 | 77 | 65.35% | 90.35% |

Both directions exceed the registered 50% spatial criterion at each
epoch. This is a **location match**. At the start, 147 fine members
map to just 19 distinct coarse members, with 38 assigned to one
recipient. Increasing the search radius changes the fine-to-coarse
fraction substantially. All queries had full spatial coverage and the
27-image distance check agreed to within 5.56 × 10⁻¹⁷ comoving Mpc/h.

Along the individual source histories, the coarse component retains all
23 opening rows and gains two. The fine component retains 202 of 203
and gains 26. Its smallest member index changes from 8349 to 8345.
Matching by that label alone would lose the continuing group. The
two registered anchors move from a separation of 0.10273 to 0.12103
comoving Mpc/h.

## Why the same mass cut matters

Across the **entire** box at either epoch the native 64-particle cut
selects zero groups at 32³ and 19 at 64³. Each coarse particle has
eight times the nominal dark mass of a fine particle. A common minimum
of 1.75996 × 10¹³ solar masses/h gives 64 and 512 particles and leaves
**zero groups in either box**. Taking the higher exact binary64 mass
floor and rounding particle counts upward gives 64 and 513 and the
same empty selection. A mass-complete comparison of resolved pairs
cannot be made from this sample.

| Selected component | Dark mass | Gas sites | Effective sites | Gas mass | Peak density / threshold | Dense sites | Dense mass |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [32³ start](evidence/start-32.json) | 632.486 | 9 | 6.98 | 95.833 | 0.0540 | 0 | 0 |
| [64³ start](evidence/start-64.json) | 697.797 | 116 | 72.75 | 115.566 | 1.4613 | 4 | 12.341 |
| [32³ end](evidence/end-32.json) | 687.485 | 9 | 7.10 | 98.118 | 0.0616 | 0 | 0 |
| [64³ end](evidence/end-64.json) | 783.733 | 132 | 80.57 | 123.462 | 1.5386 | 4 | 11.715 |

All masses are in 10¹⁰ solar masses/h with h = 0.678. The effective
gas count (Σm)²/Σm² measures the concentration of mass among sites.
Dense gas has physical density above 1.080066913079277 × 10⁻²² kg/m³.
The whole 64³ box contains 11 such sites at the start and 14 at the
end. The 32³ box contains none at either time.

Each selected component ends with a gas-funded black hole of mass
0.002 in these units and no stellar particles. The sole live star
in the fine box has mass 0.1 and belongs to a **different group**
with 81 dark particles, led by row 23631. The 32³ box has no stars.
A whole-box birth count would misidentify what formed near the seed.

## A common aperture

As a check on the change in linking length, count all point carriers
inside 245 physical kpc/h around the opening 64³ anchor. Keep the centre
fixed in comoving coordinates. This is distinct from the moving sink's
neighbour search. The aperture and component inventories overlap.

| Aperture | Dark rows | Gas sites | Effective sites | Gas mass | Dense sites |
| --- | ---: | ---: | ---: | ---: | ---: |
| 32³ start | 38 | 24 | 15.91 | 162.193 | 0 |
| 64³ start | 317 | 279 | 157.14 | 195.627 | 4 |
| 32³ end | 39 | 24 | 15.96 | 164.271 | 0 |
| 64³ end | 326 | 285 | 161.72 | 199.877 | 4 |

The discrepancy in dense gas persists inside this common aperture.
The peak density and dense mass agree with the corresponding component
values in each snapshot. Both apertures include their respective
seeds at the end and neither contains a stellar particle.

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

## Verification

Thirteen REANA workflows completed on 30 December 2026. Seven
[controls](evidence/controls.json) preceded four
snapshot readers, the [joint reduction](evidence/comparison-receipt.json)
and one [figure](evidence/figure-receipt.json). Every dark label and
every baryon assignment agreed across the two searches. The opening
64³ membership and dense selection match the original records.
Compensated volume and baryon sums reproduced their target values
exactly in the four decoded snapshots. This check compares endpoint
inventories only.

The two 64³ uploads [timed out](evidence/upload-interruption.json).
Missing and partial pieces were recovered on the original workflow IDs.
Both commands ran only after all server file sizes matched. The workers
verified every concatenated digest before reading any state. The original
C2 simulation workflow ID for the 32³ parent remains unknown. No solver
was built or evolved here.
