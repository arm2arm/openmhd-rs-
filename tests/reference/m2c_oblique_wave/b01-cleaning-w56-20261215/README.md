# Independent cleaning replay through W56

[Measured values](verification.json) · [Preceding review](../b01-cleaning-w52-20261215/README.md) · [Procedure](../../../../benchmarks/m2/alfven/cleaning/CONTINUATION.md)

W53–56 adds 6,164 accepted intervals on the two 8³ waves in three
translation frames. On W37–56, 21,730 of 30,826 intervals had different
endpoint face keys. The two independent fits each passed 31,565,824
cell-stage comparisons. Peak errors were below 5.294e−22 for SVD
and 4.236e−22 for fixed order. The acceptance limit remains 2e−13.
These comparisons check the cleaning source. They cannot establish
the timing of every intermediate topology change.

These are binary64 ideal-MHD waves with γ = 5/3 in the periodic unit
cube. Preflight 4057 preceded 24 independent scalar jobs 4058–4104
(even) on four CPUs each. Job 4106 confirmed the join under two Python
interpreters. The [position review](../b01-origins-w56-20261215/README.md)
uses the same physical history. Full-period acceptance remains open.

```sh
p=tests/reference/m2c_oblique_wave
python3 -B benchmarks/m2/alfven/cleaning/chain.py "$p/b01-cleaning-w56-20261215" 56 --check \
  --previous "$p/b01-cleaning-w40-20261215" --previous "$p/b01-cleaning-w44-20261215" \
  --previous "$p/b01-cleaning-w48-20261215" --previous "$p/b01-cleaning-w52-20261215"
```
