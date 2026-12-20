# Constant gauge and magnetic mean through 104 of 128 windows

20 December 2026 UTC · [W96](../b01-gauge-w96-20261220/README.md) · [W100](../b01-gauge-w100-20261220/verification.json) · [W104](verification.json)

All 624 endpoints and 320,592 Heun stages passed the constant-offset
and magnetic-mean replay. This covers 81.25% of a period for each of
the six 8³ trajectories. Use the [original field, units and norms](../b01-gauge-20261214/README.md#quantity-and-scope).
The limit on normalized mean drift is 1e−9. The maximum difference
between boosted and unboosted states must remain below 1e−8.

| Windows | Wave | Added stages | Mean drift at most | Offset roundoff at most | Block maximum normalized L1 |
| --- | --- | ---: | ---: | ---: | ---: |
| 97–100 | Standing | 6,156 | 3.786e−15 | 4.525e−13 | 3.396e−12 |
| 97–100 | Travelling | 6,156 | 3.593e−15 | 4.525e−13 | 3.396e−12 |
| 101–104 | Standing | 6,154 | 3.584e−15 | 5.133e−13 | 3.506e−12 |
| 101–104 | Travelling | 6,154 | 3.441e−15 | 5.133e−13 | 3.506e−12 |

The last column reports the maximum over both waves in each block.
Jobs 7416–7421 read the 48 new streams once at source `4122d133`
using the [extraction procedure](../b01-gauge-w36-20261214/README.md#extract-again-on-the-archive-host)
with `--after 96` through 104. Job 7422 verified the combined history
on two interpreters. Job 7427 retained the original four-window
boundaries for the cleaning observer. It checked the combined history
against the two joined packets, including every stage and comparison.
Each packet can also be regenerated directly from its preceding one.
Keep the [interrupted W95 attempt](../b01-gauge-w96-20261220/README.md#restart-after-w94).

```sh
python3 -B scripts/check_b01_extension.py --through 104
python3 -B scripts/test_b01_extension.py -v
python3 -B scripts/test_b01_gauge.py -v
```

This does not validate the nonconstant scalar, full-period transport
or spatial convergence.
