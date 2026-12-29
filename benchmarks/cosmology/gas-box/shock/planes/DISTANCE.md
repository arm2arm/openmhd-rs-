# Diagnose the remaining front displacement without moving the front

Registered after the curvature 64/1 run missed the position limit at 1.20.
No further evolutions. Decompose the reported signed displacement on
each side of every archived plane-work case at all three scored epochs.
Keep the reference radius R, the reference enclosed mass fraction M
and the measured mass fraction m at half speed unchanged. Denote the
reported radius by r and the radius obtained from piecewise uniform
mass in the actual cells by X (linear in mass between cell boundaries).
Give each term in units of R.

1. r − X(m) measures the additional effect of interpolating between cell
   centres across a change of cell width.
2. X(m) − X(M) measures the position change due to the front mass offset.
3. X(M) − R measures the remaining radial mismatch at fixed mass.

Average both sides and require the sum to reproduce the signed error
within 1e-10. This is an identity on the same recorded layers.
The last term also includes the reference's own centre interpolation.
No term is subtracted from the score. No new front definition or limit.
