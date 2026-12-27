# Does the 16³ heat discrepancy persist on finer clocks?

Registered on 27 December 2026 UTC after the [16³ limited-linear
clock failure](refinement/README.md). Preserve its verdict. This
short experiment changes only the time subdivision on that grid.
It never advances beyond the original endpoint and does not qualify
any new physical regime.

## Fixed inputs

Keep the [registered 16³ experiments](REFINEMENT.md), both flux
policies, the scaled exchange, paired kicks, physical constants,
initial conditions, fixed mesh and all earlier limits. The gas and
particle clocks remain synchronized. In each fresh run reach
a = 0.25 × 2.5^(1/192) in J log intervals. The clock C is the
corresponding count for the original reference expansion. No restart
or checkpoint output.

| C | J | Purpose |
| ---: | ---: | --- |
| 1536 | 8 | Repeat the previous finest interval |
| 3072 | 16 | Halve Δ ln a |
| 6144 | 32 | Halve it again |
| 12288 | 64 | Final clock |

Repeat the locked Linux build with the same capacity feature, release
profile, code generation, formatting and strict Clippy. Require the
14 original Rust checks, the new
`infall::viscosity::common::tests::tail_clock_rejects_partial_or_resumed_runs`,
the 15 Python checks (common, refinement and portable), and every
method in `test_time_tail.py` before releasing the eight cases.
Require accounting, physical checks and all original verdicts when
replaying the previous archive with the portable option, including
the failed linear clock test. Each independent test or trajectory
gets one concurrent REANA workflow, single-threaded BLAS and OpenMP,
four CPUs and 10 GiB for Rust, one CPU and 1 GiB for Python. Use
four Rayon threads and the same binary for every trajectory.

```sh
./sheet-force --infall --threads 4 --paired-impulse --common-viscosity scaled exchange.visc 16 "$C" 0.0625 --stop-at-step "$J"
```

As before, insert `--limited-linear` before `--paired-impulse` for the
second reconstruction. Retain the stdout CSV and transfer file under
`tail/POLICY-scaled-16-C.csv` and `.visc`. Keep all failures.

## Decisions

Require both streams for the two J = 8 repeats to match the
[earlier files](refinement/) byte for byte. Repeat every budget and
physical check, including the independent initial integrals, heat
certificate and closing kick. Verify the fractional power with the
[portable bracketing method](refinement/README.md#reproduction-and-arithmetic).
On each method separately require three strictly decreasing absolute
changes of H, where H is the total heat dissipated by the exchange
divided by initial thermal energy. Use only J = 8, 16, 32, 64 for
this new decision. Do not select another interval after measurement.

Recover each plane's accumulated heat, deficit and excess from the
pre- and post-exchange states and verified bounds for both ladders.
Require agreement with trajectory totals within 10⁻¹⁴ absolute in
code units. Report the number of deficient steps per plane and the
largest signed contributions to each adjacent heat change. These
diagnostics identify spatial contributions to a cancellation. A
decrease of the global differences alone does not demonstrate a
shock solution or determine a temporal order.

## Driver correction before the second submission

At `e71b16482c` the 35 controls passed, as did the processes for the
two eight- and two sixteen-step cases. The other four jobs stopped
before their first step with `unsupported coupled controls`. The
general parser rejected any reference count above 4096 before
consulting the trial's registered stop. Retain all eight records.
They do not form a complete numerical comparison.

For the corrected submission, keep the numerical method and all
criteria unchanged. The two higher denominators are available only
for this 16³ common-epoch trial. Recheck all earlier controls and
add the ordinary full-history limit test and both high-denominator
execution checks in the coupled driver. Verify rejection of a wrong
stop, full rule, checkpoint request and restart. Require all preflight
jobs to pass and rerun all eight cases on a single new build. Require
the four previously completed histories to match in **both** streams
byte for byte. Preserve the earlier launch failures separately.
