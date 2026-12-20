# Can arbitrary shared traces meet all three divergence caps?

Register before calculation on 20 December 2026 UTC from `89fa3374`.
The [two-linear witnesses](../irregular-feasibility/) missed both
limited-face caps. This is a new, offline existence test. Begin with
zero increments separately for each family. Do not initialize with
earlier witnesses or change the shared curl, geometric weights,
observed diagnostics, physical references or decision criteria.

## Fixed question and search

Keep the [registered inputs, units and scales](../irregular-feasibility/PROTOCOL.md).
Use the original periodic unit-box seed-1 Voronoi fields xy and xyz,
2.5-width cubic shared curl and independently integrated cell averages.
The imposed magnetic mean is $(0.3,-0.2,0.4)$ and the field scale is
$1/0.35$. This static experiment uses binary64 code units without
fluid evolution or an EOS.

Require a single **16³** field $B=B_0+CF$ per family to have raw
volume-weighted RMS strictly below that family's uncorrected 8³
cubic value for each of the cell least-squares, arithmetic-face and
limited-face operators. Keep physical vector L1 against the analytic
cell averages no worse than the original 16³ cubic value, including
twice the archived mean integration uncertainty on the difference.
Independently record the volume RMS and maximum of $|B_z-0.4|$ on
the cubic and delivered fields. The prescribed potentials each have
only a z component. This diagnostic can reveal an unphysical use of
the extra trace components and does not change the criteria.

Keep all 32,229 three-vector trace increments, the same pyramid masses
and the dimensionless coordinates $x_f=\sqrt{w_f}F_f/(h\ell_0)$,
where $h=1/16$ and $\ell_0$ is the original fine physical L1. Add the
fully recomputed limited-face RMS divided by its own cap as the fourth
ratio in the [previous objective](../irregular-feasibility/feasibility.py).
Keep the same smoothed L1 norm with smoothing $10^{-8}\ell_0$ and
the sum of half squared positive excesses above $1-10^{-4}$. The
original actual quantities decide feasibility. The search is now
piecewise smooth and may be nonconvex. Run one SciPy L-BFGS-B search
per family with 12 correction pairs, at most 500 iterations, 40 line
evaluations per iteration, `ftol=1e-15` and `gtol=1e-10`.
No restart, alternate weighting, parameter sweep, analytic target in
a physical solver or fine-mesh successor.

## Active limiter and replay

Re-evaluate the [native limiter](../../../crates/mhd-vector-pot/src/operators3.rs)
on every field. For one cell and component let $g$ denote the fitted
gradient and $v_f=g\cdot d_f$ the extrapolation to a face. Each
nonzero extrapolation supplies the ratio $u/v_f$, where $u$ is the
selected neighbour maximum minus the owner value for $v_f>0$ and
the minimum minus the owner for $v_f<0$. Include the owner itself
in the extrema. The limiter $\alpha$ is the lesser of 1 and all
such ratios. On a unique active branch use

$$
\delta\alpha=(\delta B_{\rm selected}-\delta B_{\rm owner}
               -\alpha\,d_f\cdot\delta g)/v_f,\qquad
\delta(\alpha g)=\alpha\,\delta g+g\,\delta\alpha .
$$

Ignore zero extrapolations. Prefer the constant branch at $\alpha=1$.
At ties prefer the owner for equal extrema, otherwise the lowest
neighbour index. Choose the first tied face in the existing directed
incidence order. These deterministic branch choices do not establish
differentiability at ties. Check the transposed derivative against
directional differences away from ties and use separate zero and tie
controls. Re-run the existing sparse, volume-adjoint, pairing and
orientation tests before launching physical cases.

Replay the final trace against the unchanged native observer with
fresh limiting and original reference digests. Verify exact field
words and all signed diagnostics with the same $10^{-12}$ scaled
operator and flux limits, $10^{-9}$ mean limit and $10^{-5}$
reference uncertainty. Report the physical and normalized errors,
each signed cap difference and the supplementary component checks.
If no witness is verified, stop without inferring impossibility.
Even a successful witness cannot qualify a reconstruction method,
convergence, a moving case or any physical acceptance change.
