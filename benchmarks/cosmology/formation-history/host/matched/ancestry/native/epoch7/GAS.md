# Gas near the matched groups and large-scale density power

Registered on 1 January 2027 after the 32³ dark comparison and before
the 64³ native endpoint or any gas comparisons here. These are exploratory
C2 measurements at a ≈ 0.4. The [z = 0 comparison](../../../../../../gas-box/arepo/PROTOCOL.md)
has its own solver, epoch and limits. Do not apply those verdicts here.

Use precisely the four unrefined snapshots in the [dark matter
comparison](PROTOCOL.md). Verify the snapshot and complete dark map
digests. Require all gas masses and volumes positive and finite,
the box volume and cosmic gas mass fraction correct to 10⁻⁹ relative,
and full assignment of every gas cell into one of the following bins.

* Attach a gas **site** to the nearest dark particle within one link
  (0.2 initial mean spacings) under periodic distances, lowest original
  particle ID on an exact tie. Gas cannot bridge groups. Check every
  assignment by sparse bins and an independent periodic kd-tree.
* Count all cells and masses in groups above the lower nominal cut,
  below that cut and outside the link. Include groups without any gas.
  Validate all three totals against the full gas mass to 10⁻¹² relative.
  Use the ratio of gas to total associated mass divided by Ωb/Ωm.
  This definition differs from an enclosed spherical fraction.
* Compare only those pairs satisfying the four membership comparisons
  in each selection, including both nominal and exact floors. Report
  each gas fraction and total mass and the signed differences relative
  to AREPO at each resolution. Retain all unmatched objects in the raw
  records. Preserve an empty comparison if no pair survives.

Also measure gas, dark and combined spectra with the [existing cloud
assignment and window correction](../../../../../../gas-box/judge.py)
on the same 128³ analysis grid for all four inputs. For this measure
use gas cell centres, including the [AREPO shift correction](../../../../../../gas-box/arepo/compare.py).
Report every positive shell with mean k below 0.4 h/Mpc. Compare
OpenMHD to AREPO within resolution and each code to itself across
resolutions. Include the small time offset. Two grids and one box
cannot give an order of convergence or cosmic variance.

One REANA job per input after periodic, tie, cutoff and partition
controls, then one reduction. Use one CPU, one thread, 4 GiB and
a 900 s limit per job. Reuse completed data only.
