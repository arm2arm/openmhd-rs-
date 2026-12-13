# 64³ local Drift preflight for issues 105 and 14

Registration on 2026-12-13 before submission. This is a bounded restart
and timing experiment, with no endpoint accuracy decision.

Use the validated 0de1662a25 binary, math library, and automatic
Drift total-energy clock from the 16³ t = 1/4 campaign. Require all
six of its short, refinement and automatic timing reviews. Use the
original local vortex ceiling 1/384, target t = 1, periodic unit box,
gamma 5/3, mu0 = 1, projected C03 3D Orszag–Tang initial conditions,
mesh-scaled screening, binary64. Each regular 64³ chart has its own
32-worker Slurm job with one process, one BLAS thread and 48 GiB.
No MPI, dual energy, imposed half-box bin split, gravity or cell edits.

For fixed and rigid-rest motion independently, run 16 natural events.
Audit complete synchronized intervals with the registered natural.py
reader. Require the 16th event to be synchronized, at least two mixed
intervals, pending cells at event two, zero retries, positive pressure
and density, absolute normalized gas budgets at most 1e-10, reported
projection residual at most 1e-9 and no nonfinite values. Check the
same time series from a separate 2-event run and a 14-event resume.
Require identical concatenated output and identical resulting checkpoint
bytes. Reject any failure, preserve all logs and never auto-extend.

For planning only, divide 16-event solver time by simulated time.
Initialization, checkpoint overhead and later CFL changes matter.
A separate endpoint campaign needs the full 13 comparisons against
CT128 and global Drift, plus stage budgets, mean field, convergence and
limited-face divergence checks. A successful preflight cannot close #105.
