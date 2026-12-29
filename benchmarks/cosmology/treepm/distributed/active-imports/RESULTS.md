# Active-bin imports on in-process ranks

All three [registered tests](PROTOCOL.md) passed on REANA at
`5a51c6c803`. The [receipts](rows/provenance.json) include the
executable and each stdout digest. The paired trajectories produced
the same physical values per ID, clock populations and pair kick
counts with both import policies.

These are sums of imported particle rows between synchronization
points. Step 1 uses a shared clock, so it has no interior exchanges
on any layout. The single-rank calculation imported nothing. Full
endpoint counts matched on each step.

| Ranks | Step | All nearby | Active pairs | Reduction |
| ---: | ---: | ---: | ---: | ---: |
| 3 | 0 | 35,538 | 31,180 | 12.26% |
| 3 | 2 | 36,997 | 36,906 | 0.25% |
| 8 | 0 | 117,697 | 96,547 | 17.97% |
| 8 | 2 | 119,221 | 117,923 | 1.09% |

On the four-rank rectangle with physical bins 7 and 8, the measured
counts were 48,960 and 44,864 as predicted. A single occupied bin
kept all 576 interior rows on both paths. Both restores from two to
four ranks passed. Disagreement across ranks was rejected and the
next collective succeeded.

Use `python3 -B check.py rows` in this directory to recompute the
table and verify the reports. The saving varies with the clock
distribution. It covers only the remote particle payload in these
in-memory tests. Ownership migration, the shared tree directory,
FFT traffic and MPI execution time remain unmeasured for this option.
The default method remains unchanged.
