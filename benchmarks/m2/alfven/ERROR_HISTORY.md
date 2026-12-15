# Physical error history of both deforming Alfvén waves

15 December 2026 UTC. Record the analysis before collecting the
independently reviewed endpoint measurements. Start with windows 1–52
of the six B01 trajectories, including the registered chart change.
Use the original periodic ideal-MHD unit cube, γ = 5/3, permeability
one, binary64 and 8³ initially regular sites. Wavelength and time
come from k = (1, 2, 3) in box cycles and T = 1/√14. The guide field
is k/√14. Include the rest frame and boosts (2, −1, 0.5) and
(10, 7, −3) in code velocity units for each wave.

* Match each original physical review by byte length and SHA-256 to
  the checked gauge packet. Verify the raw run, checkpoint, continuous
  snapshot hashes, five gas totals and initial conditions. Require all
  312 successful reviews. Never interpolate a missing window.
* Report the volume mean of |B − B_exact| divided by 0.1. The
  [physical reader](review_evolution.py) compares each B to the
  analytic cell average on the actual polyhedron using independent
  harmonic integrals. These measurements include the initial spatial
  error. Track positivity, the five conserved gas integrals relative
  to time zero, and mean B drift in every frame. Recompute the gas
  and mean budgets. Keep the existing 1e−10 gas, 1e−9 magnetic mean
  and 2e−11 box-volume limits. Show maximum errors without averaging
  over boosts.
* Report all three raw, volume-weighted RMS divergence diagnostics in
  field per box length. These use the exported cell least-squares,
  arithmetic-face and limited-face values. This reduction summarizes
  the original measurements. It does not recompute the spatial
  operators or infer convergence from the time series.
* Stop on a changed source, shape, clock, budget, state or predecessor.
  Run corruption tests first and collect each trajectory on one CPU
  with 2 GiB. Keep original outcomes. The C02 two-percent limit is for
  the finest full-period ladder endpoint. Do not apply it to a partial
  8³ trajectory or use boost agreement to infer physical accuracy.
