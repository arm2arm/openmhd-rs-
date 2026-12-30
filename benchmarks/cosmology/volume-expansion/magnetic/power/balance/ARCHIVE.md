# First-interval volume form

Registered before the additional read-only reduction, 30 December
2026 UTC. REANA returned HTTP 500 while checking the final example
preflight. The [full-interval plan](PROTOCOL.md) and its gates stand.
Use the four previously verified [short traces](../short/RESULTS.md)
as independent evidence, after the six new reader tests passed.
Read only existing outputs. Keep n = 3 and 6, d = 3 and 15 and the
first guide interval of the original four-step clock. The denser
load here is archived and requires no new evolution.

Use the same C, M, S and complete reconstruction. The old traces lack
signed transfers, so evaluate only M = t Σ Δm ∫ Φ dλ. This equals
the face form if the per-cell signed incidences reproduce Δm, a
condition that cannot be checked on these traces. Do not construct
surrogate faces. Compare against the actual first-interval defect
using the same 1e−14 criterion. Retain the same refinement and
cost checks. The archived denser particle load can require more radial
nodes. Record a budget failure if encountered. This diagnostic can
falsify sufficiency of the volume terms on a single interval. It
cannot demonstrate agreement with actual transfers over four steps.

## Outcome

The two-term prediction C+M fails the registered arithmetic comparison
on all four archived first intervals. At six gas planes and three dark
planes it gives the wrong sign. Adding S improves all four and restores
the sign there. It still leaves measurable work. The last column
compares the observed defect with the complete signed account including
the original point-only terms.

| n, dark planes | Observed | C+M | C+M+S | Observed − complete |
|---|---:|---:|---:|---:|
| 3, 3 | +3.25501e−11 | +6.91165e−11 | +3.24024e−11 | +4.53e−19 |
| 3, 15 | +1.09851e−10 | +1.49169e−10 | +1.10470e−10 | +3.58e−20 |
| 6, 3 | −2.00911e−11 | +2.06316e−11 | −1.96461e−11 | −8.15e−20 |
| 6, 15 | +4.91373e−12 | +3.35764e−11 | +5.92024e−12 | +4.47e−19 |

The largest discrepancies in kick work and scaled binding change are
9.87e−24 and 2.51e−19 respectively. The largest quadrature refinement
change is 1.76e−24. The reductions use at most 667,744 radial nodes
and 74 long projections per interval. They read the two
[sparse](../short/sparse/provenance.json) and two
[denser](../short/dense/provenance.json) REANA traces with their
[long reductions](../long/rows/provenance.json). For an archive-only
replay run the following from this directory. The script uses the
earlier hashes to verify inputs and does not run the solver. Platform
math libraries can affect last digits in [the saved results](archived.json).

```sh
python3 -B archived.py | diff -u archived.json -
```
