# Can an arithmetic-divergence descent step on shared traces repair the first refinement?

Registered on 2026-12-20 before the experiment. This is a static, opt-in
benchmark of the localized [CF-SPACE check](../../../docs/galaxy/M2C_SHARED_FACE_VALIDATION.md#paired-refinement-protocol).
The native 2.5-width cubic shared-face curl passes the finest field-error
limit, yet every independent raw divergence RMS rises from 8³ to 16³.
The same increase occurs on the analytic cell averages. The question here
is whether moving the shared potential traces in a direction that reduces
the arithmetic diagnostic can repair that first refinement and what the
change costs in physical magnetic error.

## One trial, fixed in advance

Use the four original seed-1 periodic unit-box fixtures at 8³ and 16³,
with the localized xy and xyz potentials in component z, imposed mean
(0.3, −0.2, 0.4) and field scale 1/0.35 in code units. Use binary64.
Rebuild the original periodic SciPy Voronoi polygons from the archived
generator words. Check the metric input digest, volume and centroid words,
and replay the archived cubic field through the native external-field
diagnostics. Reject mismatched geometry, samples or diagnostics. Use the
archived volume integral with its surface-based uncertainty only for
evaluation. This static operator has no time integration, fluid or EOS.

Let $F_f$ be a vector potential averaged over one face. Orient its unit
normal $n_f$ from left owner $l$ to right owner $r$ in the stored periodic
image. Define $C$ by adding $S_f n_f\times F_f$ to the left owner and
subtracting it from the right, then dividing by each cell volume. Define
$D$ by the same signed scatter of $S_f n_f\cdot(B_l+B_r)/2$. Here $S_f$
is face area. Use cell masses $V_i$ and face masses $w_f=S_f d_f/3$,
the sum of the two Voronoi pyramid volumes for generator separation
$d_f$ in that image. With these inner products,

$$
(D^*q)_i = (2V_i)^{-1}
  \sum_{f\ni i} S_f n_f(q_l-q_r),\qquad
(C^*u)_f = (S_f/w_f)(u_l-u_r)\times n_f .
$$

The first sum uses the **same** oriented vector for both owners.
For the original cubic field $B_0$ set $q=DB_0$, $G=C^*D^*q$,
$H=CG$, $s=DH$. Perform exactly one line minimization

$$
\alpha=\langle q,s\rangle_V/\langle s,s\rangle_V,\qquad
B_1=B_0+C(-\alpha G).
$$

A zero direction leaves the field unchanged. Both the direction and the
step use only geometry and the reconstructed field. The update is a
paired correction to the face potential, with no change to the imposed
mean. This adds independent face traces to the cubic construction.
It does not establish representability by the original centroid fit.
No repeated steps, parameter scan, analytic fitting or diagnostic changes.

## Checks and stop

* Control weighted adjoint identities, periodic orientation reversal,
  constant-field and gauge invariance, mean cancellation and the line
  minimum. Use scaled tolerances of $10^{-12}$. Require the signed
  arithmetic-face mean and the independently summed face diagnostic gap
  within $10^{-12}$ of the field scale, mean within $10^{-9}$ and
  reference uncertainty within $10^{-5}$.
* Report the physical volume-weighted vector L1, its ratio to the
  volume-weighted L1 of the analytic fluctuation and the raw dimensional
  RMS of the native cell least-squares, arithmetic-face and limited-face
  diagnostics before and after the step. Record every adjacent change.
  Keep the original three-level order limit of 1.8 and finest relative
  error limit of 0.1 unevaluated in this two-level screen.
* If the minimum achievable arithmetic RMS along the 16³ direction
  still exceeds the original 8³ RMS, no step length in this direction
  repairs strict decrease without worsening the coarse arithmetic RMS.
  Quantify the gap, using the orthogonal residual of the line fit.
* Stop if any corrected RMS fails strict decrease for either monomial.
  No 32³ or moving successor is authorized by this protocol. A positive
  two-level result would still require an independent full ladder and
  the remaining spatial and moving gates.
