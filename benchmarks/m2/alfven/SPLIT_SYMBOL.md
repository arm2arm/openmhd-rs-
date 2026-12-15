# Fourier response of the opening shared-face curl

Register this diagnosis on 15 December 2026 UTC, before evaluating the
symbol. The first-step comparison at Rust source `0b5f630e7589ea88421a1cde7909000b3ebf71c8`
showed only a 0.648% reduction in field error from two screened initial
corrections despite much smaller raw divergence. Quantify how much of
the remaining error the linear operator can represent on the regular
opening grid. This calculation cannot qualify an evolved wave.

Use the unit periodic Cartesian grid, binary64 wave data, $k=(1,2,3)$
and circular transverse field of amplitude 0.1. Use the same point
potential and harmonic field as the solver. Derive the quadratic
least-squares response independently with exact rational weights. For
radius $R$ in cell widths, include integer offsets with $|r|<R$ and
objective weight $(1-|r|^2/R^2)^4$. Integrate the fitted polynomials
over both unit square faces perpendicular to each axis. Average the two
owner fits and difference the shared values. Require exact cancellation
on constants, exact first and quadratic moments, odd symmetry and the
same positive screened diagonal on each axis after periodic folding.

For the original four-width stencil replay all twelve archived time-zero
traces, each with 512 cells. Predict both the centroid-potential and
two-correction initial fields using the Fourier symbol alone. Require
each potential, magnetic and analytic target component to agree to
2e−11 in code units. Require agreement in the normalized magnetic L1
to 2e−11 and exact native stream digests from the first-step review.
Stop on disagreement before comparing alternatives.

For $N=8,16,32,64$ predict the original, two-correction, two
mesh-scaled solves and unscreened minimum-L2 response. Report the
unrepresentable component parallel to the discrete derivative,
the norm of the derivative relative to $2\pi|k|$, the angle to the
continuum direction and the potential amplification. Compare the
same quadratic fit with the existing 2.5 and 2.25 width radii. Report
all results and keep node and solver defaults unchanged. These are
uniform-grid diagnostics only. Moving-mesh stability, support rank
under deformation, F01, C02 and the raw divergence gates require
separate evidence.
