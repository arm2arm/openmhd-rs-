# C03 turnaround and solver performance

## Where the time went on 12 December 2026

The [execution sample](../tests/reference/m2_c03_recovery/execution-sample.json)
covers four releases through staging and eight completed REANA accuracy
cases. Independent workflows overlap. The table shows elapsed minutes from
the first submission in a group to its last downloaded result. Each build
includes formatting, Clippy, release compilation and focused tests.
Staging includes 24 independent cases. The final column measures only
the four 32-step probes.

| Release | Build | Workspace tests | Staging | Timing probes |
| --- | ---: | ---: | ---: | ---: |
| Resolved | 5.1 | 8.8 | 51.1 | 3.9 |
| Guide | 9.4 | 10.4 | 51.7 | 4.1 |
| Slip | 5.8 | 8.0 | 43.5 | 5.4 |
| Centered | 8.5 | 8.6 | 46.8 | 5.1 |

The eight 64³ workflows totaled 24.61 job-hours from submission through
the first independent endpoint review. Of those, 24.40 hours (99.15%)
were in the native initialization and evolution processes. Including
the inline segment checks brings the share to 99.33%. The local
collection timestamps include polling and can only bound the time spent
in the queue. The maximum combined time outside initialization and
evolution before terminal status was just over 38 seconds. Download took at most 12 seconds and endpoint review at
most 43 seconds in this sample. The later combined review is separate.

The three completed vortices took 200.5, 381.4 and 520.8 minutes for
initialization and evolution. A regular periodic 64³ cube has 786,432
unique faces. Two rate evaluations per accepted Heun step over 6,145
steps visit 9,665,249,280 faces, plus initialization and restart work.
Each step also requires two screened corrections. The frozen cap and
both physical stages must be retained for acceptance.

## Worker variability

The first 512-step rigid vortex blocks used the same executable and
library on each pair of workers. Checkpoint SHA-256 matched within both
pairs. These are elapsed times on the specified layouts. The node,
thread count and concurrent load differ, so they cannot isolate a CPU
architecture or thread-scaling effect.

| Method | REANA, 8 threads | Newton, 32 threads | Quicker layout |
| --- | ---: | ---: | --- |
| Slip | 46.24 min | 21.67 min | Newton by 2.13× |
| Centered | 19.23 min | 22.20 min | REANA by 1.15× |

One short timing prefix includes startup. Forecast the remaining time
from completed blocks and the most recent block rate, with explicit
uncertainty when placement changes. Keep the 512-step restart chain and
the existing failure stops. The accepted comparison still uses all 28
REANA rows on the same release.

## Changes in development order

1. **Screen changes where they matter.** After build, compatibility and
   restart checks, run the two rigid 32³ shocks together for the new
   drift trial. Track the twelve CT128 field differences, spectrum,
   pressure, budgets and divergence. The 32³ comparison is diagnostic.
   It cannot qualify a 64³ solution. The guide, slip and centered
   profiles produced identical staging trajectories apart from the
   schema label. Their shared 24-row staging set includes no rigid
   shock endpoint. Repeating it alone cannot decide between these methods.
2. **Measure before choosing a worker.** Use Newton for early diagnostic
   feedback, keep independent cases concurrent and avoid another full
   duplicate on Newton when the registered REANA trajectory is quicker.
   Do not restart healthy jobs to chase a short timing fluctuation.
3. **Profile the actual steps.** The opt-in `OPENMHD_C03_STEP_TIMINGS`
   output writes one CSV row per accepted step. Rate evaluations and
   projections are parts of the Heun time. Subtract them before adding
   the remaining work. [The timing worker](../benchmarks/m2/c03/recovery/time_steps.py)
   compares native outputs against an archived 32-step vortex prefix,
   then verifies that enabling timing leaves the restart unchanged on
   the same executable. [The reader](../benchmarks/m2/c03/recovery/time_summary.py)
   separates the first step, which constructs reusable sweeps.
4. **Do not wait for the wrong gate.** Independent tests, receipts and
   performance analysis can overlap a long run. Promote one promising
   numerical method through the entire matrix. Individual timesteps,
   distributed coupled 3D evolution and gravity retain their own
   validation requirements in the [roadmap](ROADMAP.md).
