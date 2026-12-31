# Does one interval of delayed coarsening help other close pairs?

30 December 2026 UTC, after `17623ea0d`, for issue #66.
The [single-neighbour experiment](../midpoint/RESULTS.md) selected
one particle after seeing a large effect. The rule here uses **no
particle IDs**. The previously selected encounter is excluded from
the independent sample. The earlier reference files are being restored.
No additional encounter inventory or endpoint comparisons have been made.

## Inputs and rule

Use the original two coarse snapshots at a = 0.3535533905932738 and
0.5946035575013605, with the [existing common endpoint plans](../link-traces/windows.json)
for s1-fine and s2-fine. Each spans two PM steps, each at most
0.00125 in ln a. Keep the 100 comoving Mpc/h periodic cube,
64³ collisionless particles, direct Gaussian-split TSC on 512³,
ε = 0.02 comoving Mpc/h, binary64, background, maximum bin 12,
the 19 historical sparse traces, individual midpoint acceleration
calculations and reciprocal pair kicks.

Base η is 0.00125. At the PM midpoint compare every particle's
initial and proposed bin on the same first-half state. For every
pair define its bin as the maximum of its two particle bins.
Use periodic minimum-image separations at the two endpoints.

* Refresh uses the ordinary midpoint proposal.
* Inward delays a pair slowdown if the opening separation is at least
  ε and the midpoint separation is below ε.
* Outward is the control with the same rule for the opposite crossing,
  from below ε to at least ε.
* For either delay, use only pairs whose proposed maximum is below
  the opening maximum. For each of these pairs, keep the old bin of
  every previously fastest member, including both for an exact tie.
  Apply the union of these choices once for the second PM interval.
  All other particles use the proposal. Each delayed particle retains
  its bin for all interactions. Never suppress a proposed refinement.
* Use ordinary local references with η divided by 16 and 64 and
  identical PM times. The latter is the endpoint reference. Their
  difference measures sensitivity to further refinement.

## Selection before reading endpoint residuals

Keep **every** crossing that triggers the corresponding rule for
the full intervention. Register disjoint subsets separately for
analysis. Exclude any pair containing one of the original 19 IDs or
the previously selected neighbour 246758. Process the later epoch
first, then the earlier. Within each epoch sort both directions
together by the smaller of the two separations, breaking ties by the
two ordered IDs. Greedily retain a pair if both IDs are unused and
neither member is within twice the short cutoff (4.6875 comoving Mpc/h)
of either member of a retained pair at that epoch's midpoint. Reuse
no IDs across epochs. Report the selected roster before the conditional
experiments. Disjoint particle sets and separated direct-force
neighbourhoods can still share long-range fields and the same realization.
Make no claim of statistical independence or cosmological convergence.

## Prerequisites and resource limits

Use only a test overlay on the [archived build](../midpoint/REPLAY.md).
Keep all production rules unchanged. Run each independent test and
evolution as its own concurrent REANA workflow. Use one CPU, one
thread and 2 GiB for deterministic controls. Test periodic entry and
exit, shared and tied partners, no slowdown, no intervening change
to reciprocal kicks and ordinary output. Require all to pass.

Then replay both refresh baselines in parallel. Require every original
native file and sparse CSV to reproduce its archived hash. Check the
later full midpoint against the previous midpoint run. Require a second
independent search to reproduce the rule and both full masks from the
positions and the initial and proposed bins. Stop on any mismatch.

After these checks, run the two controls per epoch and the missing
earlier references together. Omit an intervention with an empty mask
and record its identity with refresh. Omit the early references if
there are no encounters of either kind there. Reuse earlier full
reference CSVs when available and verify their original SHA-256.
If the later references cannot be recovered, repeat only those two
short windows with the same endpoint hashes required. Request eight
CPUs and Rayon workers, one OpenMP and BLAS thread, 20 GiB and a
900-second maximum solver runtime per integration.

Verify exact first-half states and complete applied masks for both
directions, unchanged IDs and masses, native endpoint agreement,
sparse impulse accounting, and normalized net momentum drift below
10⁻¹⁰. Reuse only read-only reductions and builds locally.
No long run or new qualification follows from this comparison.

## Comparisons

Measure periodic position x and specific canonical momentum q = a v
as RMS norms of vector differences from the η/64 endpoint. Report
base, inward, outward and η/16 results on each independent pair,
each direction's disjoint set and the entire box. Give absolute
differences, counts of pairs improving or worsening and ratios of
aggregate RMS where defined. Include the other direction's control
on each set. Report bin changes, scheduled reciprocal pair kick counts
and work ratios. Emphasize mixed or null results. Retain the original
[23/24 halo failure](../RESULTS.md) and all previous limits.
