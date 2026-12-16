# Deforming Alfvén waves through window 84

16 December 2026 UTC · [Preceding archive](../b01-gauge-w80-20261215/README.md) · [Measured values](verification.json)

All six 8³ trajectories reached **84 of 128 windows** at
t = 0.17539019000502865 in code units. The constant gauge matched
the native restart words at all 504 checkpoints. The replay covered
both Heun stages of 129,512 accepted intervals from time zero.
The 16 new rest and boost comparisons passed at both ends of each
window. The maximum new normalized L1 state difference was below
3.118e−12 against the registered 1e−8 limit.

| Wave | New Heun stages | Stages since time zero | Upper bound on new mean drift | Upper bound on offset roundoff |
| --- | ---: | ---: | ---: | ---: |
| Standing | 6,164 | 129,512 | 3.706e−15 | 3.226e−13 |
| Travelling | 6,164 | 129,512 | 3.914e−15 | 3.226e−13 |

Use the [registered definitions](../b01-gauge-20261214/README.md#quantity-and-scope)
for these periodic, binary64 ideal-MHD calculations. The unit
cube contains a guide field (1, 2, 3)/√14, perturbation amplitude
0.1 and γ = 5/3. At both stages the norm of the volume mean of
B minus the guide divided by hypot(1, 0.1) must stay below 1e−9.
The gauge comparison uses ordered binary64 accumulation and the
exact sum of the represented time increments.

## Replay

From the repository root run

```sh
python3 -B scripts/check_b01_extension.py --through 84
python3 -B scripts/test_b01_extension.py -v
python3 -B scripts/test_b01_gauge.py -v
```

Jobs 5283–5288 each used one CPU and 2 GiB after both wave reviews
passed. They read 34,335,228,140 native bytes using the reader at
`ae16b560d7cdfca23f09e35565a66266e160b69c`. Job 5289 collected
the results with Python 3.12 and repeated the comparison on the
system Python.

For extraction on the archive host use the
[six-process protocol](../b01-gauge-w36-20261214/README.md#extract-again-on-the-archive-host)
with the original native parent checkpoints and records. Collect
only after all six outputs succeed.

```sh
python3 -B benchmarks/m2/alfven/extend_b01_gauge.py \
  "$wave" "$boost" 84 "$OUT" "$ROOT45" --after 80
python3 -B scripts/check_b01_extension.py --collect "$OUT" --after 80 --through 84
```

Jobs 5299 and 5300 replayed the committed archive at
`a16e0b9f7f6a90e02905455799496781fe639a00` under Python 3.9.25
and 3.12.16 on separate cores. Both reproduced the W80 command output
byte for byte and verified W84. Each passed all 17 previous extension
tests, all 18 updated extension tests and all five gauge tests.

Each trajectory needs 44 more windows for a full period. Agreement
between frames and preservation of the mean field can coexist with
large errors in the wave amplitude. The evolving scalar, auxiliary
position, magnetic divergence and physical convergence require
separate checks.
