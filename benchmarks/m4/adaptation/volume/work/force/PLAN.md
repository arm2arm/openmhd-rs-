# Periodic particle force accuracy before a live change

14 December 2026 UTC · [Earlier work comparison](../PAIR_RESULTS.md)

The earlier phase average removed the common translation dependence
of the CIC particle interaction energy. It also changed the RMS
acceleration by about 0.66. A small work residual on frozen trajectories
cannot establish that the forces improved.

Use the unit periodic cube, G = 1, scale factor one, binary64. Compare
only the particle–particle force. Keep the two gas assignment paths
and their three saved snapshots per platform. Ignore no particles.
Remove the diagonal and retain the homogeneous neutralizing background.
Never feed the new forces back into the stored velocities or positions.

## Reference and controls

1. Evaluate the zero-mean periodic Newtonian potential and acceleration
   by a direct Ewald sum independent of FFTs, deposition, octree and
   the production short-range kernel. Check two Gaussian splits,
   sign, periodic seams, exchange symmetry, scaling with box size,
   the near-field limit, half-box zeros and the negative gradient.
   Reject coincidence. Require split agreement to 10⁻¹¹ times
   max(1, absolute reference) per component on all comparisons.
2. On each saved frame evaluate the original spectral CIC force and
   the [common-phase energy derivative](../phase.py) on 8³, 16³, 32³
   and 64³ grids. Check Rust CIC against the independent NumPy
   implementation. On 8³ also recover the RMS change previously
   measured at each endpoint. Keep the particle diagonal out of
   every energy difference.
3. At 32³ and 64³ include the existing Rust CIC and TSC compensated
   Gaussian split with a fully opened mutual octree. Use the existing
   0.0015 Plummer-equivalent spline softening from the static
   [tree comparison](../../../../../../crates/cosmology/examples/treepm-audit.rs).
   Verify that all separations exceed 2.8 times that length. At
   8³ and 16³ the short-range cutoff would violate the half-box
   requirement. Do not silently change the split or soften the target.
4. Test isolated unequal-mass pairs in the same periodic box at
   separations 1/16, 1/8, 1/4 and 3/8, along an axis, a face diagonal
   and a space diagonal. Translate each pair to four common grid phases
   including a wrapped placement. Report relative vector RMS error
   and maximum relative error by separation. These are point targets,
   not a continuum model of extended CIC clouds.

Require finite values, total internal force below 10⁻¹⁰ in each
component, and the two archived platforms and independent CIC replay
to agree within 10⁻¹⁰ in code units. For the contact trajectories
report the full 64-particle relative RMS error at every snapshot,
plus the signed and interval-absolute work defect using each method's
own energy and mean endpoint forces. Compare the signed energy change
to the independent point reference. The arbitrary zero of a truncated
short-range potential cancels in each difference.

Screen the phase average against spectral CIC at the original 8³.
Require no worse RMS error at every saved frame and every pair
separation before considering a live replacement. For the split
alternatives compare force and work at equal resolution separately.
Record adverse results. None of these diagnostics accepts gas forces,
close softened encounters, tree opening error or a time integration.
