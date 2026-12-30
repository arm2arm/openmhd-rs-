# MPI placement and time spent in the source driver

**All four source runs used one MPI shared-memory domain.** The
profile records agreed with the scheduler's single-node setup.
Every checkpoint and every physical history field matched the
[earlier single-pass run](../single-pass/README.md) at the same
layout, including the four-to-eight-rank restart. The supplied
[replay](check.py) reconstructs each output archive using only
the new elapsed columns, then checks the archived digests and
remote traffic.

## Measurements on 30 December 2026

Each row is one REANA job with one CPU and one thread per MPI rank
and 12 GiB total memory. These jobs measured the deliberately dense
wind and black-hole controls. At 32³ they include 65,536 stars and
32,766 wind pairs, with four active particle-clock levels. The
restart row covers just the second step of the 32³ run. The two
full 32³ jobs differ in rank count. At 16³ four of the eight
ranks have no gas.

| Grid | Ranks | Driver (s) | Source steps (s) | Save (s) | Driver sent (MB) | Peak per rank (MB) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 16³ | 8 | 3.308 | 1.462 | 1.034 | 97.31 | 36.26 |
| 32³ | 4 | 22.246 | 14.027 | 1.288 | 500.50 | 130.88 |
| 32³ | 8 | 13.401 | 7.308 | 2.138 | 684.95 | 88.29 |
| 32³ | 4 → 8 | 7.588 | 1.935 | 1.661 | 456.18 | 89.56 |

Each time is the maximum across ranks for an inclusive phase.
The restart spent another 1.283 s loading its checkpoint inside
the reported driver time. The 32³ driver time ratio was 1.66 and
the source step ratio 1.92. Saving took longer with eight ranks.
The slowest driver time divided by the rank mean was 1.004 with
four ranks and 1.003 with eight. Waiting at collectives can mask
work imbalance in this ratio. Sent payload sums outgoing words at
eight bytes each. Peak memory is the maximum recorded Linux VmHWM.
These single observations cannot establish repeatable scaling.

## Use the profile

Use any of the [profile switches](../../../../../docs/galaxy/COSMIC_MPI.md#profile-a-run)
and collect standard output from all ranks into one file. From
the root of the repository, run

```sh
python3 -B scripts/cosmic_profile.py driver.log > profile.json
```

The driver makes one startup vote on the profile option before
touching source files, including on an unprofiled run. This avoids
stranding ranks if flags disagree. A profiled run calls
`MPI_Comm_split_type` with `MPI_COMM_TYPE_SHARED` after the
timed driver. For each rank, `MPI_DOMAIN` records world rank,
world size, minimum world rank in its shared-memory group, local
rank and local size. The key is world rank. Multiple groups can
have different sizes and interleaved world ranks. A group
identifies processes which MPI says can share memory. It does
not independently identify a physical host. Pair a cluster
measurement with the scheduler's node allocation.

The [reader](../../../../../scripts/cosmic_profile.py) requires a
complete world and every reported phase on every rank, checks the
group partition and driver word balance, and records the maximum
elapsed and peer-call times. It reports an unavailable peak if a
rank is missing VmHWM. No host names enter these records.

## Replay

The [five reader controls](controls.json) include uneven, interleaved
layouts and malformed records. An additional [two-rank test](evidence/mixed.json)
supplied different profile modes and verified collective refusal.
Then the [four physical jobs](evidence/runs.json) followed the
[protocol](PROTOCOL.md). The release solver was built at
`e20133afc`. The reader is from `3daf2d2fa`. Replay from this
directory with Python 3.12.

```sh
python3 -B check.py | cmp - results.json
```

The [full profiles](results.json) include the relative elapsed
times and payloads per phase. The [elapsed columns](evidence/wall.json)
are the only differences in the compressed output payloads.
