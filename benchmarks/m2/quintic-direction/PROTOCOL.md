# Can the quintic field predict a useful correction?

Registered on 21 December 2026 UTC for the static localized data at
`8cc525a2`, before evaluating this test. The [quintic](../quintic-stokes/README.md)
already improves physical L1 on all four grids and fails the six raw
divergence trends. The [screen](../irregular-screened/README.md) reduces
each individual RMS while increasing physical L1. The earlier
[withheld-sample estimate](../irregular-screened/PREDICTION.md) got three
of six L1 slope signs right. This retrospective falsification test has
no adjustable parameter, new evolution, higher resolution or change
in acceptance.

## Predict before scoring

Use the original periodic unit cube, seed 1 Voronoi meshes, 8³ and
16³ sites, localized $A_z$ with xy or xyz dependence, volume weights
and harmonic field $(0.3,-0.2,0.4)$. Binary64 and the original code
units apply. No gas or EOS enters. On identical inputs let $C$ be the
2.5-width shared cubic field, $Q$ the quintic Stokes field and $S$
the screened cubic. All three are computable from sampled potentials
and geometry alone. Seal the error estimate $\hat e=C-Q$ separately,
reading only the recorded cubic and quintic binary replies from the
pinned archive. No reference field, cutoff location, divergence,
corrected field or fitted scale enters the prediction.

Score against $e=(C-\bar B)-T$, using the independently integrated
cell-average fluctuation $T$. Test the same four $\delta=S-C$ as before,
and separately the two 16³ directions from the [axial controls](../irregular-components/AXIAL.md)
minus $C$. Those two controls used the reference and the original
coarse caps. They are never vertices of a target-free blend.

For normalized volumes $v_i$ evaluate

$$
s(e,\delta)=\sum_{|e_i|>0} v_i\frac{e_i\cdot\delta_i}{|e_i|}
 +\sum_{|e_i|=0} v_i|\delta_i|,\qquad
\Delta(e,\delta)=\sum_i v_i(|e_i+\delta_i|-|e_i|).
$$

Require positive volume cosine on every grid and all six right
derivative signs correct before crediting the proxy. Zero is
inconclusive. Also report finite change signs and twice the original
volume-averaged integration uncertainty. For nonzero measured errors
an uncertainty $u_i$ changes the directional term by at most
$2|\delta_i|\min(1,u_i/|e_i|)$ by the triangle inequality for the
unit vectors. At zero allow $2|\delta_i|$ for any positive uncertainty.
Report this sensitivity separately.

For diagnosis compare both estimates' volume cosines in the plateau
($r\le0.2$), cutoff ($0.2<r<0.35$) and exterior ($r\ge0.35$). Use
periodic cell centroid radii about the center. These are sample
positions, not categories for whole polyhedra. No regional data
feeds back into either estimate.

## Can one fixed blend reverse the trends?

For each family separately, form the three signed response columns
$R_n=[D(C),D(Q),D(S)]$ for each of the **two linear** diagnostic
operators. With $G_n=R_n^T\mathrm{diag}(v_n)R_n$, the difference of
squared RMS for fixed weights is $w^T(G_{16}-G_8)w$. Minimize exactly
on $w\ge0,\ \sum w=1$ using rational arithmetic on the binary64
response and volume words. Check vertices, edge stationary points
and any isolated interior stationary point. A nonisolated stationary
line extends to the boundary at constant value. A nonnegative
minimum excludes a strict decrease for that operator on these
recorded linear responses. A negative minimum alone cannot qualify
a field. Report the minima and sensitivity to the signed replay
tolerance, without selecting weights for a new run.

Apply the original Rust observer with fresh componentwise limiting to
$C,Q,S$, the one prespecified interior control $C+[(Q-C)+(S-C)]/3$,
and separately the two axial controls. Report how far the interior
limited response departs from linear interpolation. Do not extend
the quadratic argument to clipping. Compare all six strict raw
volume RMS trends for each fixed target-free field, with physical
magnetic vector L1 no larger than cubic beyond twice the existing
reference allowance at **both** sizes and both families. Retain the
1.8 physical order and 10% finest criteria for future complete
ladders. No 32³ cases are released here.

## Controls and stops

First test signs including zero errors, the regional boundary rules,
altered packets, the hull including singular and interior extrema and
the diagnostic response rules. Recheck input and archive digests,
cubic words, pairwise Stokes scatter, vertical field words and
reference uncertainty at $10^{-5}$ scaled. Recompute the signed
responses independently including the limiter at $10^{-12}$ scaled,
with the original $10^{-12}$ paired and signed face budgets and
$10^{-9}$ mean limit, using $B_*=1/0.35$. Stop on failed controls.
A failed proxy or blend test ends that route here. No tuning to a
target, no new search and no inference about arbitrary methods,
mesh-dependent weights or moving evolution.
