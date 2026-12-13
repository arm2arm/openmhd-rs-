# Hold the mesh-force epochs fixed

Run only after both [six-case checks](PROTOCOL.md) pass and their
endpoint and clock digests agree. Keep the optimized binary from Newton
job 1711, eight cores per case, and the same start, force, end, stop
conditions and 61-step comparison. For each of the 2, 4 and 8 interval
shared controls (Δ ln a ceilings 0.01, 0.005 and 0.0025), keep the
same PM clock and subcycle short forces. Try η = 0.0025, then one
quarter that value, which halves the local acceleration time limit
before dyadic rounding. Run these six independent trials concurrently.

Both variants must have mixed clocks in each interval and the same
PM endpoints at each ceiling. Verify each start, mass, ID and net
momentum as before. Require both RMS errors smaller than those of the
corresponding shared calculation and below the original absolute
limits for a useful candidate. Report all candidates, including failed
ones. Report sensitivity to η at each PM setting without requiring
monotonicity toward a finite-step reference. These are exploratory
decisions on a short benchmark. Do not select a production step
from the smallest difference alone.
