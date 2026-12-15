# Deforming Alfvén waves through window 44

15 December 2026 UTC · [Earlier archive](../b01-gauge-w40-20261214/README.md) · [Measured values](verification.json)

All six 8³ trajectories reached 44/128 of the period (34.375%).
The constant gauge matched the native restart words at **264 checkpoints**.
The independent replay checked both stages of 67,876 accepted intervals
from time zero. All 16 new boost comparisons passed at both ends of
their window. The maximum new normalized L1 state difference was
2.683e−12 or less, against 1e−8.

| Wave | New Heun stages | Stages since time zero | Upper bound on new mean drift | Upper bound on offset roundoff |
| --- | ---: | ---: | ---: | ---: |
| Standing | 6,162 | 67,876 | 4.255e−15 | 1.684e−13 |
| Travelling | 6,162 | 67,876 | 4.058e−15 | 1.685e−13 |

Use the [original definitions](../b01-gauge-20261214/README.md#quantity-and-scope).
These are binary64 ideal-MHD runs in the periodic unit cube, γ = 5/3,
with guide field (1, 2, 3)/√14, perturbation amplitude 0.1 and the
registered resolved-limiters solver on a deforming Voronoi mesh.
At each predictor and corrector the check measures the norm of the
volume-averaged B minus the guide, divided by hypot(1, 0.1), against
1e−9. Offset roundoff compares the binary64 accumulation with an
exact sum over the actual represented timestep lengths.

Run the independent replay from the repository root.

```sh
python3 -B scripts/check_b01_extension.py --through 44
python3 -B scripts/test_b01_extension.py -v
python3 -B scripts/test_b01_gauge.py -v
```

Slurm jobs 2988–2993 read 34,317,516,994 native bytes in six independent
processes using one CPU and 2 GiB each. Job 2994 joined all six chains
on Python 3.12 and repeated the comparison on Python 3.9. The original
extractor was from `30c4fb6256`. Each packet pins its predecessor, the
native stream, checkpoint, review and boost comparison. The solver,
clock and reader settings stayed fixed. To repeat the extraction, follow
the [six-process protocol](../b01-gauge-w36-20261214/README.md#extract-again-on-the-archive-host)
with the following commands. Collect only after all six readers succeed.

```sh
python3 -B benchmarks/m2/alfven/extend_b01_gauge.py \
  "$wave" "$boost" 44 "$OUT" "$ROOT41" --after 40
python3 -B scripts/check_b01_extension.py --collect "$OUT" --after 40 --through 44
```

Each trajectory needs 84 more windows. The final-window reader uses
the exact remaining physical time for a capped last step. Its
synthetic endpoint test provides no physical evidence. The evolving
nonconstant scalar, magnetic divergence, spatial convergence and
full-period wave accuracy require separate checks.
