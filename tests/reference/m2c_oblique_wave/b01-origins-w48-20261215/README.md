# Auxiliary-origin crossings in the moving 8³ wave family

15 December 2026 UTC. The six [cleaning histories](../b01-cleaning-w48-20261215/README.md)
in W45–48 provide 6,164 accepted Heun intervals for the
[registered S9 replay](../../../benchmarks/m2/alfven/cleaning/ORIGIN.md).
The unit cube is periodic. Positions and signed image counts together
specify the lifted origin. Two high-boost cases advanced past x = 1.

| Wave and window | Opening x | Closing x | Initial x winding | Final x winding |
| --- | ---: | ---: | ---: | ---: |
| Standing, W47 | 0.986130085 | 0.007567831 | 0 | 1 |
| Travelling, W48 | 0.981344087 | 0.002223849 | 0 | 1 |

Both have boost (10, 7, −3) in code units. The y and z windings
remained 0 and −1. All 24 endpoints matched the original position
and winding words exactly. Across the 72 axes the maximum independent
lifted-displacement residual was below 1.325 × 10⁻¹⁵, with at most
0.575% of any error budget used. All 24 windows distinguished use of
only the starting velocity and substitution of mass-weighted velocity.
The regression test also replays each crossing after removing the
positive x turn and requires rejection.

Slurm jobs 3362–3408 (even) used one CPU and 4 GiB each after their
respective recorder checks. Job 3410 reassembled the traces after
3409. They use review source `2f848e0a3a6be75d12ad5201aa111902552d3c8f`.
The original combined member list had SHA-256
`0cb55508124e8eb9e4f60516bb97c202e259105a2fd3744e2b119fefeca5b956`.
Each compressed binary file holds the original five checkpoint states
from W44 through W48 for one frame. Use Python 3.10+ from the root.

```sh
p=tests/reference/m2c_oblique_wave
d=benchmarks/m2/alfven/cleaning
python3 -B "$d/origin_archive.py" "$p/b01-origins-w48-20261215" \
  --scalar "$p/b01-cleaning-w48-20261215" --after 44 --through 48 \
  --previous "$p/b01-cleaning-w40-20261215" --previous "$p/b01-cleaning-w44-20261215" --check
python3 -B "$d/test_chain.py" -v
```

[Displacement budgets, counts and file hashes](verification.json).
This packet covers four windows of the full 128-window period.
