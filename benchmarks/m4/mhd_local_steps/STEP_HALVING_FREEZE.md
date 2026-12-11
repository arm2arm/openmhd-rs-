# Supplemental wave step-halving check

The original [freeze](FREEZE.md) and its five magnetic refinement failures
on `08a8b196` remain in the record. This check is a separate verdict. The
owner authorized the monotone macro selector and this additional matrix
before execution. Original cases and tolerances remain in force for their
rerun.

Use the projected-initial standing and travelling oblique waves on the
same regular 8³ and 16³ fixed and rigid-rest catalogs as the original
matrix. Run all eight families to the exact dyadic endpoint `T = 1/32`,
with four Rayon workers per case. The three local variants use initial
macro width `H = 1/2048`, then `H/2` and `H/4`. In each variant give
owners with initial `x < 0.5` a ceiling of half that variant's macro width
and owners in the other half the full width. Use the existing accepted
state CFL checks throughout.

The common clock must fit the observed CFL envelope. Require the exact
two-bin populations, four aligned events per macro interval and terminal
synchronization on the specified grid. This implies 64, 128 and 256
accepted macro intervals. Both midpoint and closing events count toward
the four. Record the retry count for each event or global interval. Any
retry or off-grid accepted event fails the separate clock check. Preserve
the physical measurements and departure from the specified clock. A
completed run with a changed clock provides a diagnostic comparison.

For each family use the synchronized Heun reference with width `H/32`
and the same endpoint, geometry, projection and initial field. Require
2,048 exact global intervals and record retries as above. This clock uses
one fourth of the smallest local cell interval. Use the original
volume-weighted normalized L1 scales and `0.005` limit for each field.
Apply the original magnetic refinement rule: the finest discrepancy must
be at most the coarsest, or both must be at most `1e-7`. Keep the original
positivity, conservation, divergence and projection tolerances. Report each
level and its observed mixed-face work. A separate verdict never replaces
a historical verdict.
