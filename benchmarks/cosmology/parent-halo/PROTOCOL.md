# Parent halo and mass-transfer controls

Registered 29 December 2026 UTC at 3781b9690 before constructing
the catalogue, choosing a measured target ID or measuring the new
apertures. This is diagnostic support for the last
[C3 roadmap item](../../../docs/ROADMAP.md#c3--galaxy-formation-in-large-scale-structure).
No zoom, gas, star formation, galaxy observations, new physical limits
or release decision. Preserve the [failed C1 result](../nonlinear-clock/softening/histories/overlap/RESULTS.md).

## Archive and targets

Use the four original ε = 0.02 comoving Mpc/h adaptive C1 histories,
periodic 100 comoving Mpc/h, 64³ equal masses, 512³ force grid,
binary64, mass unit 10¹⁰ solar masses/h. Reuse the original FoF
partition at a = 1 (0.2 initial mean spacings, keep at least 64
members), native particle hashes and initial state at a = 1/64.
Require agreement with the previous full ID partition and best matches.

* Catalogue every retained group on coarse, fine, local and joint.
  Compare coarse → fine, coarse → local, coarse → joint and local →
  joint. For equal resolution use an explicit identity map by particle
  ID and mass. These clocks all have **uniform** particle resolution.
  A clock name never assigns a particle's resolution class.
* Choose the middle object of the coarse 256–511 bin by ascending
  membership then smallest member ID (lower median if even).
  Also trace both known merger pairs (742 and 234278, 5580 and 1549)
  from coarse, and the two local objects 741 and 1550 towards joint.
  The latter are deliberately selected difficult examples. No
  replacement for ambiguous or nonreciprocal matches.

## Measurements

* Use the smallest ID as a group key within a catalogue. On each
  axis cut the periodic circle in its largest empty gap (smallest
  interval start breaks a tie). Report the shortest covering interval
  and wrap. Use the mass-weighted centre of the unwrapped group, then
  wrap back. Flag extents at least half the box. R90 is the smallest
  distance from this centre enclosing at least 90% of the FoF mass
  **among members**. It is not a virial or density-defined radius.
* Require a complete explicit map of positive mass from parent to
  comparison IDs, with rows and columns reproducing native masses.
  Permit both several children per parent and mixed ancestry. Reject
  missing, duplicate, foreign or overallocated entries. Use relative
  10⁻¹² solely for floating mass accounting and near-tie flags.
  Rank all counterpart groups, including below cut, by decreasing
  transferred mass then ascending leader, in both directions. Report
  ties, second mass, gap, reciprocity, fractions of each mass recovered,
  lost and gained mass. Keep competing candidates and nonunique outcomes
  visible. Compare strict-majority merger and split signatures with C1.
* Report FoF mass separately from all-particle enclosed mass. Use
  inclusive 0.5, 1 and 2 times the **parent** R90 about each object's
  own centre, at the same absolute radii in both catalogues. Report
  particle counts and total masses, coarse counts and masses and both
  fractions, null for undefined fractions. Resolution is explicit
  per particle, never inferred from mass or ID. For uniform controls
  report no coarse classification. Include offsets on the torus.
* Trace the complete parent FoF and 2 R90 sphere, and the best
  counterpart's corresponding sets, to a = 1/64 via the map. Retain
  each contributing initial parent ID and transferred mass. Report
  shortest periodic covering intervals, their product volume and
  recovered mass. This is a geometric envelope, not a refinement mask.

Before measuring, compile the self-contained reader and test source
on REANA. Require that preflight before running the independent
synthetic methods concurrently, one workflow each, one CPU, one
thread and 1 GiB. Exercise split IDs, unequal masses, aggregation,
lost and gained mass, periodic centres and trace, aperture boundaries
and contamination, ambiguous and nonreciprocal rankings, incomplete
mapping, malformed input, and uniform controls. Only then reduce the
original archived files read-only. No new evolution.
