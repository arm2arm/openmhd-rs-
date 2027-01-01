# Sensitivity of the associated gas fraction

1 January 2027, after the [primary analysis](GAS.md). OpenMHD gives
a higher associated gas fraction in all eight matched groups on both
grids. Check sensitivity to the observer with the **same frozen dark
groups**. Keep the primary analysis unchanged and compare all eight,
including the sole shared pair above the higher floor.

For each of the four completed snapshots on REANA, repeat the
site measurement at one link and require identical mass and count
for every eligible group. Then use volume centres at one link
and both sites and centres at twice the link. Retain the reader's
periodic adjustment of the AREPO centres. Never change the dark
link, labels or selection. At both radii compare a periodic kd-tree
with an independent nearest-image calculation for each gas site
or centre with a candidate. Count all unassigned cells separately,
require the total mass within 10⁻¹² relative, and keep zero assignments.

At each resolution and for each measurement report every matched
fraction divided by the cosmic value, the range and median of signed
OpenMHD minus AREPO differences, and the number of positive
differences. Use the same definition for the two resolutions. This
is a sensitivity diagnostic. Even a persistent sign cannot attribute
the discrepancy to a particular physical or numerical mechanism.

Use one CPU, one thread and 4 GiB per input and for a final reduction,
900 s each. No evolution or changes to the previously registered limits.
