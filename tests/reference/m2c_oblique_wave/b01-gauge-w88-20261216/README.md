# Moving Alfvén waves through window 88

16 December 2026 UTC · [W84 history](../b01-gauge-w84-20261216/README.md) · [Measurements and hashes](verification.json)

All six 8³ trajectories reached **88 of 128 windows** at
t = 0.18374210381479195 in code units. The constant gauge matched
the native checkpoint words at all 528 endpoints. The replay covered
both Heun stages of 135,668 accepted intervals from time zero.
The 16 new rest and boost comparisons passed at both ends of each
window. The maximum new normalized L1 difference between frames
was below 3.169e−12 against the registered 1e−8 limit.

| Wave | New Heun stages | Stages since time zero | Upper bound on new mean drift | Upper bound on offset roundoff |
| --- | ---: | ---: | ---: | ---: |
| Standing | 6,156 | 135,668 | 3.978e−15 | 3.551e−13 |
| Travelling | 6,156 | 135,668 | 4.312e−15 | 3.550e−13 |

The [registered definitions](../b01-gauge-20261214/README.md#quantity-and-scope)
specify the periodic binary64 ideal-MHD calculation. The unit cube
contains a guide field (1, 2, 3)/√14, perturbation amplitude 0.1 and
γ = 5/3. At each stage the norm of the volume mean of B minus the guide
divided by hypot(1, 0.1) must stay below 1e−9. The gauge comparison
uses ordered binary64 accumulation and the exact sum of the
represented time increments.

Each trajectory needs **40 more windows** for a full period.
Agreement between frames can coexist with large wave errors.
The [physical error history](../b01-errors-w84-20261216/README.md)
and [evolving scalar](../b01-cleaning-w84-20261216/README.md)
have separate checks through W84. Physical convergence remains open.

## Replay

From the repository root run

```sh
python3 -B scripts/check_b01_extension.py --through 88
python3 -B scripts/test_b01_extension.py -v
python3 -B scripts/test_b01_gauge.py -v
```

Jobs 5462–5467 each used one CPU and 2 GiB after both wave reviews
passed. They read 34,287,589,128 native bytes using the reader at
`a16e0b9f7f6a90e02905455799496781fe639a00`. Job 5468 collected
the results with Python 3.12 and repeated the comparison on the
system Python.

For extraction on the archive host use the
[six-process protocol](../b01-gauge-w36-20261214/README.md#extract-again-on-the-archive-host)
with the original native parent checkpoints and records. Collect
only after all six outputs succeed.

```sh
python3 -B benchmarks/m2/alfven/extend_b01_gauge.py \
  "$wave" "$boost" 88 "$OUT" "$ROOT45" --after 84
python3 -B scripts/check_b01_extension.py --collect "$OUT" --after 84 --through 88
```

Jobs 5480 and 5481 replayed the committed archive at
`2ead7a4f0b4d225253c1f1b9cda8ead5449a823a` under Python 3.9.25
and 3.12.16 on separate cores. Both reproduced the W84 command output
byte for byte and verified W88. Each passed all 18 previous extension
tests, all 19 updated extension tests and all five gauge tests.
