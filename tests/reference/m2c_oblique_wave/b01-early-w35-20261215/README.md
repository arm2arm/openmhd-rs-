# Cleaning and auxiliary motion from W10 through W35

[Recorded decision and hashes](decision.json) · [Registered procedure](../../../../benchmarks/m2/alfven/cleaning/EARLY.md)

All six 8³ trajectories reached the existing W36 input with matching
signed parents. Across 40,106 accepted intervals, 29,660 changed the
endpoint face keys. The two independent cleaning fits passed 41,068,544
cell-stage checks each. The largest errors were below 5.758e−22 (SVD)
and 1.059e−22 (fixed order). All 156 original auxiliary positions and
windings matched. Unwrapped displacement differed by at most 1.252e−15.
All 156 cases detected replacement by the initial or mass-weighted
velocity. Winding numbers stayed fixed over these windows.

The periodic unit cube, ideal gas γ = 5/3, binary64 and unit
permeability match the earlier six wave cases. Reuse the original
scalar packets from [W10](../b01-early-w10-20261215/README.md) and
[W11–17](../b01-early-w17-20261215/README.md) in order. All prior
packets and the matching prefixes of the sealed auxiliary records
were checked before collection. Jobs 3590–3805 supplied one recorder
and one auxiliary check per new case. Job 3807 verified the joined
history. The complete file manifest before sharing earlier packets
had SHA-256 `6e326a664d97d4eae4c501b133437e7d69d266a36430365202661b71853ffcee`.

```sh
p=tests/reference/m2c_oblique_wave
a="$p/b01-early-w35-20261215"
python3 -B benchmarks/m2/alfven/cleaning/prefix.py "$a/scalar" "$a/origins" 35 "$a/decision.json" \
  --previous "$p/b01-early-w10-20261215/scalar" --previous "$p/b01-early-w17-20261215/scalar"
```

The [W1 damping control](../b01-start-w1-20261215/README.md) remains
failed. Do not extrapolate this result beyond the recorded interval.
