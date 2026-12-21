# Restore the first normal moment of the same blended potential

Registered 20 December 2026 after the [constant-normal transfer](observed/transfer.json)
failed all six trends. Retain the same potential, held-out analytic
data, Gauss edge rule, four fixtures and all thresholds. This is
a separate finite quadrature diagnostic of the missing moment.

For the counterclockwise face with unit normal $n$, centroid $x_f$
and vector potential $A$, the continuum product rule gives

$$
\int_f (x-x_f) B'_n\,dS =
\oint_{\partial f} (x-x_f) A\cdot dl + n\times\int_f A\,dS .
$$

Together with $(x_f-c_i)\Phi'_f$ this supplies the complete
first moment about the cell centroid. In the closed cell sum the
two boundary integrals on each common edge cancel. The face
integral of the potential remains. Thus a direct Stokes cell sum
and the sum of first normal moments must agree at the **same**
quadrature even if the quadrature is inexact.

Evaluate the registered continuous blend using the pinned native
Rust coefficients, in a second implementation using a periodic
centroid search. On every face triangle use the existing 3 by 3
Duffy rule for cubic polynomials. On edges integrate both the
circulation and the first moment by the four-point Gauss rule.
Check the polynomial limit, reversal and seam. Require the Rust
edge replay, moment versus Stokes cell comparison, harmonic
cancellation, arithmetic replay and signed face residuals within
$10^{-12}$ scaled. Use the existing $10^{-9}$ mean limit.
Report the maximum spurious vertical field and relative magnetic L1
against the original cubic comparison. No exact answer enters the
quadrature. Require no L1 loss beyond integration uncertainty and
all six strict decreases for further consideration. Stop at 16³
regardless of outcome. This test makes no claim that the polynomial
rule integrates the rational blend exactly.
