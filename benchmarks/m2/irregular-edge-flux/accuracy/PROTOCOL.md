# Can one shared edge integral give an accurate face flux?

Registered 20 December 2026 UTC. This static diagnostic follows
[the two compatible traces](../README.md). Local balance alone could
not distinguish their accuracy. Here the quantity under test is the
signed integral of the fluctuating magnetic field through each
oriented polygon, in field times area. The comparison uses one
reconstruction fixed before looking at any reference fluxes.

## Candidate

Use the original 8³ and 16³ periodic unit boxes, seed 1, both
localized potentials xy and xyz, unchanged physical scales and
binary64. Use the shared cubic fit at each cell centroid, radius
$R_i=2.5 V_i^{1/3}$, with the same samples of $A$ up to a common
constant shift. At a point $x$ use the weighted average of all
polynomials with weights $\max(0,1-|x-c_i|^2/R_i^2)^4$ in the
nearest image. A continuous blend avoids a discontinuity when
incident owners change. Require radii below half a period and
positive total weight. Integrate once per unoriented edge by the
four-point Gauss rule, using the canonical direction from lower
to higher vertex index. Sum around each counterclockwise face
with the incidence signs. This rule reproduces a common cubic
on an edge. It need not integrate the varying blend exactly.

Validate the polygon chart, its normal, area, oriented incidence
and centroid, reject ambiguous edges, and check cancellation on
each cell using integer incidence before evaluating a potential.
Add the prescribed uniform field $(0.3,-0.2,0.4)$ separately.
Check reversal, a polynomial integral, a constant shift, periodic
images and malformed input. Test the original cubic cell curl too.

## Independent measurements

Preserve the original metric and cubic records. Compute reference
circulations from the analytic potential by adaptive line integration
with the existing cutoff bounds, polynomial plateau, order 24
transition rule and periodic support test. Propagate absolute segment
uncertainties to each polygon. Independently integrate the analytic
curl $(\partial_y A_z,-\partial_x A_z,0)$ over the surface using
triangle quadrature and embedded subdivision. Require scaled
area-weighted absolute uncertainty and surface versus line discrepancy
each below $10^{-5}$. Report both and the largest discrepancy. The
embedded difference is a check, not a rigorous error bound.

Compare with the two earlier vertex assignments and with arithmetic
averaging of the original cubic cell fields. Also evaluate the latter
operation on independently integrated exact cell means. Separate
the signed face residuals due to interpolation of exact cells and
those due to reconstructed cell error. Reduce each contribution to
a signed sum per cell divided by volume. Reproduce the archived
arithmetic divergence to $10^{-12}$ scaled. Report their volume
RMS and correlation, including cancellation. Check signed balance
for both the fluctuating and total candidate flux to $10^{-12}$
scaled on every cell. The field scale is $B_*=1/0.35$ in this box.

Primary error is $\sum_f|\Phi_f-\Phi_f^*|/\sum_f|\Phi_f^*|$ for
fluctuations. Also report total absolute error divided by total area
and $B_*$, and maximum pointwise normal error divided by $B_*$
with propagated uncertainty. Require lower primary error than
sampled, zero and cubic arithmetic controls beyond uncertainty
on every fixture and a decrease on refinement for both fields
before recommending more tests of the blend. No parameter tuning.
Stop at 16³. Preserve the three original cell diagnostics, both
first-refinement failures for each, and all registered thresholds.
No changes to cell averages, Riemann fluxes, defaults or evolution.
