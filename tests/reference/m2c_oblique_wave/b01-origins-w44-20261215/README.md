# Auxiliary-grid motion in windows 41–44

15 December 2026 UTC · [Test definition](../../../../benchmarks/m2/alfven/cleaning/ORIGIN.md) · [Earlier restart positions](../b01-origins-w40-20261215/README.md) · [Checks and digests](verification.json)

All 24 additional signed windings and wrapped positions matched the
original binary64 checkpoints exactly. Each of the six opening states
matches the previous archive's final 82,500 bytes. The 512-cell
trajectories use a unit periodic cube, γ = 5/3 and unit magnetic
permeability. Each wave period in code units is 1/√14.

| Wave and boost | Accepted intervals | Largest absolute lifted displacement error |
| --- | ---: | ---: |
| Standing, 0 | 1,028 | 5.911e−17 |
| Standing, 1 | 1,025 | 8.974e−16 |
| Standing, 2 | 1,028 | 9.672e−16 |
| Travelling, 0 | 1,028 | 6.921e−16 |
| Travelling, 1 | 1,025 | 1.044e−15 |
| Travelling, 2 | 1,028 | 1.188e−15 |

Error bounds round upward. The independently summed displacement used
less than 0.517% of the rounding allowance on every axis. Every new
window detected both first-stage-only and mass-weighted displacements.
There were no winding changes here. Keep the synthetic periodic crossing
controls. This comparison checks the motion accumulated between restart
endpoints. Per-stage observations need the separate rate recorder.

## Reproduce the review

Use Python 3.10+ from the repository root. The command checks the
[scalar chain](../b01-cleaning-w44-20261215/README.md), stage clocks,
original checkpoint seals, recorded velocity means and both sensitivity
controls. The compact packets contain the original checkpoints and
velocity means. Regenerating the means requires the full gas records.

```sh
p=tests/reference/m2c_oblique_wave
d=benchmarks/m2/alfven/cleaning
python3 -B "$d/origin_archive.py" "$p/b01-origins-w40-20261215" --check
python3 -B "$d/origin_archive.py" "$p/b01-origins-w44-20261215" --check \
    --scalar "$p/b01-cleaning-w44-20261215" --previous "$p/b01-cleaning-w40-20261215" \
    --after 40 --through 44
```

Slurm preflight 3151 verified the cleaning decision and input inventory.
Jobs 3180–3203 extracted all six histories. Job 3204 tested the reader,
repeated the earlier checks and joined all 6,162 new intervals.
