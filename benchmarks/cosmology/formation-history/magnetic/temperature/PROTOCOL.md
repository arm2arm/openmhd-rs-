# Endpoint temperatures with a carried magnetic field

31 December 2026 UTC. This diagnostic was specified after the first gas
runs and before reducing temperatures. Use only verified endpoints of
the [32³](../RADIATION.md) and [64³](../RESOLUTION.md) runs, including
the [rank comparison](../RANKS.md). The 32³ cases use eight ranks.
The 64³ cases use eight or sixteen. Require matching case and rank
count, solver and parent hashes, public UV and cooling identities,
`C3part04` seed and clock, checkpoint digest, page checksums, row
hashes, gas budgets and density and specific energy percentiles.

At a = 0.205 evaluate the [validated direct H/He reader](../../../cooling-tables/coupled/temperature/README.md)
from REANA build `om26-t547-7be3301fb3-build.1` on all cells in ID order.
Use the synthetic UV history for both direct and gridded rates and
zero UV for the dark control. For mass m, comoving volume V, conserved
gas energy E and momentum p, pass ρ = (m/V) M/(aL)³ in kg/m³ and
u = 10⁶ (E − |p|²/(2m))/(m a²) in J/kg. M and L come from the checkpoint.
The field energy is stored separately. Check executable, input, output,
epoch, count, profile and UV identity. Require finite temperatures in
[0.01, 10¹⁰] K.

Report the minimum, 10th, 50th and 90th percentiles and maximum by
cell, using sorted indices floor(p × (N − 1)). Give the mass mean and
gas mass fractions at or above 10⁴, 10⁵ and 10⁶ K. These are total-cell
equivalent temperatures assuming primordial composition. Report cells
with positive cold cloud mass separately and repeat the statistics
on cloud-free cells. No separate hot or cold phase temperature, metal
correction or convergence threshold is inferred.

Use one REANA job per completed case, one CPU, one thread and 4 GiB.
In a fresh directory stage `diagnose.py` and the verified
`temperature.gz`. Point `RUN_DIR` at the retained directory containing
`result.json` and `box/restart.bin`. Supply the SHA-256 values of this
script and the original result, respectively. Use `zero`, `direct` or
`gridfine` for CASE, adding `low-` for 32³.

```sh
timeout 1800 python3 -Bu diagnose.py "$SOURCE_SHA" "$RESULT_SHA" "$CASE" "$RANKS" "$RUN_DIR"
```

Collect only `temperature.json` after success. Match its SHA-256 to
the `Verified` line and retain the workflow version.
