# Moving Alfvén waves through window 92

16 December 2026 UTC · [W88 history](../b01-gauge-w88-20261216/README.md) · [Measurements and hashes](verification.json)

All six 8³ trajectories reached **92 of 128 windows** at
t = 0.19209401762455525 in code units. The constant gauge matched
the native checkpoint words at all 552 endpoints. The replay covered
both Heun stages of 141,830 accepted intervals since time zero.
The 16 new rest and boost comparisons passed at both ends of each
window. The largest new normalized L1 difference between frames
was below 3.186e−12 against the registered 1e−8 limit.

| Wave | New Heun stages | Stages since time zero | Upper bound on new mean drift | Upper bound on offset roundoff |
| --- | ---: | ---: | ---: | ---: |
| Standing | 6,162 | 141,830 | 3.539e−15 | 3.876e−13 |
| Travelling | 6,162 | 141,830 | 3.666e−15 | 3.875e−13 |

The [registered definitions](../b01-gauge-20261214/README.md#quantity-and-scope)
specify the periodic binary64 ideal-MHD calculation. The unit cube
contains a guide field (1, 2, 3)/√14, perturbation amplitude 0.1 and
γ = 5/3. At each stage the norm of the volume mean of B minus the guide
divided by hypot(1, 0.1) must stay below 1e−9. The gauge comparison
uses ordered binary64 accumulation and the exact sum of the
represented time increments.

Each trajectory needs **36 more windows** for a full period.
The [field errors](../b01-errors-w88-20261216/README.md) at W88
were still above 68% of the wave amplitude for both waves.
The [evolving scalar](../b01-cleaning-w88-20261216/README.md)
and [auxiliary frame](../b01-origins-w88-20261216/README.md)
also have separate checks through W88. Physical convergence remains open.

## Replay

From the repository root run

```sh
python3 -B scripts/check_b01_extension.py --through 92
python3 -B scripts/test_b01_extension.py -v
python3 -B scripts/test_b01_gauge.py -v
```

Jobs 5616–5621 each used one CPU and 2 GiB after both wave reviews
passed. They read 34,325,485,904 native bytes using the reader at
`2ead7a4f0b4d225253c1f1b9cda8ead5449a823a`. Job 5622 collected
the results with Python 3.12 and repeated the comparison on the
system Python.

For extraction on the archive host use the
[six-process protocol](../b01-gauge-w36-20261214/README.md#extract-again-on-the-archive-host)
with the original native parent checkpoints and records. Collect
only after all six outputs succeed.

```sh
python3 -B benchmarks/m2/alfven/extend_b01_gauge.py \
  "$wave" "$boost" 92 "$OUT" "$ROOT45" --after 88
python3 -B scripts/check_b01_extension.py --collect "$OUT" --after 88 --through 92
```

Jobs 5633 and 5634 replayed the committed archive at
`435903d2a67df781dda17bc33f9c382a5836ea5b` under Python 3.9.25
and 3.12.16 on separate cores. Both reproduced the W88 command output
byte for byte and verified W92. Each passed all 19 previous extension
tests, all 20 updated extension tests and all five gauge tests.
