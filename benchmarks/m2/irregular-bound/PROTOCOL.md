# Necessary L1 change on the original irregular meshes

Registered on 2026-12-20 before evaluating the bounds. Use only the
saved seed-1 localized xy and xyz fields on the original 8³ and 16³
periodic Voronoi meshes in the unit cube. The targets are certified
cell averages, with imposed mean (0.3, −0.2, 0.4). This is an offline
binary64 analysis in code units. No fluid update or equation of state
enters it. All [existing spatial criteria](../../../docs/galaxy/M2C_SHARED_FACE_VALIDATION.md#paired-refinement-protocol)
remain in force.

## Question

Fix two RMS caps at the values of the original 8³, 2.5-width cubic
shared-face curl, one cap for the cell least-squares divergence and one
for the arithmetic-face divergence. How close could **any** delivered
16³ field be to the integrated analytic field while meeting these caps?
Repeat with the corresponding analytic 8³ RMS caps. Also evaluate how far
the 8³ cubic caps themselves lie from the analytic 8³ field. Treat each
cap separately and both together. The original strict-decrease condition
implies these non-strict caps only if the delivered coarse response does
not exceed the stated comparator. The limited-face operator is nonlinear
and outside this bound.

## Weighted dual inequality

Normalize cell volumes to $v_i=V_i/\sum V$. Use the Euclidean vector
norm at a cell, the corresponding weighted L1 and RMS over cells and the
largest cell vector norm for the dual of L1. Let $D_j$ denote a fixed
linear divergence and $D_j^*=V_3^{-1} D_j^T V$ its volume adjoint, with
$V_3$ repeating the scalar weights three times. For any witnesses $z_j$
and any $B$ with $\|D_j B\|_{2,v}\le b_j$, Cauchy and Hölder give

$$
\sum_j \left(\langle z_j,D_j T\rangle_v-b_j\|z_j\|_{2,v}\right)
\le \langle \sum_j D_j^*z_j, T-B\rangle_v
\le \max_i\left|\sum_j(D_j^*z_j)_i\right|\,\|T-B\|_{1,v}.
$$

Here $T$ includes the imposed mean. Divide positive reward by the maximum
adjoint norm to obtain a lower bound $L$. If the archived target differs
from the true cell averages by at most $u_i$ per cell, set
$\eta=\sum_i v_i u_i$ including roundoff allowance for adding the mean.
Report $\max(0,L-\eta)/(\|T-\overline B\|_{1,v}+\eta)$ using the stored
fluctuation norm. A small or zero result gives no evidence that the gate
is unattainable. No claim concerns 32³ or the registered finest limit.

## Reproducible checks

* Verify the geometry and archive digests. Read the stored metric packet
  and recover the physical gradient coefficients from the original Rust
  linear fit including subtraction of its first sample. Scatter every
  arithmetic face contribution with both signs and retain the diagonal.
  Require the two maps to match saved analytic, perturbed and cubic
  responses to $10^{-12}$ scaled. Check constants, affine gradients and
  volume-adjoint identities to $10^{-12}$ scaled.
* Start with $z_j=D_j T/\|D_j T\|_{2,v}$. Also compute a dual witness by
  minimizing one half the squared $p$ norm of the cell adjoint magnitudes
  minus the reward. Use $p=2\log_2(N_{\rm cells})$, fixing the norm
  approximation factor at $\sqrt{2}$. Start at the optimal positive
  scaling of the initial direction and allow at most 80 L-BFGS
  iterations. No sweep or target-informed reconstruction is involved.
  Evaluate every witness with the true maximum norm. Preserve the
  witnesses so the inequality can be checked without optimizing again.
  The bound does not require optimality or convergence.
* Keep the best valid bound for each constraint set, including the
  single-constraint witnesses for the joint case. Compare against the
  original cubic 16³ L1 only as context. Do not select or evolve a
  magnetic field from this calculation.
