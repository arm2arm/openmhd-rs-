# Stationary box restart

30 December 2026 UTC, from `8793a567a`, before execution.

Use the real stellar MPI driver and a uniform 128³ catalogue with all
three velocity components exactly zero. Use the existing 50 comoving
Mpc/h box, mean matter mass, groups of 8³, h = 0.678, target 0.1 and
seed 17. Start on one MPI rank at a = 0.015625 and save at 0.01562501.
Require zero kinetic energy and a finite zero drift in the initial row.
Resume the unchanged output on two ranks to 0.01562502. Require complete
finite histories, unchanged prefixes and a fresh checkpoint. In separate
two-rank readers change only the initial drift to NaN or infinity and
require a preflight refusal with all files unchanged.

On the same source check zero, ordinary and invalid momentum inputs
directly. Keep the ratio for positive finite norms. Reject a zero
denominator paired with a nonzero vector, and nonfinite inputs.

Use independent concurrent REANA workflows per ready control. Give the
direct checks one CPU and 3 GiB each. Give the driver one CPU per MPI
rank, 4 GiB, one worker per threaded library and a 420 second timeout.
The seed is a prerequisite for its three readers. No numerical method,
existing checkpoint, measured archive or historical tolerance changes.
