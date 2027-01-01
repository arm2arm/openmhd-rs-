# Does one halo survive both mass cuts at a = 0.4?

Registered on 1 January 2027 before the native continuation. The
[reference target](../evidence/target-7.json) is known. Its one
high-mass pair motivates this test. Use the same nonradiative setup,
units, thermal floor, executable at `8f1bc4620`, periodic boundary,
precision and ID checks as the [early histories](../PROTOCOL.md).
No change in solver, clock policy, mass cuts, or halo finder.

Use only the two verified z = 10 native restart pairs listed in
[32³](../evidence/native-32.json) and [64³](../evidence/native-64.json).
Check all staged input digests against the corresponding run receipts.
Reject any opening, solver, label, restart or source mismatch before
advancing. Work on a private copy. Restore for zero duration first
and require the same restart bytes. Advance with `--dark-ids` through
z = 7, 5, 4, 3, 2 and 1.5. Retain all six native frame pairs. A time
stop permits continuation only from a verified checkpoint. At each
output require a complete dark ID permutation, unchanged dark masses,
the exact scale factor, increasing step count, positive finite gas
states, relative mass and volume errors below 10⁻⁹ and the recorded
momentum diagnostic below 10⁻⁶. Report gas heat and debt separately.
Require byte equality of the last checkpoint and final snapshot.

On both grids read reference 007 using the saved HDF5 digests. Recheck
the component maps against the earlier extraction. Keep the [parent
map](../../evidence/initial.json) with SHA-256
`405522b37014ad989490de338c148a24b6a9b48b9c02c7cdde0e01d222b826b4`
for the file `initial.gz`. Require |Δ ln a| ≤ 0.005 with no time
interpolation. Compare periodic positions, shifted-ID control and
canonical velocity at fixed resolution. Independently compare all
connected pairs and group memberships in original ID space.

In each code use reciprocal strict majorities at nominal 64 / 512
and 100 / 800 dark members and the same exact mass floors. Check
whether each reference pair has a native counterpart by reciprocal
majorities within each resolution, with both matched native groups
also paired to each other. Preserve failures, unmatched groups and
empty samples. A match establishes a candidate for following a host,
without qualifying gas physics, C3 or population convergence.

One REANA workflow per input, concurrent. Use 24 and 48 CPUs with
16 and 24 GiB respectively for native runs, capped at the available
cores by the original installer. Allow 2.5 h per invocation with a
10,800 s outer timeout including setup and analysis. Use one CPU and
4 GiB for each reference and reduction, 900 s each. One thread for
OpenMP and numerical libraries. Retain the original jobs unchanged.
