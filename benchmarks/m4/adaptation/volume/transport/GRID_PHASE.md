# Gravity grid phase on the boosted trajectories

13 December 2026 UTC · follow-up to the [motion checks](PLAN.md).

The first nnewl2 comparison showed a particle acceleration difference
of about 9e−5 after adding the bulk velocity to both species. This
occurred with both stationary and transported factors. Separate the
response of the bare particle mesh from that of the correction before
choosing the next dynamical change.

At every recorded time compare each signed 8³ boost with its matching
unboosted state, on the same platform. Use the actual positions,
masses, oriented faces and owner IDs on each trajectory. Report maximum
component differences for gas and particles separately.

1. Compare the assigned accelerations and the uncorrected volume
   accelerations. Take the difference of these two boost responses.
   This last quantity includes the change in how the two assignments
   sample the field.
2. Remove the uniform translation u t from the particles alone and
   recompute both species' uncorrected accelerations. This isolates
   the effect of particle phase on the observed path.
3. Remove u t from the gas generators as well. Independently integrate
   each translated volume using 4, 32 and 256 points per tetrahedron
   on each trajectory. Recompute the field and the gathers at that
   resolution. Compare with the equally sampled unboosted case.
   Preserve physical masses and keep the original relative vertices.
   At every level require positive rows with unit sums to 1e−11 and
   reciprocal total force to 1e−10. Compare the sampled laboratory
   response with the recorded integral. Measure the effect of shifting
   both species relative to leaving the mesh fixed. No absolute force
   accuracy threshold is claimed from agreement between frames.

This comparison makes no new hydro update and fits no factors.
A successful displacement of a single sampled state cannot establish
the accuracy of an actively moving gravity grid or repair the work
budget.
