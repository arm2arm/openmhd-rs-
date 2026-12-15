# Deforming Alfvén waves through window 76

15 December 2026 UTC · [Preceding archive](../b01-gauge-w72-20261215/README.md) · [Measured values](verification.json)

All six 8³ trajectories reached **76 of 128 windows** at
t = 0.15868636238550204 in code units. The constant gauge matched
the native restart words at 456 checkpoints. The replay checked
both Heun stages of 117,186 accepted intervals from time zero.
All 16 new rest and boost comparisons passed at both ends of each
window. The maximum new normalized L1 state difference was
3.069e−12 or less against the registered 1e−8 limit.

| Wave | New Heun stages | Stages since time zero | Upper bound on new mean drift | Upper bound on offset roundoff |
| --- | ---: | ---: | ---: | ---: |
| Standing | 6,164 | 117,186 | 3.573e−15 | 2.577e−13 |
| Travelling | 6,164 | 117,186 | 3.426e−15 | 2.576e−13 |

Use the [registered definitions](../b01-gauge-20261214/README.md#quantity-and-scope)
for these periodic, binary64 ideal-MHD calculations. The unit
cube contains a guide field (1, 2, 3)/√14, perturbation amplitude
0.1 and γ = 5/3. At both stages the norm of the volume mean of
B minus the guide divided by hypot(1, 0.1) must stay below 1e−9.
The offset comparison uses ordered binary64 accumulation and the
exact sum of the represented time increments.

## Replay

From the repository root run

```sh
python3 -B scripts/check_b01_extension.py --through 76
python3 -B scripts/test_b01_extension.py -v
python3 -B scripts/test_b01_gauge.py -v
```

Jobs 5008–5013 each used one CPU and 2 GiB after both wave reviews
passed. They read 34,335,852,068 native bytes using the reader at
`1d838dbbc46552af72883cd1f917e5d92dc391d8`. Job 5014 collected
the results with Python 3.12 and repeated the comparison on the
system Python. Job 5026 replayed the joined archive and all 20
regressions on both interpreters.

For extraction on the archive host use the
[six-process protocol](../b01-gauge-w36-20261214/README.md#extract-again-on-the-archive-host)
with the original native parent checkpoints and records. Collect
only after all six outputs succeed.

```sh
python3 -B benchmarks/m2/alfven/extend_b01_gauge.py \
  "$wave" "$boost" 76 "$OUT" "$ROOT45" --after 72
python3 -B scripts/check_b01_extension.py --collect "$OUT" --after 72 --through 76
```

Each trajectory needs 52 more windows to complete a period. Check
the evolving scalar, auxiliary displacement, magnetic divergence
and convergence separately.
