# Can withheld samples predict the sign of the physical error?

Diagnostic registered after the failed [screen](README.md), before
making any predictions. This study checks a possible input to a
different objective. It generates no alternative accepted field.

For each of the same four static cases, remove the central potential
sample from its own local fit. Use periodic centroid displacements
divided by $V_i^{1/3}$, a radius of 2.5 in these coordinates, all 20
cubic monomials, and the original row multiplier $(1-r^2/2.5^2)^2$.
Fit the remaining samples, evaluate the polynomial at the omitted
centre, and set $r_i=A_i-\hat A_{-i}(x_i)$. Check full rank and
cubic reproduction, including across periodic seams. Apply the same
Rust compact cubic shared-face Stokes map $K$ with **zero** mean to
$r$. Require unchanged axial component, a vanishing volume mean and
the usual paired budget. Freeze this array before opening any review
data. No optimizer or parameter search is involved.

A smoothing model predicts the missing magnetic variation to be
$K r$. The corresponding estimate of the cubic error is $e_p=-K r$.
For diagnosis only, compare it with $e=B_c-\bar B-B_{\rm ref}$
using the independently integrated fluctuation. Report the volume
cosine, both RMS values and the sign of the physical vector L1 right
derivative along the four fixed screened increments and the two
reference-assisted 16³ increments. Use the full increment norm
where the assumed error is zero. Include the same three regions as
in the [breakdown](attribution.json) for interpretation. The two
reference-assisted directions depend on the target, so this is a
retrospective discrimination check on known failures and controls.

Require positive global alignment on all four fields and every
global sign predicted correctly before considering a proxy-driven
correction. Zero is inconclusive. Reject the model on any miss.
Do not change its sign or tune a coefficient after inspection.
Keep the original accuracy, order and divergence requirements.
