# Constant gauge and magnetic mean through 108 of 128 windows

20 December 2026 UTC · [W104](../b01-gauge-w104-20261220/README.md) · [Results and hashes](verification.json)

All 648 constant offsets matched bit for bit, including signs of zero.
The magnetic mean remained within its 1e−9 limit at all 332,924 Heun
stages. This covers 84.375% of a period for each of the six deforming
8³ trajectories. See the [original field, units and norms](../b01-gauge-20261214/README.md#quantity-and-scope).

| W105–108 | Added stages | Maximum normalized mean drift | Maximum absolute offset roundoff |
| --- | ---: | ---: | ---: |
| Standing | 6,166 | 3.55402e−15 | 5.78230e−13 |
| Travelling | 6,166 | 3.24389e−15 | 5.78123e−13 |

Both boost comparisons passed at both ends of all eight new wave
windows. The largest normalized L1 state difference was 3.60887e−12
against a 1e−8 limit. This replay covers the constant gauge and mean.
The nonconstant scalar, full period and spatial convergence remain open.

## Provenance and replay

At `8e62aa58` Slurm job 7508 passed 34 controls and reproduced W104.
The W108 native reviews closed between 21:15:36 and 21:19:27 UTC.
Standing and travelling checks 7475 and 7479 completed at 21:19:37
and 21:19:40. Gate 7480 released W109 at 21:19:49. Job 7526 checked
the source pins, submission inputs, completion receipts and timestamp
order before extraction. Array 7527 read the 24 closed streams in six
one-core tasks with up to five running concurrently, each with 2 GiB.
Job 7528 replayed the joined history on Python 3.12.16 and 3.9.25.
The [extraction procedure](../b01-gauge-w36-20261214/README.md#extract-again-on-the-archive-host)
uses `--after 104` and a final window of 108 on the
[recovered chain](../b01-gauge-w96-20261220/README.md#restart-after-w94).
The interrupted first W95 attempt remains excluded.

```sh
python3 -B scripts/check_b01_extension.py --through 108
python3 -B scripts/test_b01_extension.py -v
python3 -B scripts/test_b01_gauge.py -v
```
