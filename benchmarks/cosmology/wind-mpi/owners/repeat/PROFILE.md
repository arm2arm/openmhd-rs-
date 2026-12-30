# Gravity and local gas work take most of the source time

**30 December 2026 UTC.** Across the six direct [32³ runs](../README.md),
the rank that took longest in the two source steps spent **92.65% to
99.42%** of that time in the local cell solves and the gravity update
after mass exchange. Pairing winds used less than 0.3% on that rank
in every run. This read-only analysis uses the same archived REANA
measurements and leaves all limits unchanged.

## Three trials per layout

Each time in the table is the median of three rank maxima for that
phase. The maximum may come from a different rank or trial in each row.
The driver includes initialization and file output. The source step
excludes the orbit, gas dynamics and checkpoint. The three saves are
the total time in the checkpoint writer. The peak is the highest Linux
process VmHWM on any rank, including initialization, then the median
across runs. MB are decimal.

| Per run | Four ranks | Eight ranks |
|---|---:|---:|
| Entire profiled driver | 27.957 s | 16.715 s |
| Orbit and gas | 6.191 s | 3.463 s |
| Source step | 18.168 s | 9.679 s |
| Local cell solves | 8.626 s | 4.609 s |
| Routing stellar births | 0.235 s | 0.450 s |
| Wind pairs | 0.0196 s | 0.0231 s |
| Black hole transfer | 0.00153 s | 0.00084 s |
| Gravity refresh | 9.566 s | 5.027 s |
| Three checkpoint saves | 1.185 s | 1.820 s |
| Peak memory per process | 131.04 MB | 89.76 MB |
| Source time in peer calls, pooled over ranks | 2.86% | 7.99% |

These medians give a factor of **1.67** for the driver and **1.88** for
the source steps. Checkpoint time increased. The unchanged rank layouts
repeated all their phase payloads. Of 207.47 MB sent in the four-rank
source phase, 189.90 MB (91.53%) came from refreshing gravity. On eight
ranks the refresh sent 250.84 MB of 295.23 MB (84.96%).

## Where ranks catch up

The spread in summed cell-solve duration across ranks was 222 ms at
four ranks and 448 ms at eight, taking the median of the three run
spreads. Add each rank's own birth-routing time to its cell time before
taking the spread, and these numbers fall to 0.37 and 0.55 ms. Ranks
finishing cells early spend longer in birth routing. The profile does
not isolate idle time within the MPI calls.

| Layout and trial | Slowest source rank | Cell solves plus gravity on that rank | Gravity time in peer calls per rank | All source time in peer calls |
|---|---:|---:|---:|---:|
| 4, original | 1 | 99.42% | 0.372 s | 2.38% |
| 4, second | 2 | 98.81% | 0.390 s | 2.86% |
| 4, third | 2 | 96.14% | 2.280 s | 14.13% |
| 8, original | 6 | 96.22% | 0.414 s | 6.89% |
| 8, second | 7 | 95.52% | 0.445 s | 7.99% |
| 8, third | 5 | 92.65% | 5.539 s | 37.92% |

In the slowest eight-rank trial the gravity refresh took 11.34 s on
the slowest source rank, compared with about 5.03 s in each of the
other two trials. Time in peer calls includes waiting for other ranks
and local work inside those calls. The jobs could share hardware.
These counters cannot attribute a delay to the network. A useful next
measurement would separate the local gravity walk, halo exchange and
collective wait times across nodes while keeping the same physics.

## Reproduce the reduction

From the repository root with Python 3.12, read the six existing
measurements, including all checks in [the restart analysis](check.py).

```sh
d=benchmarks/cosmology/wind-mpi/owners/repeat
python3 -B "$d/profile_ranks.py" | diff -u "$d/rank_profile.json" -
```

The [reader](profile_ranks.py) first authenticates the
[direct](../evidence/large.json) and [repeat](evidence/runs.json)
records against the parent reduction. It checks all rank IDs, peak
samples, phase counts, elapsed-time bounds and global remote word
balances. Remote payload counts eight bytes per word, excluding local
copies and reduction inputs. For each phase the pooled fraction divides
summed peer time by summed elapsed rank time. The gravity time per rank
is the mean peer time for that phase. The [result](rank_profile.json)
retains each workflow name and the full source breakdown on the slowest
source rank.

Only the five sequential children in
[`form_stars`](../../../../../crates/galaxy-sim/src/cosmic/stars.rs)
enter this breakdown, each on the same rank as the parent. Subtract
their elapsed times from the parent for the residual. Timers inside
a child already contribute to its duration. See the
[peer counter definitions](../../../../../crates/mhd-parallel/src/peers/profile.rs).
