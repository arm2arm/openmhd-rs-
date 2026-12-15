# Cleaning on a deforming periodic Alfvén wave, windows 41–44

15 December 2026 UTC · [Protocol](../../../../benchmarks/m2/alfven/cleaning/CONTINUATION.md) · [Earlier windows](../b01-cleaning-w40-20261215/README.md) · [Decisions and hashes](verification.json)

All 24 new windows passed. Two independent fits reconstructed both
Heun stages of the nonconstant scalar in each of 512 cells in the
periodic unit cube. These standing and travelling waves use three
velocity frames, ideal gas γ = 5/3, unit magnetic permeability and
a period of 1/√14 in code units. The table rounds error bounds upward.

| Window | Accepted intervals | Intervals with changed faces | Largest SVD error | Largest fixed-order error |
| --- | ---: | ---: | ---: | ---: |
| 41 | 1,540 | 1,070 | 4.633e−22 | 2.118e−22 |
| 42 | 1,540 | 1,062 | 4.633e−22 | 2.118e−22 |
| 43 | 1,542 | 1,068 | 4.500e−22 | 2.118e−22 |
| 44 | 1,540 | 1,058 | 4.236e−22 | 2.118e−22 |
| **New coverage** | **6,162** | **4,258** | **4.633e−22** | **2.118e−22** |

The verification includes the [W37–40 records](../b01-cleaning-w40-20261215/verification.json)
and checks all 12,328 intervals in order. The set of positive face keys,
including periodic images, changed on 8,738 intervals. Both independent
fits passed 12,623,872 scalar comparisons each against the original
absolute bound of 2e−13. Each case detected omitted divergence and
omitted damping. Keep the 27-cell controls for changes that the wave
amplitudes cannot resolve. These measurements cover the cleaning
equation over this segment. Full-period transport remains open.

## Reproduce the reduction

Use Python 3.10+ at the repository root. Each explicit previous archive
must reproduce its saved decision. The reader also checks the links
between native restarts and the separately instrumented checkpoint chain.

```sh
p=tests/reference/m2c_oblique_wave
python3 -B benchmarks/m2/alfven/cleaning/chain.py "$p/b01-cleaning-w44-20261215" 44 \
    --previous "$p/b01-cleaning-w40-20261215" --check
```

The six four-job Slurm chains used jobs 3081–3104. Each job requested
four CPUs and 12 GiB, below the 16 GiB estimate in the registration.
BLAS ran single-threaded. The reader used Python 3.12 for strict paired
iteration and the separate NumPy environment for the fits. Job 3108
reassembled the complete archive and checked the recorded decisions.
All 52 earlier data files matched their existing copies byte for byte.
