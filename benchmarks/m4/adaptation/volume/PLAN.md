# Gas gravity integrated over periodic Voronoi volumes

13 December 2026 UTC · C2 and M4 · issues #13 and #15

This experiment isolates the spatial gas assignment at fixed scale
factor. Use the existing [adaptive gravity fixture](../GRAVITY.md).
No change to the original centroid and retained-site controls. Use the
same periodic unit cube, binary64, G = 1, γ = 5/3, ideal MHD and two
local gas timesteps. The force clock is synchronized. No expansion,
short force, or corrective heat source.

## Spatial operator

For a uniform density within each validated polyhedron, integrate each
tensor product CIC shape over the volume and divide by the cell volume.
Use the x primitive of the linear grid hat, retain the two transverse
hats and sum the signed surface integrals on each outward face in its
owner chart. Cut faces at all three sets of grid planes. On a triangle
of a cut polygon the polynomial has degree at most four. The map
(u,v) = (r,(1−r)s) including its Jacobian raises the maximum degree to
five in r and four in s. Use a three by three Gauss rule on the square.
This is a project method. It uses floating-point polygon coordinates.

Check every row before normalization and periodic folding. Reject
nonfinite weights, total negative roundoff above 10⁻¹¹ or a row sum
or centroid residual above 10⁻¹¹ in force-cell units. Gather with the
same weights. Use one periodic, zero-mode-free spectral solve for gas
and particles. Keep the continuous gas self binding and subtract only
the individual dark matter CIC diagonals when quoting the second energy.
No gas cell count enters this convention. The spectral acceleration
is not required to equal the gradient of the deposited energy.

## Preflight

Verify separable rectangular volumes on 3³, 4³ and 7³ grids, periodic
self images, the uniform irregular gas field and its superposition with
particles. Check the gas mass derivative of the potential, reciprocal
forces, serial versus parallel order, stale epochs, memory budget and
unsupported kernels. Run the existing cosmology tests and the workspace
suite. Start the new dynamical controls only after the spatial tests pass.

## Adaptive comparisons

Run the four original gravity intervals with a new volume assignment
at each change of geometry. Use 64 live particles and 64 initial
gas cells. At 8³ run mixed clocks, equal clocks, a mixed restart after
window two, a no-edit control and an edited run with kicks disabled.
Repeat mixed with 4³ and 16³ force grids. Retain the original positivity,
mass, momentum, mechanical work, mean field, geometry and projection
limits of [the adaptive protocol](../GRAVITY.md). Require identical
within-build restart outputs and agreement to 10⁻⁹ between the two
clock choices on integrated physical values. Report the independent
least-squares, face-mean and limited-face magnetic divergence RMS.
Report potential jumps at edits separately from evolution. Unlike
retained sites, the volume model reconstructs a new constant density
on every receiver. There is no assumption of potential continuity.

At the initial state, each edit and each hydro endpoint compare with
independent tetrahedral sampling on the same PM grid. Refine the
sampling within the tetrahedra without changing the state. Compare
per-cell and particle force errors with those of the centroid model.
Require the finest gas and particle RMS differences to fall below
the coarsest over the trajectory for each mixed case. Report all
nonmonotone results. Check the integrated uniform-density assignment
at every snapshot to 10⁻¹⁰ in grid mean units. Bound the total node
boxes to one million entries per geometry. Report both the bound and
the number retained. These short controls do not establish spatial
convergence of a collapse, energy conservation through shocks or
scaling to 64³.

Each independent dynamical run uses four Rayon workers, one BLAS
thread and 5 GiB. Keep legacy runs and all failures. Use separate
Slurm jobs on available cores and independent REANA workflows.
