# Deforming Alfvén waves through window 80

15 December 2026 UTC · [Preceding archive](../b01-gauge-w76-20261215/README.md) · [Measured values](verification.json)

All six 8³ trajectories reached **80 of 128 windows** at
t = 0.16703827619526534 in code units. The constant gauge matched
the native restart words at all 480 checkpoints. The replay covered
both Heun stages of 123,348 accepted intervals from time zero.
The 16 new rest and boost comparisons passed at both ends of each
window. The maximum new normalized L1 state difference was below
3.112e−12 against the registered 1e−8 limit.

| Wave | New Heun stages | Stages since time zero | Upper bound on new mean drift | Upper bound on offset roundoff |
| --- | ---: | ---: | ---: | ---: |
| Standing | 6,162 | 123,348 | 3.668e−15 | 2.901e−13 |
| Travelling | 6,162 | 123,348 | 3.958e−15 | 2.901e−13 |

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
python3 -B scripts/check_b01_extension.py --through 80
python3 -B scripts/test_b01_extension.py -v
python3 -B scripts/test_b01_gauge.py -v
```

Jobs 5142–5147 each used one CPU and 2 GiB after both wave reviews
passed. They read 34,322,448,694 native bytes using the reader at
`a8b92ad7bd09bb98c93e05d14992373abc370044`. Job 5148 collected
the results with Python 3.12 and repeated the comparison on the
system Python.

For extraction on the archive host use the
[six-process protocol](../b01-gauge-w36-20261214/README.md#extract-again-on-the-archive-host)
with the original native parent checkpoints and records. Collect
only after all six outputs succeed.

```sh
python3 -B benchmarks/m2/alfven/extend_b01_gauge.py \
  "$wave" "$boost" 80 "$OUT" "$ROOT45" --after 76
python3 -B scripts/check_b01_extension.py --collect "$OUT" --after 76 --through 80
```

## Regression cost

The test suite now shares the checked histories across the read-only
assertions. Each endpoint still replays from time zero. Starting a new
traversal rereads the files. A separate REANA check under Python 3.11
matched the SHA-256 digests of the full histories and verification records
at all 13 endpoints from W32 to W80. It took 25.63 s with separate
traversals and 5.87 s with one traversal.

On Slurm, jobs 5160 and 5161 compared `c6ca95cb3b` with
`ae16b560d7` on identical archives. Each checked the CLI output
byte for byte, ran the original 16 extension tests, ran those tests
plus a new bounds and ordering test, and passed all five gauge tests.
Each job used one unshared CPU and requested 3 GiB.

| Interpreter | Original extension tests | Updated extension tests | Order |
| --- | ---: | ---: | --- |
| Python 3.9.25 | 62.310 s | 13.135 s | Original first |
| Python 3.12.16 | 47.242 s | 9.684 s | Updated first |

These are single measurements of the Python tests. The integrator is
unchanged. Each trajectory needs 48 more windows to complete a period.
Check the evolving scalar, auxiliary displacement, magnetic divergence
and convergence separately.
