# The first flux evaluation already loses entropy

All twelve first-step gas runs reproduced their paired-impulse CSVs
byte for byte. All twelve still failed the local entropy bound.
The independent replay accounted for every plane and stage to within
1.7 × 10⁻¹⁵ in K/K₀. A constant passive scalar followed the recorded
mass fluxes to within 1.5 × 10⁻¹⁴ relative. That passive comparison
cannot establish that the evolving thermal state remains isentropic.

The table reports the plane with the smallest final K/K₀ for each
384-interval run. The signed contributions use the [registered
finite-step weights](PROTOCOL.md). They sum to K/K₀ − 1 up to opening
kick roundoff. Plane numbers start at zero. The smooth term includes
the effect of averaging kinetic energy within a cell.

| Reconstruction | N | Plane | Smooth flux | First flux minus smooth | Heun correction | Final change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Drift | 8 | 1 | −1.11975e−4 | −5.76416e−6 | +1.03535e−6 | −1.16704e−4 |
| Drift | 16 | 6 | −8.09552e−5 | −5.83476e−4 | +2.92528e−6 | −6.61506e−4 |
| Drift | 32 | 13 | −2.73842e−5 | −2.14653e−4 | +5.10119e−7 | −2.41527e−4 |
| Limited linear | 8 | 0 | −2.93906e−4 | +3.14709e−5 | +1.33054e−6 | −2.61105e−4 |
| Limited linear | 16 | 0 | −7.90481e−5 | +3.73882e−6 | +7.31399e−7 | −7.45778e−5 |
| Limited linear | 32 | 0 | −2.04404e−5 | +4.99214e−7 | +5.38086e−7 | −1.94031e−5 |

In the 32³ Drift minimum the lower interface contributes +7.28015e−5
of the first-flux difference and the upper one contributes −2.87454e−4.
Their sum accounts for 89% of the deficit. The second evaluation
reduces the deficit slightly. Extrapolating the two measured first
rates to zero opening kick gives −2.19374e−4 with the same weights.
The corresponding 16³ estimate is −5.8504e−4. The discrepancy persists
in that extrapolation. These two samples do not isolate an individual
limiter or Riemann branch.

For limited linear, the seam minimum already has the sign and scale of
the smooth term. Resolving face bias alone would leave this
[cell-averaging problem](../entropy-projection/README.md).
No longer trajectory or change to the original gates follows.

## Replay

The [receipts](rows/provenance.json) record the two Rust checks,
seven independent reader checks and twelve REANA runs at
`397ba2e334`. Each run produced a CSV and a separate plane ledger.
The isolated workflow filename `face.flux` becomes `CASE.flux`
in the archive. From the repository root run

```sh
d=benchmarks/cosmology/coupled-box/entropy-faces
python3 -B "$d/audit.py" "$d/rows" > measured.json
cmp measured.json "$d/results.json"
```

The [report](results.json) retains both clock resolutions. The
expected results are `accounting_pass=true` and `physical_pass=false`.

The [three ledger regressions](regression/provenance.json) passed
at `1995f492e7`. Both output options reject checkpoint extensions
before a run can overwrite the ledger. The face audit still preserves
paired checkpoint bytes and the viscosity trial still forbids restart.
