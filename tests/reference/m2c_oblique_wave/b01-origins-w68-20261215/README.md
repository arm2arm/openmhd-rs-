# Auxiliary positions and windings for W65–68

[Measurements](verification.json) · [Cleaning and physical setup](../b01-cleaning-w68-20261215/README.md)

All 24 endpoints matched the sealed positions and windings.
The largest displacement error was 2.668102e-15.
The largest fraction of the allowed error was
1.17227%. Both the frozen initial-velocity
control and the mass-weighted substitution were detected in all
24 histories. The cumulative signed winding change was 0.

The odd-numbered jobs from 4735 through 4781 followed their recorder
jobs. Job 4783 checked 6,160 intervals starting at six W64
checkpoints. The endpoint comparison leaves intermediate positions
unverified.

```sh
p=tests/reference/m2c_oblique_wave
python3 -B benchmarks/m2/alfven/cleaning/origin_archive.py "$p/b01-origins-w68-20261215" \
  --scalar "$p/b01-cleaning-w68-20261215" --after 64 --through 68 --check \
  --previous "$p/b01-cleaning-w40-20261215" --previous "$p/b01-cleaning-w44-20261215" \
  --previous "$p/b01-cleaning-w48-20261215" --previous "$p/b01-cleaning-w52-20261215" \
  --previous "$p/b01-cleaning-w56-20261215" --previous "$p/b01-cleaning-w60-20261215" \
  --previous "$p/b01-cleaning-w64-20261215"
```
