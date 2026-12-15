# W40 screened induction audit

15 December 2026 UTC. Registration before the first extraction.
Use the same periodic unit-cube 8³ trajectories as the
[advective replay](ADVECTIVE.md), both stages on all six paths.
Keep the original single screened correction, resolved limiter,
γ = 5/3, code units, unit permeability and binary64 states. Use
the same parents, accepted clocks and native trajectory comparisons.
A new opt-in diagnostic should reproduce the earlier gauge and
predictor file hashes without any identity remapping in those files.

For each Heun stage save the physical magnetic rate q, the contribution
G from moving the curl at fixed potential and the supplied defect d.
Save no matrix coefficients. Use the already registered potential A,
field B, raw potential rate r and correction z. Rebuild the shared-face
curl C from native cell centers, volumes and periodic polygons with
a separate weighted SVD, quadratic face integration and oriented
area sums. Check these relations.

* C A + B₀ = B, including the uniform guide.
* q − G − C r = d.
* (Cᵀ V C + D) z = h Cᵀ V d, with V the cell volume repeated for
  each component, D the diagonal of Cᵀ V C, h = dt for OLD and
  h = dt/2 for STAR.

Keep an absolute component bound of 2e−12 on the field and defect.
Require strictly positive finite diagonal entries, complete owner and
face coverage, finite values and full rank on the polynomial support.
Require the independent Euclidean normal residual divided by the RHS
norm to be at most 2e−11, with the original 1e−11 solver tolerance
unchanged. This independent bound includes rebuilding all geometry and
fits. Below an RHS norm of 1e−30 require a zero increment. Report
controls for dropped screening, reversal of the time scale between
OLD and STAR, and omission of G. Report insensitive controls separately.

Run analytic and corruption controls, then one stage pair on every
path before reducing all stages. Preserve stops. This checks the
screened solve conditional on the supplied physical and geometric
rates. Their independent derivation, convergence and the full period
remain separate requirements.
