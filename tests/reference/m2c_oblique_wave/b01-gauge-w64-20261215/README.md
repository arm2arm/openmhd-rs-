# Deforming Alfvén waves at half a period

15 December 2026 UTC · [Preceding archive](../b01-gauge-w60-20261215/README.md) · [Measured values](verification.json)

All six 8³ trajectories reached **64 of 128 windows** at
t = 0.13363062095621214 in code units. The constant-gauge calculation
matched the native restart words at 384 checkpoints. Both Heun stages
of all 98,702 intervals were checked from time zero. All 16 new
comparisons between boosted and rest frames passed at both ends of
each window. The maximum new normalized L1 state difference was
below 2.858e−12 against the registered limit of 1e−8.

| Wave | New Heun stages | Stages since time zero | Upper bound on new mean drift | Upper bound on offset roundoff |
| --- | ---: | ---: | ---: | ---: |
| Standing | 6,164 | 98,702 | 3.680e−15 | 1.851e−13 |
| Travelling | 6,164 | 98,702 | 3.765e−15 | 1.852e−13 |

The [registered definitions](../b01-gauge-20261214/README.md#quantity-and-scope)
apply to these binary64 ideal-MHD runs in the periodic unit cube.
The guide field is (1, 2, 3)/√14, the perturbation amplitude is 0.1
and γ = 5/3. At both stages the norm of the volume mean of B minus
the guide, divided by hypot(1, 0.1), must stay below 1e−9. The
offset comparison uses exact summation of the represented time
increments alongside the ordered binary64 accumulation.

## Replay

Run the following checks from the repository root.

```sh
python3 -B scripts/check_b01_extension.py --through 64
python3 -B scripts/test_b01_extension.py -v
python3 -B scripts/test_b01_gauge.py -v
```

Jobs 4434–4439 used one CPU and 2 GiB each to read 34,337,271,850
native bytes. Job 4440 collected both waves on Python 3.12 and
repeated the comparison on the system Python. The input reader was
from `53cd0ac8eade27a0be82c71a98bc1522738dfcef`. Each packet
pins the original checkpoint, predecessor, review and native record.
To regenerate, follow the [six-process protocol](../b01-gauge-w36-20261214/README.md#extract-again-on-the-archive-host)
and collect only when all six extractions succeed. Job 4450 passed
all 17 regression tests and rechecked the entire archive under both
Python interpreters.

```sh
python3 -B benchmarks/m2/alfven/extend_b01_gauge.py \
  "$wave" "$boost" 64 "$OUT" "$ROOT45" --after 60
python3 -B scripts/check_b01_extension.py --collect "$OUT" --after 60 --through 64
```

Each trajectory needs another 64 windows for the full-period claim.
The nonconstant scalar, auxiliary displacement, magnetic divergence
and wave convergence have separate acceptance criteria.
