# Deforming Alfvén waves through window 56

15 December 2026 UTC · [Preceding archive](../b01-gauge-w52-20261215/README.md) · [Measured values](verification.json)

All six 8³ trajectories reached **56/128 of one period (43.75%)**.
The independently accumulated constant gauge matched the exact
restart words at 336 checkpoints. Both stages of 86,374 intervals
were checked from time zero. All 16 new comparisons between boosted
and rest frames passed at both ends of each window. The maximum new
normalized L1 state difference was below 2.852e−12 against 1e−8.

| Wave | New Heun stages | Stages since time zero | Upper bound on new mean drift | Upper bound on offset roundoff |
| --- | ---: | ---: | ---: | ---: |
| Standing | 6,164 | 86,374 | 4.048e−15 | 2.902e−13 |
| Travelling | 6,164 | 86,374 | 4.371e−15 | 2.902e−13 |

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
python3 -B scripts/check_b01_extension.py --through 56
python3 -B scripts/test_b01_extension.py -v
python3 -B scripts/test_b01_gauge.py -v
```

Jobs 4037–4042 used one CPU and 2 GiB each to read 34,333,795,076
native bytes. Job 4043 collected both waves on Python 3.12 and
repeated the comparison on the system Python. The input reader was
from `70adb8ff6f6679fd2514709512519fae23acc571`. Each packet
pins the original checkpoint, predecessor, review and native record.
To regenerate, follow the [six-process protocol](../b01-gauge-w36-20261214/README.md#extract-again-on-the-archive-host)
and collect only when all six extractions succeed.

```sh
python3 -B benchmarks/m2/alfven/extend_b01_gauge.py \
  "$wave" "$boost" 56 "$OUT" "$ROOT45" --after 52
python3 -B scripts/check_b01_extension.py --collect "$OUT" --after 52 --through 56
```

Each trajectory needs another 72 windows for the full-period claim.
The nonconstant scalar, auxiliary displacement, magnetic divergence
and wave convergence have separate acceptance criteria.
