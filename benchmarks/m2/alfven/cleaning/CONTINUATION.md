# Independent cleaning replay after window 36

15 December 2026 UTC · [Original test and migration rules](PLAN.md) · [Earlier measurements](../../../../tests/reference/m2c_oblique_wave/b01-cleaning-w36-20261214/README.md)

Apply the same two-stage scalar checks to all six deforming 8³ wave
trajectories in windows 37–40. Extend in contiguous batches through the
last independently reviewed boost window. Keep the 128-window period,
three registered boosts, level-eight resolved limiters, fixed clock
and periodic unit box. Each window must start from the original sealed
parent and match the original endpoint and native stream under the
two-link comparison described in the original plan.

Use the instrumented build at dafd11c50f that reproduced the earlier
window alongside the instrumented reference. Check the exact catalog, parent,
native and endpoint SHA-256 against the independently verified
constant-gauge chain before interpreting any predictor data. Record
both migrated hashes, source and binary identities. No comparison
bytes may be used for restart.

First run the reader, archive, clock and analytic fit tests. Launch
each approved replay in a separate four-core job with 16 GiB. Keep
each BLAS library on one thread. Review the paired accepted and
predictor states using both the SVD fit and the fixed-order fit.
Require the same physical hashes, time coverage, face activity and
control decisions. Both residuals must meet the original 2 × 10⁻¹³
absolute bound independently. Retain any discrepancies. Require
changing volumes and nonconstant scalar, and check sensitivity to
omitting the divergence and damping terms. Record the frozen-source
and frozen-radius controls even when below detection threshold.

Stop each continuation at the first failed comparison. No partial
batch can establish a full period. The cleaning equation and mean
field do not by themselves establish convergence of the advective
potential, magnetic field or topology changes.
