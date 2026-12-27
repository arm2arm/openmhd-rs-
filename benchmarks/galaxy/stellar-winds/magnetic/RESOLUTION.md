# Resolution of the isolated disc seed

Registered on 27 December 2026 UTC at frame zero, before running the
following comparisons. The [125 pc input](README.md) already passes the
analytic pressure and identity checks. Test the numerical representation
separately, on the two original 5× samples. Never change the peak to fit
a reconstruction. Use the same volume centroids, identities, sites and
closed physical box. Compare the magnetic input digest to the archived
cell payload. Give each feedback mode its own REANA workflow with 16 CPUs,
16 GiB, 16 Rayon threads and one native thread per library. Require a
completed release build and independent algebra controls first.

## Independent interior diagnostic

At each real cell collect it and all unique owners within two rings of
Voronoi faces. Use real centroids within four times h = V^(1/3).
Fit a free-intercept quadratic Taylor polynomial to the three components
of A with weights 1/sqrt(1 + |d/h|²) in the squared residual. Use an
independent double-precision QR fit. The rows and objective in the
interior match [O1 and O2](../../../../docs/galaxy/BOUNDARY_MHD_SPEC.md#71-exact-selected-rows-support-and-spaces-o1o3).
A fit to an identically zero stencil returns zero. Reject a wall target
with a nonzero stencil. Count stencils with too few rows, more than 256
rows or deficient rank. Any such failure precludes qualification. Retain
measurements on the remaining cells and label any partial case. Never
infer bounded-operator acceptance from this single support, which cannot
test the constrained wall fit, its condition enclosures or its adjoint.

Use the analytic curl at each cell as reference. Report all volume
integrals on the full mesh without trimming weak fields. The relative
vector L1 error is Σ V |Bfit − Bref| / Σ V |Bref|. Compare integrated
energy and the maximum field amplitude to the analytic samples. Measure
magnetic to thermal pressure including the initially metal-free atmosphere.
Report the fraction of reconstructed energy in that atmosphere. Near
the peak radius (6.6 to 7.1 kpc), report the median local full vertical
support width divided by h for disc cells inside the field support.
This geometric measure is a resolution warning, never a convergence proof.

Use two independent divergence operators on both fields. The first is
the trace of the galaxy solver's face-area weighted neighbour gradient.
The second sums shared arithmetic face fields dotted into outward area
vectors and divides by cell volume. The field vanishes near the walls,
whose normal flux is zero. Report Σ V h |div B| / Σ V |B| and max h |div B|
divided by the fixed 0.1 μG peak. A same-polynomial trace identity cannot
replace either measurement.

## Decision

Require a quadratic manufactured potential on an irregular interior stencil
to reproduce its curl to 10⁻¹⁰ in unit scales. Check the two divergence
formulas against a linear vector field in interior cube cells. Reject a
rank-deficient stencil. The 5× pilot must reproduce the registered peak
within 1%, vector L1 and integrated energy within 10%, with no missing
fits. Require magnetic pressure below thermal in every cell, leakage
below 1% of reference magnetic energy, and both integrated divergence
measures at most 0.1. These are additional necessary screens, chosen for
this input. All M2d, gravity and source gates remain in force. A failure
stops the proposed seed from entering a live run. Preserve the records
even if a different gauge or field profile is investigated later.
