# Independent linear donor check for the six W40 waves

15 December 2026 UTC. Registration before extracting the donor data.
Use only records that passed the [advective stage checks](ADVECTIVE.md).
Recheck the original catalogue, native stream, predictor stream, clocks,
whole gauge stream and checkpoint hashes. Use the same binary64 states,
periodic unit cube, level-eight step selection, resolved limiter profile
and six frames. Keep the 2e−13 maximum absolute component limit for the
transport term. Run one stage-pair smoke test per frame before committing
resources to the full batch. Retain all discrepancies.

1. For each stage collect the native generator positions, windings,
   centroid offsets and volumes. Recover the instantaneous periodic
   image from the trajectory image plus peer winding minus owner
   winding. Require both oriented incidences for every shared face.
2. Use the positive-side polygon in the owner's local coordinates.
   Form triangles, integrate the centroid, and keep every positive area
   in the transport fit. For generator separation d and deformation
   velocities wᵢ and wⱼ the outward bisector speed at local point r is
   (d·wⱼ + r·(wᵢ−wⱼ))/|d|. Evaluate (r−centroid offset) times that
   speed at three edge midpoints on each triangle. This quadrature
   integrates the quadratic exactly in real arithmetic. Accumulate the
   opposite incidence in its own chart. Divide the resulting first
   moment rate by volume and add the common boost. Subtract the
   independently reconstructed auxiliary velocity.
3. Independently fit the three components of A with the same SVD
   quadratic support as the scalar check. Rebuild the smooth limiter
   using jumps, both endpoint gradients and the two face arms. Only
   faces larger than 64 ε times the smaller cell width squared may set
   a limiter coefficient. Fit all faces, including smaller ones.
4. Choose the owner trace for negative relative velocity dotted with
   its face arm, and the neighbour trace otherwise. Reconstruct the
   gradient by an area-weighted affine least-squares fit to the traces
   minus the receiving potential. Contract with relative velocity.
   Compare each component against the corresponding saved transport
   term. Report sensitivity to reversing the donor, disabling limiting
   and substituting generator motion for centroid motion. Zero-signal
   controls give no evidence of discrimination.

Require finite values, positive volumes and areas, complete face and
owner coverage, rank ten for the centroid fit and rank four for the
face fit. Stop at a failed comparison. Distinguish the raw comparison
from diagnostic checks for ties and rounding. The native geometry is
input to this audit. Independent geometric certification remains with
the original B01 review. A passing donor audit alone cannot qualify
the Riemann flux, screen or full-period solution.


## Revision 2 after the first extraction

The original six first pairs passed. Runs 3214 to 3217 then stopped on
a polygon with zero area in the **stored vertex coordinates**. Runs
3218 and 3219 finished. Four isolated reads (3220 to 3223) found the
first failures at snapshot 26 for the unboosted pair and snapshot 20
for boost 1. In one case the four reported vertices comprised just two
distinct points for owners 35 and 476 across the periodic x seam.
Rounding before taking an edge difference loses the geometry here.

Rebuild a collapsed fan from the exact dyadic generators, retaining
the original area and transport requirements. Trigger this for a zero
fan about the average or one with zero cross products about the first
vertex. Use the independent periodic Voronoi cover and a certified
closed surface. Require the exact owner, peer and periodic image, a
positive exact polygon and a matching oriented vertex cycle rounded to
binary64. Form fan areas before rounding local differences. Record all
reconstructions, including repeats at both stages, and repeat **all
six** extractions. Do not remove faces, insert a floor or change the
limiter, the comparison bound, the simulation or its archived streams.
The first extraction remains a failed check of the vertex-only method.
