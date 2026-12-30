# Which collapsed objects can enter the G3 density regime?

30 December 2026 UTC. The [redshift-one transfer](../PROTOCOL.md)
measured a physical threshold of 1.080066913079277 × 10⁻²² kg/m³
and no cells above it. A scan of the 13 existing 64³ C2 gas snapshots
found eight, eleven and seven cells above this threshold at z = 5, 4
and 3 respectively. All other snapshots after z = 63 had zero. The
initial mean is high enough that 148,848 cells clear the threshold at
z = 63, before a galaxy is resolved. Density alone cannot identify a
galaxy. This protocol was written after the density scan and before
matching the dense cells to dark matter groups.

Keep the original γ = 5/3 periodic [C2 parent](../../../gas-box/motion/README.md)
and identify files by the exact digests in [the inventory](inventory.json).
Use the G3 mass and length constants, h = 0.678 and physical volume
(a × comoving length)³. For each of the three post-collapse candidates
record the full 0.2-link catalogue, assign each dense gas site to
the closest dark row within one link and measure host membership.
Check the dense associations independently against exhaustive
minimum-image distances. No cold clouds, metals, stars or black
holes are inserted into the input. Preserve zero results.

For an earlier source continuation require at least 64 dark members,
41 associated gas sites and one site above the existing threshold.
Among qualifying groups prefer the one containing the largest mass
of dense gas, then the greater number of dark members, then lower
dark row, then the earlier epoch. Use the same 40th-neighbour anchor
rule as at redshift one. This is a selection for a source test. It
does not estimate the abundance of star-forming haloes. If no host
qualifies, keep the shortfall on record. All catalogue controls run
independently and concurrently on REANA with one CPU, one thread and
6 GiB per case. Require a separate transfer and freeze the interval
and controls before evolving any candidate.
