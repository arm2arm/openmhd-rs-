# Six moving Alfvén waves at three quarters of a period

20 December 2026 UTC · [W92](../b01-gauge-w92-20261216/README.md) · [Measurements and hashes](verification.json)

All six 8³ trajectories reached **96 of 128 windows** at t =
0.20044593143431855 in code units. The constant gauge matched the
checkpoint representation at all **576 endpoints**. Replay covered both
Heun stages of 147,986 accepted intervals, or **295,972 stages** across
the six runs. The largest new normalized L1 difference between rest
and boosted frames was 3.287e−12 or less, below the 1e−8 limit.

| Wave | New stages | Total stages | Upper bound on new mean drift | Upper bound on offset roundoff |
| --- | ---: | ---: | ---: | ---: |
| Standing | 6,156 | 147,986 | 3.663e−15 | 4.200e−13 |
| Travelling | 6,156 | 147,986 | 3.630e−15 | 4.200e−13 |

Use the [original definitions](../b01-gauge-20261214/README.md#quantity-and-scope).
This is binary64 ideal MHD in a periodic unit cube, γ = 5/3, guide
field (1, 2, 3)/√14, perturbation amplitude 0.1. The norm of the
difference between the volume mean of B and the guide field, divided
by hypot(1, 0.1), must remain below 1e−9. We compare the stored
offset with ordered binary64 accumulation and the exact sum of the
represented time increments.

## Restart after W94

The first W95 attempt encountered a storage I/O failure. We checked
the original W94 inputs and outputs, regenerated and compared all six
sets of W95 inputs and resumed from the verified W94 checkpoints.
The W95 records here use the second attempt. The physical reader
resolves the original locations through W94 and the recovered
locations from W95. Each review must match its recorded digest.
The [field errors](../b01-errors-w96-20261220/README.md) test a
different property. Full-period gauge validation needs 32 more
windows per trajectory. The evolving scalar and auxiliary positions
require separate replays.

## Reproduction

From the repository root run

```sh
python3 -B scripts/check_b01_extension.py --through 96
python3 -B scripts/test_b01_extension.py -v
python3 -B scripts/test_b01_gauge.py -v
```

Jobs 6679–6684 ran the [six independent extractions](../b01-gauge-w36-20261214/README.md#extract-again-on-the-archive-host)
after both W96 reviews passed. They read 34,287,665,248 native
bytes using the W92 reader from `435903d2a67df781dda17bc33f9c382a5836ea5b`.
Run the extraction with `--after 92` and an endpoint of 96. Job 6685
collected the six recordings, verified the parent chain and repeated
the comparison with a second Python interpreter. The public packet
contains the reductions and signed identities. Original native
streams remain on the archive host.
