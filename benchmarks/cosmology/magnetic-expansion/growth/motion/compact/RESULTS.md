# Compact HLLD recovers the magnetic trend on both grids

**All four perturbed fixed runs passed. All four moving runs missed
the 2% gas growth bound.** The guide slowed the gas on both grids.
The [linear method](../RESULTS.md) had increased growth on both.
The [registered comparison](PROTOCOL.md) ended at 8³ after these
failures. The 16³ cases were withheld.

## Gas mode and field response

The table gives the 64-step results for a = 0.25 to 0.3125. Values
are relative to the measured initial mode. The comparison uses the
mass-weighted centroid sum in all cases. The last column also
integrates the piecewise constant gas density over the actual cells.

| Field | Motion | Centroid growth | Target | Error | Integral growth |
|---|---|---:|---:|---:|---:|
| Zero | Fixed | 1.176679 | 1.195827 | 1.601% | 1.176679 |
| Zero | Planes | 1.167781 | 1.195827 | 2.345% | 1.176776 |
| Guide | Fixed | 1.175717 | 1.191718 | 1.343% | 1.175717 |
| Guide | Planes | 1.167022 | 1.191718 | 2.072% | 1.175815 |

The guide changed growth by −0.000962 on the fixed grid and
−0.000759 on moving cells, compared with −0.004109 in the
independent linear calculation. Both underestimate magnetic
suppression. The 32-step moving gas errors were 2.349% and 2.076%.
The maximum change on clock doubling was under 3.83 × 10⁻⁵ relative.

On the moving guide, the integrated transverse field response was
0.175814964, only 1.10 × 10⁻⁷ below the integrated gas compression.
The gas centroid measurement differs from its integral by 0.008793.
Both measurements describe the same stored cells. Substituting
the integral would change the verdict. The original decision stands.

The 64-step guide energy defects were −5.643 × 10⁻¹³ on the fixed
grid and +1.560 × 10⁻¹² on the moving grid, in code units. The
normalized area-weighted least-squares trace stayed below 9.79 × 10⁻¹⁷
and arithmetic and limited face divergences below 1.96 × 10⁻¹⁶.
The maximum relative mass error was under 1.14 × 10⁻¹⁴. All four
uniform controls, all dark matter growth checks, all 268 checkpoint
pairs and all accounting checks passed. Pressure remained positive.
The symmetry, synchronized clock and gas point-mass approximation
are those of the [parent study](../PROTOCOL.md).

## Replay

[Thirteen Rust and nine reader controls](controls/provenance.json)
passed before the [12 physical workflows](rows/provenance.json) on
30 December 2026. Solver `758a2d3a3` accepts `--fixed-compact` and
`--planes-compact` before the original case names. The reader at
`b0bd449de` also verifies the earlier linear archive. From this
directory run the following. Status 1 records the physical failure.

```sh
rc=0
python3 -B ../motion.py rows > /tmp/compact-growth.json || rc=$?
test "$rc" -eq 1 && cmp results.json /tmp/compact-growth.json
```
