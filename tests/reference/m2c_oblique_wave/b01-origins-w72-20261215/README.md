# Auxiliary positions and windings for W69–72

[Measurements](verification.json) · [Cleaning and physical setup](../b01-cleaning-w72-20261215/README.md)

All 24 endpoints matched the sealed positions and windings. The largest
displacement error was 9.833529e−16 and the largest fraction of the
allowed error was 0.42152%. Both the frozen initial-velocity control
and the mass-weighted substitution were detected in all 24 histories.
The absolute winding changes sum to one periodic crossing.

The even-numbered jobs from 4888 through 4934 followed their recorder
jobs. Job 4936 checked 6,160 intervals starting at six W68 checkpoints.
Intermediate positions and the rest of the period remain unverified.

```sh
p=tests/reference/m2c_oblique_wave
python3 -B benchmarks/m2/alfven/cleaning/origin_archive.py "$p/b01-origins-w72-20261215" \
  --scalar "$p/b01-cleaning-w72-20261215" --after 68 --through 72 --check \
  --previous "$p/b01-cleaning-w40-20261215" --previous "$p/b01-cleaning-w44-20261215" \
  --previous "$p/b01-cleaning-w48-20261215" --previous "$p/b01-cleaning-w52-20261215" \
  --previous "$p/b01-cleaning-w56-20261215" --previous "$p/b01-cleaning-w60-20261215" \
  --previous "$p/b01-cleaning-w64-20261215" --previous "$p/b01-cleaning-w68-20261215"
```
