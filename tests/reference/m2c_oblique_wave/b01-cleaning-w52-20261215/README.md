# Independent cleaning replay through W52

[Measured values](verification.json) · [Preceding review](../b01-cleaning-w48-20261215/README.md) · [Procedure](../../../benchmarks/m2/alfven/cleaning/CONTINUATION.md)

W49–52 adds 6,170 accepted intervals to the two 8³ waves in three
translation frames. On W37–52, 17,400 of 24,662 intervals had different
endpoint face keys. The two independent fits each passed 25,253,888
cell-stage comparisons. The largest absolute errors were below
5.294e−22 for SVD and 2.118e−22 for fixed order. The acceptance limit
remains 2e−13. This test tracks the cleaning source. It cannot certify
the timing of every intermediate topology change.

These are binary64 ideal-MHD waves with γ = 5/3 in the periodic unit
cube. Preflight 3899 preceded 24 independent scalar jobs 3900–3946
(even) on four CPUs each. Job 3948 confirmed the join under two Python
interpreters. The [position review](../b01-origins-w52-20261215/README.md)
uses the same physical history. Full-period acceptance remains open.

```sh
p=tests/reference/m2c_oblique_wave
python3 -B benchmarks/m2/alfven/cleaning/chain.py "$p/b01-cleaning-w52-20261215" 52 --check \
  --previous "$p/b01-cleaning-w40-20261215" --previous "$p/b01-cleaning-w44-20261215" \
  --previous "$p/b01-cleaning-w48-20261215"
```
