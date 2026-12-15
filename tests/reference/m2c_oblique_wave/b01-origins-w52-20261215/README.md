# Auxiliary positions and windings for W49–52

[Decision and checksums](verification.json) · [Cleaning checks and physical setup](../b01-cleaning-w52-20261215/README.md)

All 24 end positions and windings agreed with the original sealed
checkpoints. Maximum unwrapped displacement error was below 1.009e−15,
less than 0.436% of the allowance. All 24 histories detected use of
the initial velocity alone or of a mass-weighted velocity. There were
no changes of winding in these four windows. The previous packet
retains the two earlier x crossings.

Jobs 3901–3947 (odd) followed their respective recorder jobs. Job 3949
independently verified the 6,170 intervals and all 24 positions, starting
from the six original W48 checkpoints. This checks endpoint data only.

```sh
p=tests/reference/m2c_oblique_wave
python3 -B benchmarks/m2/alfven/cleaning/origin_archive.py "$p/b01-origins-w52-20261215" \
  --scalar "$p/b01-cleaning-w52-20261215" --check --after 48 --through 52 \
  --previous "$p/b01-cleaning-w40-20261215" --previous "$p/b01-cleaning-w44-20261215" \
  --previous "$p/b01-cleaning-w48-20261215"
```
