# Collective binding at adaptive boundaries

20 December 2026 UTC · [Scalar test](SLAB_ENERGY.md) · [Local geometry](LOCAL_GEOMETRY.md)

## Before the comparison

Use the small periodic mixed-clock trajectory after the scalar test
passes. Retain the same 8³ interlaced PM mesh, cutoff 3, 64 original
gas cells, 64 point particles, G = 1, ideal MHD with γ = 5/3 and fixed
scale factor. Evaluate binding with the disjoint FFT diagnostic for
slab kicks, with either geometry path. Keep the serial volume energy
as a control. No change to the gas, particle or magnetic update.

Require the entire scientific trace, including the potential before
and after each edit, to agree exactly with the previously checked
mixed and fine gravity clocks. Test the first block after a merge.
After that passes, continue to the first split at block four. Include
a two-to-four rank restart and an uninterrupted local trajectory.
Require identical native files against serial per schedule, all gas
commits, migration ledgers, kick work, geometric checks and the three
independent divergence readings. A match does not resolve the known
divergence failures or qualify a collapse.
