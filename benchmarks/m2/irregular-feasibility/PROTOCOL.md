# Can arbitrary shared traces meet the two linear divergence caps?

Register before computation from `dcca4b75` on 20 December 2026 UTC.
The [single joint direction](../irregular-joint-trace/) could not
satisfy either linear cap. Test the full space of 32,229 vector trace
increments on each **16³** mesh. This is an offline existence question.
Analytic data enter only the witness construction and verification.
No reference is supplied to a physical solver or incorporated into a
reconstruction method.

## Fixed question

Use the four original seed-1 periodic Voronoi localized xy and xyz
fixtures, unit box, component-z potential, imposed mean
$(0.3,-0.2,0.4)$ and field scale $1/0.35$ in binary64 code units.
This static check involves no fluid evolution or EOS. Let $B_0$ be the
archived 16³ shared-face 2.5-width cubic field. A witness must take
the form $B=B_0+CF$. Use the unchanged [paired Stokes map](../irregular-joint-trace/joint.py)
with exchange $S_f n_f\times F_f$ for the left owner and its negative
for the right, divided by the respective volumes.

Measure $R_1,R_2$ as the volume-weighted dimensional RMS of the linear
cell least-squares and arithmetic-face divergences, respectively. Their
caps $c_1,c_2$ are the family's original **uncorrected 8³ cubic** RMS
values. Require each native witness value strictly below its cap. With
$T$ the independently integrated **16³ cell averages** including the
mean, require $\langle |B-T|\rangle_V$ no larger than the cubic
$\ell_0=\langle |B_0-T|\rangle_V$. Include twice the archived average
integration uncertainty on this difference. Also measure the full
nonlinear limited-face RMS against its original 8³ cap. This third
diagnostic does not enter the search and remains a separate physical
requirement.

## One numerical construction per family

Set $w_f=S_f d_f/3$ from the lifted generator distance along the
normal and $h=1/16$. Use dimensionless coordinates
$x_f=\sqrt{w_f} F_f/(h\ell_0)$ without restricting direction or support.
Define three convex normalized quantities

$$
r=\left(R_1/c_1,\ R_2/c_2,\
\frac{\langle \sqrt{|B-T|^2+(10^{-8}\ell_0)^2}\rangle_V}{\ell_0}\right).
$$

Starting at zero, minimize
$\frac12\sum_j\max(0,r_j-(1-10^{-4}))^2$
once using SciPy L-BFGS-B with exact sparse transposes, no box constraints,
12 correction pairs, at most 500 iterations, 40 line evaluations per
iteration, `ftol=1e-15` and `gtol=1e-10`. The tiny smoothing gives a
differentiable upper estimate for the norm. The interior margin is
only for the search. Use the actual field, unsmoothed L1 and original
caps for verification. The iterate itself is the proposed witness.
No optimality claim, restart, parameter scan or retry with a changed
construction.

## Verification and stop

* Before the two cases, test weighted transposes, sparse agreement with
  the paired operators, orientation reversal, constants and directional
  derivatives of the objective. Run each family once as an independent
  single-threaded case after preflight.
* Bind geometry, cubic words, reference arrays and caps to the original
  [archives](../../../tests/reference/m2c_shared_face_localized/).
  Require the sparse volume adjoints to match the audited maps. Rebuild
  the delivered field from saved traces and require its exact words in
  the native external-field record. Recompute **fresh** nonlinear
  limiter coefficients and all three signed diagnostics independently.
  Check equal-and-opposite budgets, both face sums and the harmonic
  mean. Keep the existing scaled $10^{-12}$ operator and flux limits,
  $10^{-9}$ mean limit and $10^{-5}$ reference uncertainty.
* Report raw RMS, physical and normalized field errors, precision,
  uncertainty and trace magnitudes. Stop on failure. Failure to find
  a witness cannot establish impossibility. A witness cannot establish
  a local rule for deriving traces from centroid samples, a complete
  two-level method or the original three-level spatial gates. No
  additional resolution, evolution, acceptance change or adoption.
