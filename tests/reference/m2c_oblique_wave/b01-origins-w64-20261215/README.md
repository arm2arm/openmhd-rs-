# Auxiliary positions and windings for W61–64

[Decision and checksums](verification.json) · [Physical setup and cleaning](../b01-cleaning-w64-20261215/README.md)

All 24 endpoint positions and signed windings matched the original
sealed checkpoints. The largest displacement error was 1.2333e-15.
The largest fraction of the allowed error was
0.5403%. All 24 histories detected the substitution
of the initial or mass-weighted velocity. The accumulated winding change was 1.

The odd-numbered jobs from 4453 through 4499 followed their
respective recorder jobs. Job 4501 independently checked the 6,164
intervals and the position histories from the six W60 checkpoints.
Intermediate positions remain outside the scope of this endpoint test.

```sh
p=tests/reference/m2c_oblique_wave
python3 -B benchmarks/m2/alfven/cleaning/origin_archive.py "$p/b01-origins-w64-20261215" \
  --scalar "$p/b01-cleaning-w64-20261215" --after 60 --through 64 --check \
  --previous "$p/b01-cleaning-w40-20261215" --previous "$p/b01-cleaning-w44-20261215" \
  --previous "$p/b01-cleaning-w48-20261215" --previous "$p/b01-cleaning-w52-20261215" \
  --previous "$p/b01-cleaning-w56-20261215" --previous "$p/b01-cleaning-w60-20261215"
```
