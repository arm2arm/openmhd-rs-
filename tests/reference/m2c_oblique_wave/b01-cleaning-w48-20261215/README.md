# Cleaning scalar on six deforming waves through W48

15 December 2026 UTC. This packet adds W45–48 to the
[previous W37–44 results](../b01-cleaning-w44-20261215/README.md).
The [registration](../../../benchmarks/m2/alfven/cleaning/CONTINUATION.md)
uses periodic 8³ ideal-MHD waves, γ = 5/3, binary64 code units, a unit
cube and three translation frames per wave. Each interval has two
Heun stages. The reference checks the native stream, sealed checkpoints,
step boundaries and predictor data before comparing two distinct
quadratic least-squares calculations of the cleaning source.

| Measurement | W45–48 | W37–48 |
| --- | ---: | ---: |
| Accepted intervals | 6,164 | 18,492 |
| Intervals with changed face keys | 4,318 | 13,056 |
| Cell-stage checks per fit | 6,311,936 | 18,935,808 |
| Largest SVD absolute error | 4.567 × 10⁻²² | 4.633 × 10⁻²² |
| Largest fixed-order absolute error | 2.118 × 10⁻²² | 2.118 × 10⁻²² |

Errors are rounded upward. The gate was 2 × 10⁻¹³. Each of the 24
new cases distinguished the omitted divergence and damping controls.
A change in endpoint face keys can miss a contact inside an interval.

Input review 3360 preceded the 24 independent recorder jobs 3361–3407
(odd). These used four CPUs, 16 GiB and one thread per BLAS library.
Job 3409 joined the two fits and checked continuity with W36, W40 and
W44. The associated [S9 replay](../b01-origins-w48-20261215/README.md)
contains the W44–48 original checkpoint states and velocity traces.
This partial history leaves full-period gauge acceptance open.

```sh
p=tests/reference/m2c_oblique_wave
d=benchmarks/m2/alfven/cleaning
python3 -B "$d/chain.py" "$p/b01-cleaning-w48-20261215" 48 --check \
  --previous "$p/b01-cleaning-w40-20261215" --previous "$p/b01-cleaning-w44-20261215"
```

[Recorded decisions and packet hashes](verification.json).
