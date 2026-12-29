# Both clock squares passed the two short checks

All [eight early](early/provenance.json) and [eight late](late/provenance.json)
trajectories completed on REANA. All six [driver and decision controls](controls/provenance.json)
and seven [response controls](response-controls/provenance.json) passed
separately. Each high-redshift run retained the original initial state
and occupied only bin zero. Every late step occupied multiple bins.
The largest normalized momentum error across all 16 cases was
1.30 × 10⁻¹⁷.

## Late mixed clocks against 123 uniform intervals at the same ε

Use the identical clustered catalogue at a = 1, ending at 1.0048.
RMS is the square root of the mean squared vector length over the
262,144 IDs. Positions use nearest images. Peculiar velocities use
the matched reference RMS, 525.44003 or 525.29290 km/s respectively.

| ε | Clock | PM steps | Highest bin | Position RMS / ε | Relative velocity RMS |
| ---: | --- | ---: | ---: | ---: | ---: |
| 0.005 | Coarse | 2 | 5 | 0.00042368 | 0.00026700 |
| 0.005 | Fine | 4 | 4 | 0.00034314 | 0.00013146 |
| 0.005 | Local | 2 | 6 | 0.00024460 | 0.00004944 |
| 0.005 | Joint | 4 | 5 | 0.00009862 | 0.00003126 |
| 0.020 | Coarse | 2 | 3 | 0.00007190 | 0.00002927 |
| 0.020 | Fine | 4 | 2 | 0.00004254 | 0.00002663 |
| 0.020 | Local | 2 | 4 | 0.00005875 | 0.00000763 |
| 0.020 | Joint | 4 | 3 | 0.00001782 | 0.00000657 |

The [native reduction](short.json) measures all 32 bands within the
registered limits. The largest absolute relative power difference
was 1.10 × 10⁻⁷ or less. Coherence was at least 0.999999999999997.
No retained member or same-group particle pair changed at either ε.
The earlier coarse shared-step particle failures remain on record.
A short integration of the same clustered state cannot establish
the power, halo or force history from high redshift.

## Release and runtime

Both four-clock sets meet the [registered prerequisites](PROTOCOL.md).
The early cases took 38–75 s and late cases 52–147 s including
verification and packaging. At a fixed clock the two softenings
differed in late pair-kick counts by less than 4%. The middle-ε
coarse and local trajectories took 5.38 and 6.16 hours. Doubling
those step counts gives an estimate near 11–13 hours for the
two finer clocks, subject to bin occupancy and CPU availability.
Keep the solver timeout of 23 hours and the same eight CPUs and
20 GiB per workflow. No automatic retries.

REANA accepted the [eight full workflows](launch.json) by 09:31 UTC
on 27 December. The upload client interrupted three submissions.
Resuming the missing files in the original workspaces kept a single
run number per case. Queue acceptance makes no claim about the full
trajectories or their measurements.

## Replay

Use CPython 3.12 with NumPy and SciPy, the archived inputs and
one thread per BLAS library. The [native reader](short.py) expects
the unpacked trajectories in ROOT/early/KEY and ROOT/late/KEY,
each with its receipt.json. INITIAL is the pinned a = 1 CSV.
SHARED contains the two unpacked 123-step references. The
[decision replay](release.py) needs the repository records only.

    python3 -B short.py ROOT INITIAL SHARED > replay.json
    diff -u short.json replay.json
    python3 -B release.py
    python3 -B release.py --launch

After the released sets and the five middle-ε trajectories finish,
authenticate the full receipts before comparing all three epochs.
Use ROOT/full/KEY for the outer cases and MIDDLE/KEY for the
original adaptive runs. The [full reader](full.py) rebuilds the
spectra and periodic groups for every epoch. Exit 1 indicates a
missed time limit on accuracy and 2 indicates invalid data.

    python3 -B full.py ROOT MIDDLE > full.json

This was done on 29 December 2026, see [the results](RESULTS.md).
