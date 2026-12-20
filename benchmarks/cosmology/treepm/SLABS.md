# Distributed long-range gravity

20 December 2026 UTC · [TreePM](README.md) · [Interlaced moving gas](../../m4/adaptation/force_reference/INTERLACE.md)

## Protocol before measurements

Exercise the actual periodic long force in the hybrid TreePM calculation.
Keep the existing reciprocal short tree, Gaussian split, TSC window, force
normalization, zero mode and Nyquist rule. Distribute the PM source and
target rows in contiguous ranges of the input catalogue. Preserve serial
scatter and gather order and both x, y, z transform orders. Keep the
reference solver and rank-zero output format available.

1. Require bitwise equality of every long acceleration against the serial
   implementation on odd and even grids. Include ordinary CIC, compensated
   Gaussian CIC and TSC, periodic seams, a moving gas fixture with volume
   CIC, and a compensated pair of interlaced particle lattices.
2. On two nodes include uneven work, idle ranks, multiple workers, bad
   input on only one rank, and damaged peer data. No invalid case may
   return a field on any rank. Require exact recovery on an immediate retry.
3. Count nodes held in each slab orientation, local source and requested
   field nodes, FFT lines, communication and elapsed time. Each orientation
   must sum to exactly N³ cells. There must be 12 N² one-dimensional
   transforms including the three inverse fields. Report memory for the
   full process separately from logical grid counts.
4. After the small tests, compare the existing 16³ and 64³ TreePM
   particle fixtures at a fixed rank count against the original MPI path.
   Keep the same process layout within each pair. Require identical binary
   output including the reduced short field, potential and total force.
   Report slowdowns. Keep particle storage in the tree, geometry storage,
   trajectory and convergence checks distinct.

The static cosmological fixture uses comoving length 50 Mpc/h, G = 1,
binary64, periodic boundaries, quadrupole opening 0.3 and spline softening
0.02 in box length units. The force mesh has twice the particle side.
The gas control uses a periodic unit cube, G = 1 and binary64 volume
weights. A force comparison alone cannot establish full cosmological
evolution or qualify the remaining M3 geometry and M4 energy gates.
