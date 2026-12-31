# Running the validation studies on REANA

<a id="current-execution-policy-2026-11-11"></a>

## Current execution policy, 2026-12-30

The laptop handles edits, source selection, small uploads, submission,
monitoring and inspection of small results. Send compilation, Clippy,
tests, simulations, large comparisons, compression, rendering and movie
encoding to REANA. Keep large files in the workflow when possible and
retrieve the small audit record first. On a submission timeout, look up
the recorded workflow before retrying. On failure, diagnose the remote
job. Do not move heavy work back to the laptop.

The owner requests **one REANA workflow per independent test case**, with all
ready workflows submitted concurrently. Treat aggregate CPU time and resources
as unconstrained for scheduling. This supersedes the historical shared
24-core/64-GB limit and the fixed internal worker pool used by earlier campaigns.
Specify CPU threads and memory for each job and record the resources actually
available; cluster scheduling can still delay execution. Use measured thread
scaling for each case and avoid oversubscribing internally threaded libraries.

Required build/preflight checks still precede dependent numerical runs. A
verified immutable binary can be reused with its source and binary hashes.
Within a ready phase, base/boost cases, resolutions and independent benchmark
families may execute concurrently. Reduce each completed pair or convergence
ladder as soon as its inputs are available. A verified required failure must
stop escalation and cancel unnecessary remaining validation workflows while
preserving their completed and partial evidence.

This is the policy for future submissions. The historical `m1-campaign` wrapper
still batches cases inside a single workflow and must not be reused for a new
full campaign unchanged. The new per-case runner below passes its REANA
preflight and six real case workflows; see the [execution evidence](../tests/reference/m1_pressure_campaign/fanout_execution/README.md).
Its `jobs=24` argument does not create 24 REANA workflows. All intentionally
launched tests and evolutions run on REANA. The earlier allowance for
local reductions and plotting has been narrowed to small inspections.
No acceptance threshold changes.

The pressure-reuse campaign is stopped after two verified standing-wave
convergence failures. See the [current handoff](CODEX_HANDOFF.md#stopped-pressure-campaign-and-execution-policy-2026-11-11).
The dated sections below describe historical campaigns and resource limits.

### Linux builds on REANA

The [first verified builds](../tests/reference/reana_linux/20261230/README.md)
compiled 115 workspace test programs and the MPI cosmology example.
All 13 packaging and download tests passed in separate workflows.

[Stage a build](../scripts/prepare_linux_build.py) from a commit with
Python 3.11 or newer. This command reads tracked Rust inputs and copies
the original crates from the Cargo registry cache after checking their
lockfile digests. It needs no local compiler. It excludes Git history,
personal configuration, credentials and benchmark archives. The staging
directory must be new. A missing registry file fails preparation.

```sh
rev=$(git rev-parse --short=9 HEAD)
dest=results/linux-build/$rev
python3 -B scripts/prepare_linux_build.py "$dest/root"
python3 -B scripts/prepare_linux_build.py "$dest/mpi" --mpi --example cosmic-box-mpi
for target in root mpi
do
  (
    cd "$dest/$target" || exit 1
    name=om-linux-$rev-$target
    printf '%s\n' "$name" > intent
    reana-client run -w "$name" -o CACHE=off
  ) &
done
wait
```

Use fresh names for any further builds. For a root workspace example
use `--package mhd-vector-pot --example inclined-tube`.
The two submitted jobs are independent. If the
client disconnects, check `reana-client status -w NAME --json` for the
exact run number before deciding what remains to upload.

The [Linux worker](../reana/compile_linux.py) verifies the staged archive
digests, installs pinned Rust and materializes the locked Cargo registry
offline. The MPI job also installs MPICH 5.0.3 and libclang. Each job
requests four CPUs and 16 GiB and records the worker's actual CPU and
memory limits. Each runs formatting and Clippy. The default then compiles
the workspace tests with `--no-run`. A named example builds in release
mode and records the executable SHA-256. Neither step runs simulations.

Download `build.json` for the specific completed workflow. Check
`status`, the input checksum printed at staging, revision, commands and
return codes. For a release job compare the downloaded `solver` digest
with `solver_sha256` before using it. Preserve the matching MPI runtime
and executable for restarts. Apply the study's preflight conditions
before submitting individual test cases. The build alone cannot qualify
the physics.

### Independent case runner

`scripts/reana_cases.py` prepares immutable case packages, submits them as
separate workflows and checks completed results incrementally. It calls the
same wave/physics execution and measurement functions as the historical
drivers; no numerical method or acceptance threshold changes. Each workflow
uses the pinned environment image and a checksum-verified Linux executable
from the matching `m1-fanout-preflight` source snapshot. It does not install
Rust or build again. The preflight requires format, strict Clippy, debug and
release Rust tests, Python tests and M0/reference checks before exporting its
binary. Failed, partial, mismatched or modified preflight artifacts block case
preparation.

The explicit case specification records configuration, thread count, memory,
timeout and projection options. Generated YAML declares per-job CPU request
and limit equal to the thread count, plus the memory limit. Actual visible
CPUs and cgroup limits are recorded separately; a declaration alone is not
proof of a resource reservation. See the [REANA resource API](https://reana-job-controller.readthedocs.io/en/latest/_static/api.html).
The eight simultaneous upload clients limit local API traffic, not the number
of workflows allowed to run on REANA. An uncertain submission is never
automatically retried as a new workflow.

Prepare a frozen source directory with
`prepare_reana.py --minimal --compact-history --output <fresh-directory>`.
The compact Git bundle is a private one-commit export of those exact files,
not the development history. `snapshot.json` retains the actual
`source_revision`, original dirty status and every source hash; `revision`
identifies only the export fixture. This avoids uploading historical benchmark
archives through the Git bundle. Then submit its
preflight with `reana-client run -w <fresh-name> -p study=m1-fanout-preflight
-p jobs=1`. Download `outputs/{preflight,execution,runtime}.json`,
`outputs/artifacts.sha256.json` and `outputs/vector-potential`. Then:

```sh
python3 scripts/reana_cases.py prepare --directory results/fanout \
  --snapshot results/frozen-source --preflight results/preflight/outputs \
  --cases benchmarks/m1/reana-fanout-smoke.json --prefix openmhd-fanout
python3 scripts/reana_cases.py submit --directory results/fanout
python3 scripts/reana_cases.py watch --directory results/fanout
```

`--client` accepts a CLI command/adapter; keep tokens out of command arguments,
source packages and case inputs. The monitor downloads terminal run records
and final snapshots, verifies hashes/configuration/source provenance, evaluates
available pairs/ladders and writes evidence before requesting sibling stops.
The first stop reason is retained in `first_failure.json` even if later
downloads fail.
Missing observations remain observation errors, not failed physical gates.
Remote execution failures are labelled separately. `check` performs one poll;
`watch` repeats every 30 seconds; `--observe-only` disables cancellation.

**The monitor must remain running on an available client host for automatic
cancellation.** It is not a REANA service or an always-on remote controller;
sleeping/stopping its host suspends checks. Resume it using the same plan.
Never leave a long campaign assuming it is supervised unless this condition
is satisfied. Completed/partial raw files remain in each workflow workspace.
The bundled six-case packet validates orchestration, not the failed full M1
standing-wave convergence gates.

The real stop-path control also passes: an intentional .001-second timeout
causes the monitor to stop its running sibling after 54 seconds, before the
sibling's 90-second cap. See the execution archive for the expected failure,
preserved first report and authoritative stopped status. This is an execution
layer; it does not automatically enforce the entire M1 phase sequence. Check
the required bounded/mean/calibration evidence before preparing a full phase.

### Fan-out campaign for one explicit configuration (2026-11-13)

The registered campaign phases can now run without the monolithic wrapper.
From one frozen source:

1. `-p study=m1-fanout-preflight -p jobs=1` builds, checks and exports the
   binary.
2. `-p study=m1-limiter-bounded -p jobs=3` runs the four short bounded stages
   of the issue #26 configuration (`--riemann hlld-pressure
   --potential-limiter smooth-extrema`, 120-second case caps) in one
   workflow and exports `outputs/m1-limiter-bounded/gate.json`.
3. `scripts/standing_limiter_cases.py full-medium|full-mean|full-physics|full-waves <file>`
   writes the registered 48, 24, 30 and 112 case lists with wide execution
   budgets; prepare, submit and monitor each as its own plan.
4. `scripts/fanout_campaign_verdict.py --snapshot … --preflight … --bounded …
   --medium … --mean … --physics … --waves … --output <fresh>` applies the
   unchanged checks of `run_m1_bounded.py` and `run_m1_campaign.py` and
   requires one snapshot, one binary and matching limiter metadata. It never
   reports M1 acceptance.

A submission recorded as `submission uncertain` is never resubmitted. On
2026-11-13 two of 126 submissions stopped during upload with one input file
missing and the workflow left in state `created`. Compare `reana-client ls`
with the `inputs.files` of the case's `reana.yaml`, upload only the missing
files to that same workflow, then `reana-client start` it, and note the
recovery in `submission.json`. The case verifies every input hash before it
runs, so an incomplete upload cannot produce a result.

Submit the long matrices only after the short stages, the medium stage and
the mean ladder pass. The sequence, budgets and stop rules are declared in
[M1_FULL_VALIDATION_PLAN.md](M1_FULL_VALIDATION_PLAN.md#explicit-smooth-extrema-continuation-2026-11-13-before-execution).
A monitor cancels only inside its own plan.

### Before/after performance comparison (2026-11-16)

For changes that must not change results. After `prepare_reana.py --minimal
--compact-history`, `scripts/add_reana_binary.py <submission>
baseline-vector-potential <binary>` adds a pinned binary as a checked input
(split and hashed like the source archives). Then:

- `-p study=perf-compare -p jobs=4` builds the snapshot and runs
  `scripts/run_perf_compare.py`: six short excerpts of the campaign
  configuration, each with the baseline and the new build one after the
  other, `jobs` threads per run. Every physical output must be
  byte-identical; `timing.json` is excluded and records per-phase times.
  `perf-compare-quick` runs the three shortest cases.
- The N256 baseline (15 minutes) comes from the record
  `tests/reference/perf_identity/baseline.json` when binary, arguments and
  configuration match. Timing ratios against it are labelled `recorded`.
- `iterative_projection` (no `--accelerated-projection`) is an existing
  configuration and must also be byte-identical between the binaries. The
  other variants are measurements of the new build only.
- Outputs: `outputs/perf-compare/report.json` and
  `outputs/perf-compare-records.tar.gz`. Reduce them with
  `tests/reference/perf_identity/summarise.py`.

Timings are single observations on a shared node. Run the `m1-fanout-preflight`
study on the same snapshot for the tests.

## Resumed acceptance campaign, 2026-11-09

The owner now requests continuing until M0/M1 gates pass, using REANA for
tests and long runs. This supersedes the execution hold below for **new**
validation jobs; old stopped workflows and their partial results stay intact.
The `m1-bounded` study runs format, strict Clippy, Rust/Python tests and M0
checks, then the combined screened-candidate gate with its medium wave/loop
stage. Short stages use three serial workers and 30-second case limits;
the medium stage uses `jobs` workers (at most 24), with a 600-second case
limit. The 64G workflow memory limit remains. It exports the gate and all
raw evidence, including failures, and never claims full M1 acceptance.
Full-matrix escalation requires the medium gate and calibration in
[the registered plan](M1_FULL_VALIDATION_PLAN.md).

The `m1-campaign` study reruns checks and preflight on its own frozen source,
measures the candidate's nonuniform mean-field ladder and N128 resource
calibration, and conditionally executes the full 30-case physics and 112-case
wave/loop/temporal matrices. It caps concurrent serial cases at 24 and reduces
that count using the measured memory budget. Its report remains distinct
from milestone acceptance; failures stop escalation and are exported with
compact measurements. Full snapshots remain in the workflow workspace.
After the first REANA preflight hit the laptop's 30-second case limit,
the campaign uses explicit 120-second short and 1800-second medium limits.
Failed short stages block medium execution immediately. The original
30/600-second defaults remain for local use; no physical threshold changes.

The `m1-hll-campaign` study runs that same sequence with explicit
`--riemann hll` for the quadratic candidate. Candidate manifests and binary
summaries must agree on this choice; literal-paper symmetry controls retain
HLLD. This is an engineering comparator and does not alter the default.
See the [prospective declaration](M1_FULL_VALIDATION_PLAN.md#explicit-hll-continuation-2026-11-10-before-campaign-execution)
and [current workflow checkpoint](CODEX_HANDOFF.md#hll-campaign-failure-checkpoint-2026-11-10).
Its live campaign report is
`source/results/reana_m1-campaign/campaign.json`; the completed compact export
is `outputs/m1-hll-campaign/` with
`outputs/m1-hll-campaign-measurements.tar.gz`. Passing the execution sequence
does not itself close the milestone or replace its final scientific review.

## Current execution hold, 2026-11-08

The user requested stopping long studies and developing fixes with short tests.
The original and candidate replays are stopped at 28/112 and 100/184 completed
cases. Spline-full stopped at 64/112; physics stopped with 14 completed,
6 failed and 4 unfinished cases. Completed-run records, provenance, source
snapshots and logs were saved locally with checksums; raw remote workspaces
remain available. No incomplete case is a pass, and stopping does not create
a restart checkpoint. Use the [short shock development loop](M1_SHOCK_INVESTIGATION.md)
for now; do not submit another long matrix during this phase.

The first REANA integration targets the AIP Kubernetes service at
`https://reana-p4n.aip.de` (observed server version 0.9.4). It follows the
[AIP serial-workflow example](https://gitlab-p4n.aip.de/esacchi/reana-test/-/tree/drp-ori)
at revision `b3a9945f078d7a909676ba716f3ae8618686bb22`. Its approved Python
environment is pinned by image digest in [reana.yaml](../reana.yaml).

This moves execution off the development machine. Each study is a separate
Kubernetes workflow, with up to 24 independent serial simulations running
inside its study job by default. Simultaneously submitted studies can run
concurrently, subject to cluster scheduling. This is study-level scheduling;
it does not introduce MPI or one pod per case. Increasing this worker count
does not accelerate an individual serial case. The separate `threading` study
below explicitly runs one simulation with a local pool of up to 24 threads.

## First deployment evidence (2026-11-08)

`openmhd-smoke-20261108-v3.1.1` completed on Linux/x86-64 at
`2026-11-08T12:33:26Z`: format, Clippy, all 88 Rust tests, a locked release
build, 22 Python tests, both M0 checks and two N8 simulations to t=.02 passed.
All 11 output-manifest entries were downloaded and checksum-verified. The
source-snapshot SHA-256 is
`58a8f30e9f4a0ce349319d90fa62daf812d79d5acdeb1008257d6ede9f714e1e`.
The runtime used Rust 1.85.1, Python 3.11.6, NumPy 1.26.4 and Matplotlib 3.8.0.
Local evidence is retained in `results/reana_remote_20261108/smoke/`.

A separate preparation attempt encountered a TLS handshake timeout before
running numerical tests. Bounded retries and atomic downloads were then added;
the expanded 24-test Python suite passed locally and is included in the new
remote regression submission. A subsequent preparation-recovery guard adds
one further test; all 25 current Python tests pass locally.
This smoke evidence establishes remote execution, not full M1 acceptance or
completion of the long remote benchmark matrix.

`openmhd-regression-20261108-v2.1` subsequently completed at
`2026-11-08T12:54:32Z`: all 24 Python tests in its snapshot and the existing
core-flux, geometry, kinematic, coupled-planar and general vector-potential
regression scripts passed. All eight output-manifest entries verify locally.
Its source-snapshot SHA-256 is
`14c9f78bc321ab3cd87febe3aabb2104b247a835bdfa1ab219ced73178b463cf`;
evidence is under `results/reana_remote_20261108/regression/`.

`openmhd-heun-20261108.1` completed at `2026-11-08T14:03:54Z` with 24 workers
and a 64G test-job memory limit. All 92 Rust/27 Python tests and 40 bounded wave
evolutions completed; the numerical runner took 33.35 seconds after setup and
checks. All 17 exported artifacts verify locally. See the [measured time slopes,
remaining limitations and archived plot](M1_HEUN_RESULTS.md). This is a bounded
time-integrator study, not completion of the full physical matrix.

`openmhd-auxiliary-20261108.1` completed at `2026-11-08T16:12:39Z`: all
102 Rust/29 Python checks and 80 auxiliary-projection/limiter comparisons
completed, using 24 workers and a 64G memory limit. The numerical study took
53.13 seconds. All 17 exported artifact hashes and all run-file hashes verify
locally; see [results, limitations and the archive](M1_AUXILIARY_RESULTS.md).

`openmhd-threading-20261108.1` finished at `2026-11-08T16:15:05Z`, including
the full N256 t=1 demonstration in 49.1 minutes at 24 threads. Its older frozen
source passed 95 Rust/28 Python checks. See the [measured scaling, physical
checks, CFL retries and comparison limits](THREADING_RESULTS.md).

The full studies are submitted as `openmhd-original-20261108`,
`openmhd-candidate-20261108` and `openmhd-prescribed-20261108`. Consult REANA
for their current status; submission is not a claim that their scientific
gates pass. The comparator's setup used the recorded recovery helper after
a download timeout; its numerical source snapshot was preserved.

## Freeze and submit the current source

Use `reana-client` with `REANA_SERVER_URL` and `REANA_ACCESS_TOKEN` configured
locally. Keep credentials outside the repository and workflow inputs. The
client needs the token; the computation jobs do not.

```sh
python3 scripts/prepare_reana.py --minimal --output results/reana_submission
cd results/reana_submission
reana-client validate
reana-client run -w openmhd-smoke -p study=smoke -p jobs=24
reana-client status -w openmhd-smoke
reana-client logs -w openmhd-smoke
```

The packer includes the exact working source, including uncommitted changes,
a Git bundle identifying its base revision, and a SHA-256 manifest. It excludes
local `results/`, `target/`, credential-shaped files and symlinks. The bundle
retains reachable Git history; credentials must never be committed to Git.
The compressed source and Git bundle are uploaded in 1 MiB parts to avoid long
HTTP request; every part and the reassembled archive are checksum-verified.
Use a fresh output directory for every source snapshot. Submission does not
commit or push the development worktree.

For measured C02 review transfers, two separate REANA workflows verified the
same deterministic 8 MiB payload. Uploading two 4 MiB parts took 46.9 seconds
through the verified start intent. Uploading fourteen 600,000-byte parts took
72.8 seconds and included one retry. The measurement covered one upload per
layout with both clients active. It supports the larger parts for new C02
review packets under the same transfer setup. Existing staged packets keep
their original part boundaries. [Transfer receipts and exact fixture](../tests/reference/m2c_review_transfer/verification.json).


`--minimal` omits the existing `m1_completion`, `m1_heun`, `m1_auxiliary`, `m1_physics_probe`, `m1_shock_diagnosis`,
`threading_scaling` and `threading_completion` result directories under
`tests/reference/`; these are not inputs to the simulations or unit tests.
All numerical source and required independent references, including the M0
Athena shock/vortex data, are retained. The exact omission list is recorded
in `snapshot.json`. Omit this option when old study archives are needed
remotely. The original local archives are never modified.

Preparation verifies the uploaded bytes, reconstructs the Git checkout and
installs Rust 1.101.0 in the workflow workspace without root privileges.
The official release manifest and each downloaded compiler component are
SHA-256 checked. The image provides Python, NumPy and Matplotlib; their actual
versions, architecture, compiler details and cgroup limits are recorded.
Network access to `static.rust-lang.org` is needed during preparation.
Transient download failures are retried up to three times. Incomplete files
are never promoted to verified component archives.

## Execution groups

| `study` | Work performed |
| --- | --- |
| `smoke` | Format, Clippy, workspace tests, release build, all Python unit tests, M0 algebra/reference checks, two small wave/loop simulations |
| `regression` | Python unit tests and existing core-flux, geometry, kinematic, coupled-planar and general vector-potential regression studies |
| `original` | 112 original-profile physical and temporal evolutions |
| `candidate` | 184 mean-field/comparator physical/temporal evolutions |
| `prescribed` | 32 prescribed-flow loop evolutions |
| `heun` | Workspace/M0 checks, 40 bounded time/boost wave evolutions comparing signal endpoint with reevaluated Heun, plus a plot |
| `auxiliary` | Workspace/M0 checks, 80 bounded Heun evolutions comparing bin/cubic auxiliary projection with limiting on/off, plus a plot |
| `threading` | Workspace/M0 checks, sequential 1/4/12/24-thread N64/N128 comparisons, then a full N256 case at 24 threads; requires `jobs=1` |
| `spline-full` | Workspace/M0 checks, full 112-run physical/temporal wave/loop matrix for `bulk-frame-heun-spline-v1` |
| `physics` | Workspace/M0 checks, 24 general-solver shock/vortex evolutions against the unchanged M0 Athena packet; [contract](M1_PHYSICS_PLAN.md) |
| `m1-campaign` | Workspace/M0 checks, bounded/mean-field suites, N128 calibration, then conditional full physics and wave/loop/temporal matrices |
| `m1-hll-campaign` | The same acceptance sequence with explicit HLL for every quadratic-candidate run and unchanged scientific thresholds |

After the smoke workflow succeeds, submit the remaining groups from the same
frozen submission directory:

```sh
reana-client run -w openmhd-regression -p study=regression -p jobs=24
reana-client run -w openmhd-original -p study=original -p jobs=24
reana-client run -w openmhd-candidate -p study=candidate -p jobs=24
reana-client run -w openmhd-prescribed -p study=prescribed -p jobs=24
```

To prepare a runtime ahead of execution, use `start -o TARGET=prepare-source-and-rust`
after uploading the workflow inputs. Once that preparation finishes, run the
study with `restart -o FROM=run-tests -o TARGET=run-tests`, retaining the same
`study` and `jobs` parameters. This skips the fresh-workspace preparation guard
and is only appropriate before that workspace has an `outputs/execution.json`.

For new submissions, the YAML requests 64 GB (`64G`) for the test job and 8 GiB
for preparation, with 24 independent simulations by default, as authorized by
the user on 2026-11-08. Existing frozen jobs retain their four-worker/8 GiB settings.
The deployed REANA 0.9.4 serial engine does not forward CPU request/limit options;
24 is an application-level worker cap, not a Kubernetes CPU reservation. `jobs` limits the existing
runner's concurrent simulations (1–24 accepted); it is not a Kubernetes CPU
reservation. Compilation uses at most four jobs, and library thread controls
are set to one. The environment probe on 2026-11-08 observed an uncapped CPU
cgroup; resource defaults and available concurrency are deployment-specific.
Measure representative cases before predicting full-suite duration. The
longest individual laptop runs took about 2.28 hours under their recorded
concurrent workload; this is not a prediction for the cluster.

## Outputs and interpretation

The `physics` study exports its summary, runs, manifest and provenance in
`outputs/physics/`, plus compact diagnostics and 64² projected vortex values
in `outputs/physics-measurements.tar.gz`. Full cell snapshots and explicit
polygon vertices stay under `source/results/reana_physics/`, with per-file
checksums in `runs.json`. A completed workflow can still have failed scientific
gates; consult `all_registered_physics_gates` and the individual diagnostics.

`outputs/execution.json` records every command, return code, duration and log
checksum. `outputs/runtime.json` records the runtime and source-snapshot hash.
`outputs/artifacts.sha256.json` covers the output artifacts. Per-command logs
are retained under `outputs/logs/` and are available while a command runs.

The REANA progress counter counts workflow steps, not individual simulations;
it can remain at `0/2` during a long benchmark command started with `FROM`.
For live case progress, download that study's
`source/results/reana_<study>/runs.json` or its `outputs/logs/00.log` from the
workspace. The run map grows as cases finish and includes their status and
wall-clock durations.

Complete original/comparator/prescribed studies also produce compact verified
archives in `outputs/{original,candidate,prescribed}/`, including numeric
summaries, source provenance and selected snapshots. Full raw results remain
in `source/results/reana_<study>/` in that workflow workspace. The regression
scripts retain their usual output directories under `source/results/`.

```sh
reana-client download -w openmhd-candidate outputs
reana-client ls -w openmhd-candidate source/results/reana_candidate
```

Preparation requires a fresh workspace by default; an existing run is never
silently overwritten. A crashed individual simulation is not automatically
resumed from a CSV snapshot. Raw files and command logs remain available for
diagnosis. Preserve or export results before any service retention policy
expires.

For a network failure during preparation, `--resume-prepare` verifies the
original upload hashes, Git revision and recorded source hashes before reusing
checksum-valid compiler archives. It rejects any workspace with an execution
record, including a failed numerical execution. Runtime provenance records the
actual bootstrap script hash separately from the original source bootstrap
hash. This allows an updated setup helper to recover an older frozen source
packet without relabelling its source.

To use this recovery on a failed preparation, copy the current `reana/remote.py`
as `recovery_driver.py` into a temporary submission folder alongside
[reana/recover.yaml](../reana/recover.yaml), named `reana.yaml`. Upload only
`recovery_driver.py` to that workflow, then use `restart -f reana.yaml
-o FROM=recover-verified-runtime -o TARGET=recover-verified-runtime` from that
folder. After recovery succeeds, restore the **original submitted** workflow
definition with `restart -f <original-submission>/reana.yaml -o FROM=run-tests
-o TARGET=run-tests`, passing its original study and worker count.

Workflow execution success is separate from scientific acceptance. The
adapter fails for unsuccessful commands, incomplete evolution counts or
source-integrity errors. It retains scientific gate failures in the original
summary structure. Current wave spatial/boost failures and temporal limitations
remain documented in [M1_COMPLETION_RESULTS.md](M1_COMPLETION_RESULTS.md).
Linux/x86-64 results must be measured and compared with the Mac reference;
cross-platform byte-identical trajectories are not assumed.

The `heun` study exports compact measurements and a plot in `outputs/heun/`,
and all raw snapshots in `outputs/heun-raw.tar.gz`. Its contract is in
[M1_HEUN_INVESTIGATION.md](M1_HEUN_INVESTIGATION.md); it does not replace the full
M1 acceptance matrix. Submit it with `-p study=heun -p jobs=24`.

The existing plot scripts accept compact archive paths. After collecting all
three new packets, generate the combined plots with:

```sh
python3 scripts/plot_m1_completion.py \
  --original collected/original --candidate collected/candidate \
  --prescribed collected/prescribed --output results/reana_plots
```

The paths above should contain the corresponding `summary.json.gz` and
`archive_sha256.json`. Historical checked-in packets are not overwritten by
remote measurements. Case-level Kubernetes scheduling and restartable solver
checkpoints are possible later improvements; neither is part of this first
migration.

### Projection-cache verification campaign (2026-11-10)

`m1-cache-campaign` runs all workspace checks, compares the cached-diagonal
binary with a pinned baseline, measures 1/4/12/24-thread performance, then
starts the unchanged `m1-campaign` phases only after bit-identical physical
outputs pass. Supply the baseline binary as a chunked archive named
`baseline-vector-potential` and its original `baseline-provenance.json` as
checksum-covered workflow inputs. The baseline comes from the stopped
`openmhd-m1-bounded-20261109.1` workspace; only `projected_rate.rs` may differ
among its recorded Rust/Cargo sources. Timings are observations on a shared
cluster. All runs are sequential during the comparison, at most 24 threads.

Peak memory calibration uses Linux `wait4` through `measure_process.py`; it
does not require `/usr/bin/time`, which is absent from the pinned image.
The wrapper records the largest process RSS, not simultaneous-worker total.

`m1-reporting-campaign` uses the same pinned baseline inputs to check the
factor-shift metadata correction across 20 small runs, then executes the
full campaign. Only the known erroneous shift label may differ; scientific
files and remaining summary fields must match. Actual stored factor shifts
replace the old hard-coded 1e-8 label for positive screening. Measured remote
N128 standing-wave cost motivates a two-hour calibration cap; full cases use 24-hour
caps, with stage caps accounting for worker batches. These are prospective
execution budgets, not changes to scientific times/grids/thresholds.

Calibration uses at most three cases and divides the requested cores between
them (8 threads each at 24 cores). Full matrices prioritize case concurrency,
then allocate spare cores per case if memory reduces that concurrency. Both
drivers record threads and reject jobs*threads above 24.
