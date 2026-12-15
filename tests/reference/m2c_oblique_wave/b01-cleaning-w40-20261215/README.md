# Cleaning on a deforming periodic Alfvén wave, windows 37–40

15 December 2026 UTC. [Registered method](../../../../benchmarks/m2/alfven/cleaning/PLAN.md) · [Window 36](../b01-cleaning-w36-20261214/README.md) · [All measured errors and file hashes](verification.json)

All 24 continuations passed both independent scalar checks. Each
trajectory covers four more intervals of length T/128, starting from
the [window 36](../b01-cleaning-w36-20261214/verification.json)
checkpoint. This check covers the nonconstant scalar in windows 37–40.
The [constant-gauge replay](../b01-gauge-w44-20261215/README.md)
covers a longer interval. Full-period gauge validation remains open.

| Window | Accepted intervals | Intervals with face changes | Largest SVD error | Largest fixed-order error |
| --- | ---: | ---: | ---: | ---: |
| 37 | 1,544 | 1,128 | 4.368e−22 | 2.118e−22 |
| 38 | 1,540 | 1,124 | 4.633e−22 | 2.118e−22 |
| 39 | 1,542 | 1,126 | 4.236e−22 | 2.118e−22 |
| 40 | 1,540 | 1,102 | 4.500e−22 | 2.118e−22 |
| **Total or maximum** | **6,166** | **4,480** | **4.633e−22** | **2.118e−22** |

The table rounds error bounds upward. The six cases per row use the
same standing and travelling waves in three frames as window 36.
The 512 moving cells fill a periodic unit cube. In code units the
period is 1/√14, γ = 5/3 and magnetic permeability is one.
Both fits check all 512 cells at the predictor and corrector,
giving 6,313,984 comparisons per fit. Face changes count differences
in positive face keys including periodic images at adjacent snapshots.

The [reader](../../../../benchmarks/m2/alfven/cleaning/chain.py) checks
the recorder and native checkpoint chains, exact ticks, hashes, scalar
variation and both independently reconstructed updates. The singular
value decomposition and fixed-order normal equations each satisfy
the registered absolute tolerance of 2e−13. Each case distinguishes an
omitted divergence or damping term. The small deforming controls are
still needed to distinguish a frozen radius or source.

## Reproduce the review

Use Python 3.10 or later from the repository root.

```sh
python3 -B benchmarks/m2/alfven/cleaning/chain.py \
    tests/reference/m2c_oblique_wave/b01-cleaning-w40-20261215 40 --check
```

Slurm preflight 3001 checked the original inputs. Jobs 3003–3026
recorded and reviewed the six sequences. Job 3063 joined the sequences
and compared the saved results to each original run. The review reads
the compact per-interval records here. Regenerating the records needs
the archived native inputs, recorder and predictor output.
