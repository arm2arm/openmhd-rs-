# Grid phase and the periodic particle pair

14 December 2026 UTC · [Reciprocal control](PAIR_PLAN.md)

Use the original periodic particle mesh (PM) operator in the unit
box with G = 1 and binary64 arithmetic. Omit the particle diagonal.
Keep gas, gas–particle work, all kicks, all paths and solver defaults
fixed. This small, quadratic reference compares work on given
displacements. A change to both energy and force requires a separate
physical accuracy test before it can enter the solver.

1. Translate the same unequal-mass pair from the reciprocal control
   along each axis and the diagonal, through 32 equal subdivisions
   of one grid spacing on 4³, 8³ and 16³ meshes. Compare the original
   cloud-in-cell (CIC) potential and the energy averaged over a uniform
   common shift of one cell in each direction. Check the original
   8³ energy change under the earlier translation.
2. Integrate the deposited energy independently, splitting the phase
   cube where either particle changes voxel. Two Gauss points on each
   subinterval integrate the product of two linear CIC weights exactly.
   Compare to the cubic autocorrelation of a pair of CIC weights.
   Check averaged energy and force under translations, crossing a
   periodic boundary and exchanging labels. Compare the negative
   energy gradient to a five-point difference with step 10⁻⁵ in box
   units. Use 10⁻¹⁰ absolute tolerance for identities and 10⁻⁸ for the
   finite difference. Require a detectable raw excursion above 10⁻⁸.
3. On both saved changing-contact paths on both platforms, use all
   2,016 unordered particle pairs in each interval. Reproduce the
   original pair part of the [work decomposition](pair_work.py).
   Compare the sum and the sum of absolute pair defects for the
   original spectral endpoint force and the averaged energy with its
   own endpoint force. A defect is the energy change plus mean force
   dotted with relative displacement. Check the latter against an
   exact path integral split at every relative grid plane. Require
   zero total force and platform agreement to 10⁻¹⁰.
4. Report the RMS change to the particle acceleration at the endpoints.
   Do not infer force accuracy from work balance. Only consider a force
   accuracy study if both defect measures fall on every interval.
   This comparison does not evolve a replacement trajectory.
