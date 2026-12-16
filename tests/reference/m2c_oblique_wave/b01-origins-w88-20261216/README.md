# Auxiliary positions and windings for W85–88

[Measurements](verification.json) · [Cleaning and physical setup](../b01-cleaning-w88-20261216/README.md)

All 24 endpoints matched the sealed positions and windings. The peak
displacement error was 9.066747e−16. The largest fraction of the allowed
error was 0.39836%. Using mass weighting exceeded the budget on all
24 histories. Using the initial velocity alone exceeded the budget on
15. The other nine endpoints cannot distinguish this substitution at
the registered tolerance. The total change in winding was zero.

Odd-numbered jobs from 5487 through 5533 followed the recorder jobs.
Job 5535 checked 6,156 intervals starting from six W84 checkpoints.
Intermediate positions and the rest of the period remain unverified.

```sh
p=tests/reference/m2c_oblique_wave
python3 -B benchmarks/m2/alfven/cleaning/origin_archive.py "$p/b01-origins-w88-20261216" \
  --scalar "$p/b01-cleaning-w88-20261216" --after 84 --through 88 --check \
  --previous "$p/b01-cleaning-w40-20261215" --previous "$p/b01-cleaning-w44-20261215" \
  --previous "$p/b01-cleaning-w48-20261215" --previous "$p/b01-cleaning-w52-20261215" \
  --previous "$p/b01-cleaning-w56-20261215" --previous "$p/b01-cleaning-w60-20261215" \
  --previous "$p/b01-cleaning-w64-20261215" --previous "$p/b01-cleaning-w68-20261215" \
  --previous "$p/b01-cleaning-w72-20261215" --previous "$p/b01-cleaning-w76-20261215" \
  --previous "$p/b01-cleaning-w80-20261216" --previous "$p/b01-cleaning-w84-20261216"
```
