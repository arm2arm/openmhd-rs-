# Auxiliary positions and windings for W73–76

[Measurements](verification.json) · [Cleaning and physical setup](../b01-cleaning-w76-20261215/README.md)

All 24 endpoints matched the sealed positions and windings. The largest
displacement error was 9.667450e−16 and the peak fraction of the allowed
error was 0.42154%. The initial-velocity and mass-weighted substitution
controls were each detected in all 24 histories. The recorded winding
changes sum to zero over these four windows.

Even-numbered jobs from 5030 to 5076 followed the recorder jobs.
Job 5078 checked the 6,164 intervals from six W72 checkpoints.
Intermediate positions and the rest of the period remain unverified.

```sh
p=tests/reference/m2c_oblique_wave
python3 -B benchmarks/m2/alfven/cleaning/origin_archive.py "$p/b01-origins-w76-20261215" \
  --scalar "$p/b01-cleaning-w76-20261215" --after 72 --through 76 --check \
  --previous "$p/b01-cleaning-w40-20261215" --previous "$p/b01-cleaning-w44-20261215" \
  --previous "$p/b01-cleaning-w48-20261215" --previous "$p/b01-cleaning-w52-20261215" \
  --previous "$p/b01-cleaning-w56-20261215" --previous "$p/b01-cleaning-w60-20261215" \
  --previous "$p/b01-cleaning-w64-20261215" --previous "$p/b01-cleaning-w68-20261215" \
  --previous "$p/b01-cleaning-w72-20261215"
```
