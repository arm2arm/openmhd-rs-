# Deforming Alfvén waves through window 52

15 December 2026 UTC · [Preceding archive](../b01-gauge-w48-20261215/README.md) · [Measured values](verification.json)

All six 8³ trajectories reached **52/128 of one period (40.625%)**.
The independently accumulated constant gauge matched the exact
restart words at 312 checkpoints. Both stages of 80,210 intervals
were checked from time zero. All 16 new comparisons between boosted
and rest frames passed at both ends of each window. The maximum new
normalized L1 state difference was below 2.818e−12 against 1e−8.

| Wave | New Heun stages | Stages since time zero | Upper bound on new mean drift | Upper bound on offset roundoff |
| --- | ---: | ---: | ---: | ---: |
| Standing | 6,170 | 80,210 | 3.959e−15 | 2.658e−13 |
| Travelling | 6,170 | 80,210 | 3.850e−15 | 2.658e−13 |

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
python3 -B scripts/check_b01_extension.py --through 52
python3 -B scripts/test_b01_extension.py -v
python3 -B scripts/test_b01_gauge.py -v
```

Jobs 3840–3845 used one CPU and 2 GiB each to read 34,363,924,388
native bytes. Job 3846 collected both waves on Python 3.12 and
repeated the comparison on the system Python. The input reader was
from `8d58fdd0ccada5be3f53cf2568eb074603376369`. Each packet
pins the original checkpoint, predecessor, review and native record.
To regenerate, follow the [six-process protocol](../b01-gauge-w36-20261214/README.md#extract-again-on-the-archive-host)
and collect only when all six extractions succeed.

```sh
python3 -B benchmarks/m2/alfven/extend_b01_gauge.py \
  "$wave" "$boost" 52 "$OUT" "$ROOT45" --after 48
python3 -B scripts/check_b01_extension.py --collect "$OUT" --after 48 --through 52
```

Each trajectory needs another 76 windows for the full-period claim.
The nonconstant scalar, auxiliary displacement, magnetic divergence
and wave convergence have separate acceptance criteria.
