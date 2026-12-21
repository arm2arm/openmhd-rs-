# Can the fixed quartic face weights improve localized magnetic fields?

Register on 2026-12-20 before computing the magnetic fields. The
[geometry audit](../irregular-quartic/README.md) at `435172d2` checked
polynomial moments and showed greater amplification of errors in the
potential. It gave no magnetic accuracy or divergence result. Keep its
geometry, weights, support and both row digests fixed. No parameter,
mixture, additional correction or analytic target enters the row.

## Four paired cases

Use the original periodic unit cube, seed 1 with true xyz jitter,
binary64, N=8 and 16 and both xy and xyz potentials in component z
with the [registered radial cutoff](../../../docs/galaxy/M2C_SHARED_FACE_VALIDATION.md#paired-refinement-protocol).
At each volume centroid sample the same potential as the original
2.5-width cubic profile. Keep the imposed mean (0.3, −0.2, 0.4) and
$B_{\rm scale}=1/0.35$ in code units. This is static initialization
without a fluid update or EOS. Use the same cell order, image shifts,
polygon metrics, quadrature and reference digests as the native cases.

Check the two geometry receipts and controls before releasing one
single-threaded Slurm job per case, at most two concurrently. Each job
must reproduce the original input and third-moment digests and the
geometry audit's support and corrected row digests. The same native
program and geometry must evaluate both fields. With fixed weights $w$,
average the potential once per oriented polygon and scatter
$S_f n_f\times\sum_j w_{fj}A_j$ with opposite signs in the incident
cells. Divide by the actual volumes and add the imposed mean once.

First replay the uncorrected shared cubic rows and compare the magnetic
field and all three cellwise divergence arrays against the archived
native control. Require maximum differences within $10^{-12} B_{\rm scale}$
before observing the candidate. Keep a single unchanged shared face
exchange, including across periodic images. Reject changed inputs,
nonfinite values, unpaired exchange or missing cases.

## Assessment and stop

* Keep the original integrated cell-average reference, uncertainty
  limit $10^{-5}B_{\rm scale}$, mean limit $10^{-9}B_{\rm scale}$,
  signed arithmetic-face budget and independent arithmetic agreement
  limits $10^{-12}B_{\rm scale}$. Retain all signed diagnostics. No
  mean subtraction or adjustment is allowed.
* Measure physical L1 and its ratio to the integrated analytic
  fluctuation L1, using Euclidean vector norms and actual cell volumes.
  With $\eta$ the volume-weighted mean of the per-cell integration
  allowances, call one error smaller only if the physical L1 difference
  exceeds $2\eta$. Otherwise mark the comparison unresolved. This
  diagnostic interpretation leaves all thresholds unchanged.
* Retain the raw dimensional RMS for the native cell least-squares,
  arithmetic-face and limited-face diagnostics. Evaluate the limiter
  afresh. Require strict decrease from 8³ to 16³ in each diagnostic
  for both potentials. Keep every failure. The original three-level
  order threshold of 1.8 and finest relative L1 limit of 0.1 remain
  unevaluated in this comparison.
* Recompute the field errors, budgets and RMS from saved native outputs.
  Stop at the first refinement. No 32³ or moving run follows this
  protocol, even if the short comparison passes.
