# Does work on transported mass change the gas profiles?

Registered on 1 January 2027, after the [fixed-radius comparison](../PROFILES.md)
and the [z = 0 energy experiment](../../../../../../../gas-box/angle/heat/README.md).
The earlier experiment used a different mesh motion and halo selection.
Use the same periodic volume, precision, units, mass cuts, cosmology,
initial dark IDs and shared clock as the [a = 0.4 runs](../PROTOCOL.md).
No change in production behaviour. Omitting work is intentionally
nonconservative and cannot qualify a solver.

## First check the existing source-free histories

Use the [original energy checks](../../debt/PROTOCOL.md) on both grids.
Recheck every state and ID digest at z = 7, 5, 4, 3, 2 and 1.5, the
opening, the endpoint phase digest, the final restart and complete
history. Recompute the heat from both entropy and total energy. Use
the same work, phase and spatial partitions and the reference 007
high-cut dark cohort. Require both energy residuals within 2% of
kinetic energy, gas mass drift ≤ 10⁻¹⁰, relative volume error ≤ 10⁻⁹,
normalized momentum ≤ 10⁻⁶, no retries and all existing integrity,
entropy, partition and ledger checks. Report failures per epoch.
Do not start a modified evolution if these checks fail. Two REANA
jobs, one per trajectory, one CPU, 4 GiB, 900 s.

## Isolate one contribution

In a temporary REANA source copy use the original release revision
`8f1bc4620`, toolchain, locked dependencies and flags. Apply only
the earlier [work suppression](../../../../../../../gas-box/angle/heat/no-work.patch)
to the nonmagnetic flow function. Verify the input and altered file
digests. Keep magnetic, entropy recovery and all other terms unchanged.
Require formatting, Clippy, compilation, the original ID controls and
zero-duration restoration before the modified continuation. Use four
CPUs and 8 GiB for the build. Retain the checked production trajectories.

Use one separate REANA job per resolution for the same z = 63 opening
to z = 10 followed by a restart to a = 0.4. Use gas-collapsing,
--dark-ids, 16 Rayon workers and 16 / 24 GiB on 32³ / 64³, one thread
for other libraries, 2.5 hours per invocation and 10,800 s outer limit.
Keep both output histories and all intervening snapshots. Require the
same checks as above, reporting the two energy residuals as measurements
even when they fail. Do not select or adopt this diagnostic solver.

Hold fixed the original eight sets of common dark IDs and compare their
centres in all three calculations. No selection on the new outcome.
At the [same radii](../RADIAL.md), measure the signed difference in
normalized gas fraction and the ratios of gas mass, dark mass and mean
specific thermal energy to AREPO. The primary comparison uses cell
centres and the shared dark cohort. Report the 200 kpc/h result on 64³,
the number of groups with a smaller absolute fraction gap, the other
four radii, the coarser grid and the high-cut pair separately. Compare
any improvement with the change in global energy balance. An isolated
numerical response cannot identify the exact implementation in AREPO.
