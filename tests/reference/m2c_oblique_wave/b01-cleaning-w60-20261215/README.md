# Independent cleaning replay through W60

[Measured values](verification.json) · [Previous checks](../b01-cleaning-w56-20261215/README.md) · [Procedure](../../../../benchmarks/m2/alfven/cleaning/CONTINUATION.md)

W57–60 adds 6,164 accepted intervals on the standing and travelling
8³ waves in three translation frames. From W37 through W60, 25,990
of 36,990 intervals changed their endpoint face sets. The SVD and
ordered fits each passed 37,877,760 cell-stage comparisons. Peak errors
were 5.2940e-22 and 4.2352e-22, respectively, against the 2e−13 limit.

The periodic unit cube uses binary64 ideal MHD with γ = 5/3. Preflight
4230 checked the case manifests. The odd-numbered jobs from 4231
through 4277 used four CPUs each. Job 4279 joined all six histories.
The [position replay](../b01-origins-w60-20261215/README.md) uses the same
inputs. The endpoint face sets do not establish the timing of all
intermediate topology changes. Full-period acceptance remains open.

```sh
p=tests/reference/m2c_oblique_wave
python3 -B benchmarks/m2/alfven/cleaning/chain.py "$p/b01-cleaning-w60-20261215" 60 --check \
  --previous "$p/b01-cleaning-w40-20261215" --previous "$p/b01-cleaning-w44-20261215" \
  --previous "$p/b01-cleaning-w48-20261215" --previous "$p/b01-cleaning-w52-20261215" \
  --previous "$p/b01-cleaning-w56-20261215"
```
