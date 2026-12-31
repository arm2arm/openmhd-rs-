# Replay the startup comparison

The [protocol](PROTOCOL.md) was fixed at `42bc6b67e`. The [test
driver](../../../../../../crates/galaxy-sim/src/magnetic/carried/heat/tests/core.rs)
and [transport observer](../../../../../../crates/galaxy-sim/src/magnetic/carried/heat/frozen/split.rs)
use source `0dad69ee3`. The Linux release executable has SHA-256
`0515032dad96235058ba750cd0c686146296ef6c9f14c1a3cdba38e89d43df9a`.

The [site extension](LOCATION.md) was fixed at `b48e063ab` before
the two additional three-resolution series. Source `84291a0ed`
has executable SHA-256
`c9b1ca0712deb1f2dd28c3b8427d963761a68572e857938136e4683630e0ec82`.
The original fifteen profiles and the first controls retain their
own source. The two releases must agree exactly on the reported
jump, smooth damped replay and restart digests.

## Read or reduce the evidence

Use Python 3 from the repository root. Only the last command needs
Matplotlib (3.9.4 on the reporting host).

```sh
d=benchmarks/galaxy/stellar-winds/magnetic/shock/core
python3 -B "$d/trial.py" receipts
python3 -B "$d/location.py" receipts
python3 -B "$d/compare.py" --csv results/core-report
python3 -B "$d/plot.py" results/core-report
```

[trial.py](trial.py) decodes all [packets](rows/), checks the
workflow and script identity, release executable and output digests
and requires a single named test per workflow. Only the registered
guard can produce an expected incomplete result. A stop remains
ineligible. Read the larger packets with `xz -dc`.

[compare.py](compare.py) also rechecks the [rotating baselines](../precision/README.md)
before applying the diagnostic screen. A failed screen appears as
`FAIL` in the output. It does not prevent inspecting or plotting the
measurements. Invalid receipts, open numerical budgets and mismatched
paired trajectories stop the reduction.

* `moments.csv` contains the [guarded region measures](../precision/REPRODUCE.md#fields-and-checks).
  All relative errors are fractions. Multiply a value by 100 for
  percent and a difference by 100 for percentage points.
* `cells.csv` contains the final core centroids in units of h,
  volumes, F − 1 and relative density errors. `spatial.csv` gives
  the volume and absolute error fractions in |x| < h and weighted
  covariance and Pearson correlation of the two error fields over
  the full core. These quantities share a density factor.
* `steps.csv` contains frozen substep diagnostics per case and
  checkpoint. For each variable the columns are the signed mean,
  mean absolute cell value and RMS with starting volume weights.
  `curl`, `exchange`, `volume` and `damping` add to `delta` in
  each cell before taking moments. `density` is the sum of exchange
  and volume. `passive` is the change in the passive label, `tracer`
  includes the two half sources and `stretch` is their difference,
  including the effect of advecting the first source. `residual`
  subtracts the sourced tracer change from ΔF.
  `before` and `after` are F − 1. The signed means of `growth` and
  `damp_effect` describe the changes in |F − 1| across transport
  and relative to the replay without the potential increment.
  `k0`, `k1` and `k2` give relative entropy-proxy errors before
  transport, after transport and after the closing force and heat.
  `k_transport` and `k_close` are their successive differences.

## Raw records

The ordinary `STATE` and `REGION` records have the same ordering
and normalization as in the [preceding study](../precision/REPRODUCE.md#fields-and-checks).
`START` replaces its return label by the motion case name. `INPUT`,
`SWITCH` and `FINAL` give time, step count and both SHA-256 restart
digests. The first is before choosing motion, the second is just
before the possible change. `PRIOR` gives the preceding time and
nominal switch time. `BIN` gives cell index, x/h, V, ρ, p and Bz.

For each `FREEZE`, the target, preceding time, actual time, step
count and restart digests precede the `STEP` record with time, dt,
sample count and common positive tracer offset. `OPEN` measures
absolute opening work. `DRIFT` and `PASSIVE` give tracer budget
residuals per total mass. `SOURCE` records total mass, initial
tracer mass, first half source, seeded mass, transported mass,
last half source and final mass. Each `CELL` records index, old
volume, F₀, F₁, transported sourced label less offset before the
last half source and both stretching rates. The corresponding
`PART` gives index, both masses, final volume, b₀, b*, b₁, passive
label including offset and both transport endpoint entropy proxies.
`PAID` gives index and entropy proxy after closure. `REPLAY` gives
the ordinary and observed gas and field digests in that order.
The passive label uses the unused entropy slot with the gas entropy
switch off, and is read **before** the heat payment. Both diagnostic
labels are cleared before continuing.

## Rebuild and stage

Build at `0dad69ee3` with the [Linux musl recipe](../REPRODUCE.md#rebuild-and-prepare-independent-workflows)
through the creation of `results/shock-solver`. Use the staging
script from the current checkout. A rebuild may have a different
digest. Use one executable for all cases and keep its actual digest.

```sh
d=benchmarks/galaxy/stellar-winds/magnetic/shock/core
python3 -B "$d/trial.py" controls results/shock-solver results/core-controls
python3 -B "$d/trial.py" profiles results/shock-solver results/core-profiles
```

Submit the five controls concurrently, each in its own REANA
workflow. Only after they pass, submit the fifteen profiles the
same way. Request four CPUs, four Rayon threads, one test, BLAS
and OpenMP thread and 4 GiB per workflow. Use fresh run names and
disable caching. Retain the progress file and receipt for every run.


Rebuild in the same way at `84291a0ed` for the extension, saving
its executable separately. Use the same resources and prerequisites
for the six controls, including the new site check, then the six
profiles. Each case still has its own independent workflow.

```sh
python3 -B "$d/location.py" controls results/site-solver results/site-controls
python3 -B "$d/location.py" profiles results/site-solver results/site-profiles
```

All 96 staged files matched their submitted versions byte for byte.
The initial transfer for `om26-msl-84291a0e-outer-96.1` failed before
execution. Both missing input files were uploaded to that same
unstarted workflow and downloaded for a byte comparison before
starting it with caching disabled.
