# Structure diagnostics on the same nonlinear window

Use the [paired clock controls](PROTOCOL.md) after their individual
particle and time-bin checks. Reuse an endpoint only if it is byte
identical. Measure scale dependence, coherence and group membership.
These short-window diagnostics are separate from the registered
full-history acceptance tests against GADGET-4.

Use the 64³ [archived protocol](https://github.com/arm2arm/openmhd-rs-/blob/3dc41ea7184cf5d8ea4db7c5df7478bfb4ce20af/tests/reference/c1_periodic_dark_matter/6542b4e3b/matched-box64-slurm/resolved-protocol.json)
and [direct mass-weighted particle modes](../review_matched_box.py).
Compare each endpoint against the same-build 61-step shared reference
in the four original bands 2–4, 4–8, 8–12 and 12–16 in units of 2π/L.
Record the signed ratio minus one and real cross-power coherence in
each band with the original signal, mode count and time tolerances.
Power has units of (comoving Mpc/h)³. No shot noise subtraction.

Recompute periodic friends-of-friends groups at 0.2 initial mean
spacings. Check the original group counts and retain groups with
at least 64 members for the membership comparison. In particle ID
order count the particles entering and leaving the union of those
groups. Also count unordered particle pairs in the same retained
group on each side and in both, using the intersections of the group
partitions. This detects a split or merger even if every particle
remains grouped. The halo-count test at a = 1 cannot be replaced
by this earlier endpoint.
