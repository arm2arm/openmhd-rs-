# Can closed face fluxes and nonzero cell diagnostics coexist?

Protocol registered on 20 December 2026 UTC for a static identity
test. Use the same binary64, periodic seed-1 unit cubes, 8³ and 16³,
the two compact potentials with only $A_z$ nonzero, and the background
$(0.3,-0.2,0.4)$. Use the unchanged compact cubic Rust support,
weights and physical polygon moments. No change to a cell field,
registered divergence diagnostic, threshold, evolution or EOS.

## Construction

Give each Voronoi vertex the arithmetic mean of the potential
samples of its four defining generators. Use the same four-owner
key across periodic images. Reject ties, repeated or inconsistent
vertices and unpaired edges. Assign a scalar value at the centre
of each face so the linear interpolant on its triangle fan has
exactly the original cubic polygon average. For a face with triangular
area fractions $w_j$, boundary samples $a_j$ and cubic average $F$,
the centre value is $3F-\sum_j w_j(a_j+a_{j+1})$.

An oriented edge carries $(a_i+a_j)(z_j-z_i)/2$, the integral of
this linear potential. A triangle's flux is the sum around its
edges plus the background normal flux. Shared-edge cancellation
must make the cell sum zero to roundoff. Check the integer identity
independently for every cell and edge, before applying the values.

On each face triangle the normal field is constant. Recover the
magnetic mean a second way by summing signed triangle flux times
triangle centroid relative to the cell centroid and dividing by
volume. This follows by integrating the divergence of $x_k B$ on
a closed cell. Compare every component with the original Rust cubic
cell field. Repeat with zero potential on the outer vertices while
preserving the cubic average on each polygon. The two assignments
should give different normal fluxes and the same cell averages.
This construction tests the information carried by the averages.
It does not approximate a unique physical trace.

## Checks

Require three faces per edge on these nondegenerate fixtures and
zero oriented incidence sums in integers. Check synthetic orientation
failure, uniform gauge shift, nonzero circulation and an independent
linear triangle integral. Require residuals below $10^{-12}$, scaled
by $B_*=1/0.35$ in the unit cube, for the two local flux balances,
cell mean replays, paired Stokes totals and the original arithmetic
diagnostic. Use the existing $10^{-9}$ magnetic mean criterion.
Read all three raw RMS values from the original native diagnostic
arrays and keep the original first-refinement decisions. A passing
identity check cannot qualify the spatial test, the Riemann normal
field, the moving gauge, or a changing topology. Stop at 16³.
