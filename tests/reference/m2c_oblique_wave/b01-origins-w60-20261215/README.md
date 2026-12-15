# Auxiliary positions and windings for W57–60

[Decision and checksums](verification.json) · [Physical setup and cleaning](../b01-cleaning-w60-20261215/README.md)

All 24 endpoint positions and signed windings matched the original
sealed checkpoints. The largest displacement error was 8.6710e-16.
The largest fraction of the allowed error was
0.3791%. All 24 histories detected the substitution
of the initial or mass-weighted velocity. No windings changed.

The even-numbered jobs from 4232 through 4278 followed their
respective recorder jobs. Job 4280 independently checked the 6,164
intervals and the position histories from the six W56 checkpoints.
Intermediate positions remain outside the scope of this endpoint test.

```sh
p=tests/reference/m2c_oblique_wave
python3 -B benchmarks/m2/alfven/cleaning/origin_archive.py "$p/b01-origins-w60-20261215" \
  --scalar "$p/b01-cleaning-w60-20261215" --after 56 --through 60 --check \
  --previous "$p/b01-cleaning-w40-20261215" --previous "$p/b01-cleaning-w44-20261215" \
  --previous "$p/b01-cleaning-w48-20261215" --previous "$p/b01-cleaning-w52-20261215" \
  --previous "$p/b01-cleaning-w56-20261215"
```
