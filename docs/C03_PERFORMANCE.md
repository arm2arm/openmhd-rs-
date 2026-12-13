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

## First optimization on REANA

The [eight-thread comparison](../tests/reference/m2_c03_recovery/a59ac1cff9/paired.json)
runs the same centered 64³ inputs using the timing build at `444130898a`
and a build with an exact common-velocity check at `a59ac1cff9`. Each
case gets its own worker. Run the two executables in A, B, B, A order
on that worker. For each of the four invocations measure 16 accepted
steps and exclude the first from the mean. Every run reproduced all
32 native stages byte for byte against the existing REANA reference.
The repeated checkpoints were identical within each build. The restart
header includes executable identity, so separate builds have their own
checkpoint hashes. [Worker](../benchmarks/m2/c03/recovery/compare_speed.py)
and [receipt reader](../benchmarks/m2/c03/recovery/speed_summary.py).

| Case | Original seconds per step | Optimized seconds per step | Reduction |
| --- | ---: | ---: | ---: |
| Fixed blast | 3.371 | 3.171 | 5.9% |
| Rigid blast | 2.630 | 1.986 | 24.5% |
| Fixed vortex | 1.887 | 1.822 | 3.4% |
| Rigid vortex | 3.170 | 3.021 | 4.7% |

The rigid blast's baseline repeats varied from 3.165 to 2.094 seconds.
Do not budget a 24.5% improvement. The two vortex pairs both showed
smaller gains, with both optimized runs faster than either baseline
run on the respective worker. These are short measurements only.

For the rigid vortex, the two calls that reconstruct the spatial rates
took 2.287 of 3.170 seconds before the change. With six incident faces
and three unique faces per cell, the original code issued 18 generator
velocity map lookups per cell per stage. Two stages at 64³ used
9,437,184 lookups per step. The new path checks the full ordered owner
list and bitwise-equal finite velocities once per stage. A uniform
generator velocity gives the same face mean everywhere and an infinite
relative-speed step bound. Other cases still take the original route.
The measured time for the two rate evaluations fell to 2.150 seconds.
The [optimized workspace checks](../tests/reference/m2_c03_recovery/a59ac1cff9/builds.json)
passed formatting, strict Clippy and 826 tests with the opt-level 1 test
profile. The ten large ignored cases are excluded from that count.

## Thread-count comparison

[Three independent 32-step REANA workflows](../tests/reference/m2_c03_recovery/step-summary.json)
ran the centered rigid vortex on the same timed executable. Each worker
first ran the untimed path. All six native outputs matched the same
reference after accounting for the thread-count token. All six restart
hashes matched within this executable. The means and phase shares below
use steps 2 through 32.

| Threads | Seconds per step | Rate evaluations | Screened corrections | Remaining Heun work | Geometry | Driver and cleanup |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | 11.473 | 69.1% | 7.6% | 22.5% | 0.4% | 0.4% |
| 8 | 9.228 | 65.2% | 13.1% | 20.2% | 0.7% | 0.8% |
| 16 | 9.580 | 62.2% | 17.0% | 19.3% | 0.7% | 0.7% |

Keep eight threads for the registered cases. The 16-thread sample was
slightly slower and used twice the requested cores. Different workers
had different throughput. The same 8-thread input averaged 3.170 s in
the paired experiment above. A single cross-worker comparison cannot
identify a best thread count. Hold placement fixed when measuring a
code change. For these stationary charts the mesh is reused and its
preparation took less than 1%. Start with the spatial rate evaluations.

## Combining the two optimizations

The second change defers the gas-slope calculation until a Cartesian
face actually needs a limited linear reconstruction. This avoids
forming and retaining the two full buffers of raw and limited gas
gradients when all the faces use high-order traces. A fallback can
compute a slope more than once for the same cell. The benefit therefore
depends on how often a face needs limiting. The general smooth limiter
still has access to neighbouring slopes. A regression checks identical
floating-point results on a jittered mesh with and without a face mask.

The [paired measurements on both changes](../tests/reference/m2_c03_recovery/bdeda42e1f/paired.json)
compare the timed baseline at `444130898a` with `bdeda42e1f`. Each
pair used the centered profile for 16 steps in each run, with two runs
of each executable on one eight-thread REANA worker. The 30 timed steps
per executable exclude the first step of each run. All four comparisons
match the same native reference for all 32 stages. Negative changes in
the final column indicate less time per step.

| 64³ case | Baseline seconds | Both changes, seconds | Time change |
| --- | ---: | ---: | ---: |
| Fixed blast | 2.549 | 2.312 | −9.3% |
| Rigid blast | 2.603 | 2.477 | −4.9% |
| Fixed vortex | 6.424 | 7.175 | +11.7% |
| Rigid vortex | 8.189 | 5.986 | −26.9% |

Treat the fixed-vortex slowdown as a measured result. Both updated
runs took longer than either baseline run. Rate evaluations rose from
3.949 to 4.385 seconds and the two screened corrections together rose
from 0.777 to 0.981 seconds, although the projection code was unchanged.
For the rigid vortex, the two baseline means differed by 2.266 seconds.
These observations do not support extrapolating either extreme to a
full trajectory.

### Isolating the slope change

A [second set of four pairs](../tests/reference/m2_c03_recovery/bdeda42e1f/marginal.json)
held the velocity optimization fixed and compared `a59ac1cff9` with
`bdeda42e1f`. The two builds reproduced the same native stage prefixes
as the first comparisons. The fixed vortex averaged 9.039 seconds
before and 6.873 seconds after. Its two baseline observations were
7.310 and 10.768 seconds. The rigid vortex averaged 2.061 and 1.757
seconds, with overlapping observations. All four means fell in this
experiment. The large spread within worker pairs and the different
direction on the fixed vortex in the combined experiment make a general
speedup estimate unreliable.

![Elapsed time per step for each pair with separate runs visible](images/c03_recovery_20261212/runtime.png)

Recreate this figure from the three archived comparisons with
`python3 benchmarks/m2/c03/recovery/plot_runtime.py docs/images/c03_recovery_20261212/runtime.png`.
Each column uses four independent workflows. Compute each percentage
within its own pair. The timings do not add across columns. The
absolute times show the effect of worker variability even on one input.

For turnaround, use an early rigid-rest screen on both fixtures before
scheduling another candidate for the full matrix. On `bdeda42e1f` the
32³ rigid blast and vortex evolution took 123 and 741 seconds on two
REANA workers. Their [complete native outputs](../tests/reference/m2_c03_recovery/bdeda42e1f/parity.json)
matched the original Drift build. The 64³ validation keeps its
original cap and accuracy requirements.
