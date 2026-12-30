# Clock sensitivity of fixed particle cohorts (#66)

Registered 29 December 2026 UTC on 84baaa9aa after the
[seven crossings and the two merger signatures](../RESULTS.md)
were known, before any cohort response reduction. Retain every original
verdict and clock. This is diagnostic only. There is no new acceptance
threshold, schedule selection, full trajectory or expansion of C2/C3.

## Selection

Use the original ε = 0.02 comoving Mpc/h, periodic 100 Mpc/h,
equal-mass 64³ binary64 particles on the 512³ TSC force mesh and
the [same four clocks, units and force](../../PROTOCOL.md). Rebuild
the coarse and local a = 1 FoF partitions at 0.2 initial spacings,
check the archived partition digests and fix membership **once** by ID.
Hash all selections. Take every coarse group of at least 64 members,
the seven primary coarse leaders 742, 5580, 14165, 54604, 72249,
194481 and 195230, and the secondary coarse contributors 234278 and
1549. Include both coarse groups' full populations separately and
together for each merger. Also take the two disjoint intersections of
each pair with its local target, exactly as in [BRIDGES](../BRIDGES.md),
and the full seven local targets as a selection check.

Compare the seven with the other coarse groups in 128–255 and
separately the other groups in 128–511. Compare the five single
crossings with the remaining 224–255 groups, secondaries with the
remaining 64–127 groups and local targets with all other local
256–511 groups. For each primary also take the nearest five unselected
128–255 peers in space (periodic distance between coarse group means
unwrapped around the leader, ties by ID). These spatial controls can
overlap. Include the whole population, all coarse retained members,
and the complement of the retained sample. A mass-matched and a
whole-box comparison answer different questions.

## Measurements

* For fixed IDs at a = 0.3535533905932738, 0.5946035575013605 and 1
  compute fine − coarse, joint − local, local − coarse, joint − fine,
  joint − coarse and the interaction (joint − fine) − (local − coarse).
  Recheck the other path around the square. Take the nearest periodic
  image of each position difference including the interaction, with
  +50 mapped to −50. Velocities are peculiar km/s, differences signed.
  At each epoch check the registered all-particle edge RMS values.
* Measure the Euclidean norm of the mean difference (bulk), RMS about
  that vector (internal response) and total RMS. Check the squared
  decomposition and count periodic corrections. These measure sensitivity
  of the **same particles**. Internal response includes orbit dephasing.
  Neither term measures the change in group membership. Also compare
  the two contributors' relative bulk vectors (secondary minus primary)
  for both full and intersection selections. Use equal-object medians,
  individual ranks against the controls (fraction strictly smaller),
  and particle-weighted RMS within each population. When pooling,
  separate group means before averaging squared bulk and internal terms.
  Give the share of the whole population's squared response from the
  seven. Report null ratios for a zero denominator.
* The [four short restarts](../../SHORT.md) already have the required
  common-state control and [62 and 123 independent shared intervals](../../../trajectories/PROTOCOL.md)
  at this ε. Reuse those six REANA archives without resubmission. Check
  all packet and file digests, common start identity, solver, clock
  choices, ID order, masses, q, endpoint and momentum. Repeat the
  measurements above at 1.0048, plus each clock minus the 123-step
  endpoint, and 62 minus 123 as reference sensitivity. Require agreement
  with the previous all-particle short controls. Do not treat 123 steps
  as exact. The start is the earlier matched rust512-half state at a = 1,
  distinct from all four adaptive endpoints. These differences probe
  integration error over a **later** interval on another history. They
  cannot establish causation for the earlier crossings. The seven were
  selected on the observed coarse → local changes. No significance,
  independence, or generalization beyond this box is assumed.
* Quote wall and requested core hours for an unchanged four-case and
  twelve-case matrix from recorded start/end times and resources,
  separately from short preflights. Do not extrapolate an unmeasured
  correction's cost as a guarantee or launch long validation.

Run synthetic controls first on REANA, one CPU, one thread and 1 GiB
per independent method, concurrently. Use read-only archived-data
reanalysis after those pass. Preserve the recorded shared-clock failures
and the 35 versus 42 original decision regardless of the diagnostic.
