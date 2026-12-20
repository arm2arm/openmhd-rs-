# Sixth-order shared-face control for the B01 opening

Register on 20 December 2026 UTC before measuring this independent
Cartesian control. The [four-width fit](SPLIT_SYMBOL.md) attenuates
the wave already at time zero. The [compact trial](COMPACT_SPLIT.md)
recovered more of the wave and increased all three raw divergences.
Check whether interpolating the unmodified point potential to a higher
order helps on the initial cubes. Do not use the analytic magnetic
field in the reconstruction or change an evolution or checkpoint.

## One choice from polynomial moments

For point data $u_i$ at spacing $h$, compute the midpoint $p_i$ between
samples $i$ and $i+1$ and the mean $s_i$ over the width centred at $i$.
Use periodic line solves in each coordinate. Impose reflection symmetry
and exact constant, second and fourth moments on the shortest symmetric
right hand side with a three-diagonal left hand side. Odd moments through
degree five then follow by reflection. These equations uniquely give

$$
p_i+\frac3{10}(p_{i-1}+p_{i+1})=
\frac34(u_i+u_{i+1})+\frac1{20}(u_{i-1}+u_{i+2}),
$$
$$
s_i+\frac{17}{206}(s_{i-1}+s_{i+1})=
\frac{93}{103}u_i+\frac{27}{206}(u_{i-1}+u_{i+1}).
$$

For each positive face of a cube interpolate in the normal direction
and average in both transverse directions. Scatter each area-weighted
normal cross the resulting potential once with opposite signs.
Divide by volume and add the harmonic guide. The line inverses make
the effective support global along each line. These coefficients do
not depend on the input wave.

## Comparisons

Use the original 8³ B01 shear catalog and all six initial states
(standing and travelling, rest and the two registered boosts). Refine
the travelling rest case to 16³ and 32³ regular cubes. Keep the unit
periodic domain, $\gamma=5/3$, permeability one, binary64,
$k=(1,2,3)$, wave amplitude 0.1, pressure 0.1, unmodified conserved gas
integrals and centroid A. Use Rust 1.85.1 with rounded unit charts and
portable wave arithmetic. Use one CPU and 4 GiB per initial state.

Before these cases check constant and polynomial moments, cyclic
boundary coupling, mean preservation and cancellation on a matching
discrete gauge gradient. Independently predict each B component by
substituting a harmonic into the equations. Compare each cell to
2e−11 absolute. Retain the 1e−10 gas budget, 1e−9 scaled mean, positive
density and pressure and 1e−8 normalized frame limits. Compare with
the recorded original and projected compact magnetic L1 errors on 8³
and the earlier symbol predictions on finer meshes. Report each raw
RMS divergence (linear least squares, arithmetic and limited faces)
and adjacent field orders. A lower L1 at every resolution than both
controls supports further accuracy study. Preserve every increase in
raw divergence as a limitation. Stop before any evolution. This test
does not qualify a moving stencil, gauge invariance for sampled continuum
gradients, a full period or a change to any acceptance criterion.

The [eight measured openings](../../../tests/reference/m2c_oblique_wave/curl-control-20261220/README.md)
include both the field improvements and the higher 8³ raw divergences.
