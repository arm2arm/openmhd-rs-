# Auxiliary positions and windings for W53–56

[Decision and checksums](verification.json) · [Cleaning checks and physical setup](../b01-cleaning-w56-20261215/README.md)

All 24 end positions and windings agreed with the original sealed
checkpoints. Maximum unwrapped displacement error was below 1.198e−15,
less than 0.518% of the allowance. All 24 histories detected use of
the initial velocity alone or of a mass-weighted velocity. There were
no changes of winding in these four windows.

Jobs 4059–4105 (odd) followed their respective recorder jobs. Job 4107
independently verified the 6,164 intervals and all 24 positions, starting
from the six original W52 checkpoints. This checks endpoint data only.

```sh
p=tests/reference/m2c_oblique_wave
python3 -B benchmarks/m2/alfven/cleaning/origin_archive.py "$p/b01-origins-w56-20261215" \
  --scalar "$p/b01-cleaning-w56-20261215" --check --after 52 --through 56 \
  --previous "$p/b01-cleaning-w40-20261215" --previous "$p/b01-cleaning-w44-20261215" \
  --previous "$p/b01-cleaning-w48-20261215" --previous "$p/b01-cleaning-w52-20261215"
```
