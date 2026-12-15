# Deforming Alfvén waves through window 72

15 December 2026 UTC · [Preceding archive](../b01-gauge-w68-20261215/README.md) · [Measured values](verification.json)

All six 8³ trajectories reached **72 of 128 windows** at
t = 0.15033444857573874 in code units. The constant gauge matched the
native restart words at 432 checkpoints. Both Heun stages of 111,022
intervals were checked from time zero. All 16 new rest and boost
comparisons passed at both ends of each window. The maximum new
normalized L1 state difference was below 2.975e−12 against the
registered 1e−8 limit.

| Wave | New Heun stages | Stages since time zero | Upper bound on new mean drift | Upper bound on offset roundoff |
| --- | ---: | ---: | ---: | ---: |
| Standing | 6,160 | 111,022 | 3.649e−15 | 2.252e−13 |
| Travelling | 6,160 | 111,022 | 3.440e−15 | 2.251e−13 |

Use the [registered definitions](../b01-gauge-20261214/README.md#quantity-and-scope)
for these periodic, binary64 ideal-MHD calculations. The unit cube
contains a guide field (1, 2, 3)/√14, perturbation amplitude 0.1 and
γ = 5/3. At both stages the norm of the volume mean of B minus the guide,
divided by hypot(1, 0.1), must stay below 1e−9. Compare the ordered
binary64 accumulation of the offset with the exact sum of the
represented time increments.

## Replay

From the repository root run

```sh
python3 -B scripts/check_b01_extension.py --through 72
python3 -B scripts/test_b01_extension.py -v
python3 -B scripts/test_b01_gauge.py -v
```

Jobs 4865–4870 each used one CPU and 2 GiB after both wave reviews
passed. They read 34,314,760,678 native bytes in total. The reader
was `01e194e0bdfaa217f4cd92012b9528bdf217b68d`. Job 4871
collected the results on Python 3.12 and repeated the comparison on
the system Python. Job 4881 replayed the joined archive and all 19
regression tests under both interpreters.

For extraction on the archive host use the [six-process protocol](../b01-gauge-w36-20261214/README.md#extract-again-on-the-archive-host)
with the same native parent checkpoints and records. Collect only
after all six outputs succeed.

```sh
python3 -B benchmarks/m2/alfven/extend_b01_gauge.py \
  "$wave" "$boost" 72 "$OUT" "$ROOT45" --after 68
python3 -B scripts/check_b01_extension.py --collect "$OUT" --after 68 --through 72
```

Each trajectory needs 56 more windows for the full-period claim.
Keep the nonconstant scalar, auxiliary displacement, magnetic
divergence and physical convergence checks separate.
