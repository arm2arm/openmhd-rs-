# Auxiliary positions and windings for W77–80

[Measurements](verification.json) · [Cleaning and physical setup](../b01-cleaning-w80-20261216/README.md)

All 24 endpoints matched the sealed positions and windings. The largest
displacement error was 1.180469e−15 and the peak fraction of the allowed
error was 0.51664%. The replay detected the initial-velocity and
mass-weighted substitutions in all 24 histories each. The recorded
winding changes sum to zero over these four windows.

Even-numbered jobs from 5166 through 5212 followed the recorder jobs.
Job 5214 checked 6,162 intervals starting from six W76 checkpoints.
Intermediate positions and the rest of the period remain unverified.

```sh
p=tests/reference/m2c_oblique_wave
python3 -B benchmarks/m2/alfven/cleaning/origin_archive.py "$p/b01-origins-w80-20261216" \
  --scalar "$p/b01-cleaning-w80-20261216" --after 76 --through 80 --check \
  --previous "$p/b01-cleaning-w40-20261215" --previous "$p/b01-cleaning-w44-20261215" \
  --previous "$p/b01-cleaning-w48-20261215" --previous "$p/b01-cleaning-w52-20261215" \
  --previous "$p/b01-cleaning-w56-20261215" --previous "$p/b01-cleaning-w60-20261215" \
  --previous "$p/b01-cleaning-w64-20261215" --previous "$p/b01-cleaning-w68-20261215" \
  --previous "$p/b01-cleaning-w72-20261215" --previous "$p/b01-cleaning-w76-20261215"
```
