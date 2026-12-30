# Serial CI speedup

## Current routing, 30 December 2026 UTC

The [serial workflow](../.github/workflows/ci.yml) always reports `check`.
The shared `route` job uses a depth-two sparse checkout for the routing tests,
M0 specification, reference packet and C03 freeze. The [router](../.github/scripts/serial_route.py)
compares complete Git trees, including paths outside the sparse checkout.
It requires the event's merge commit and ordered main and PR parents, a
nonempty NUL-delimited raw diff of ordinary non-executable additions or edits,
and an authenticated successful `ci.yml` push to main at the exact base SHA.
It checks the attempt, job identities, successful steps, Rust shard names,
archive and replay steps, the three gates and the final aggregate. Older
pushes ran the gates in `archives`. No earlier green commit can substitute.

| Route | Work after the shared checks |
| --- | --- |
| Verified presentation-only PR | Skip `archives`, `replays`, `lint` and the entire `tests` matrix before runner allocation. Require all four results to be skipped. |
| Main push, manual run, other change or unverifiable decision | Run all archive checks, scientific replays, Rust 1.101.0 formatting, Clippy, build, doctests and four test shards. Require all four job results to succeed. |

`check` also requires a successful `route`. A routing exception requests
full work. A failed gate, failed job or cancellation cannot satisfy the
aggregate. The independent MPI workflow, thresholds and branch rules are
unchanged.

### Dependency audit

The prose list includes the root README and request log, selected narrative
pages such as the overview, backlog and roadmap, guide and tutorial trees
and movie indexes. Under `docs/images/`, ordinary nested MP4, WebM, JPEG and
`-poster.png` or `_poster.png` paths may use mixed case, digits, underscores
and hyphens in their names. Extensions must be lowercase. The router excludes
generated and provenance directories including the knowledge graph and
the stellar-wind films pinned by [their ledger](../benchmarks/galaxy/stellar-winds/evidence.json).
Keep new dependencies and generated output outside this list or update the
exclusions and tests when introducing them.

Rust build inputs and inclusion macros still require full checks, including
the geometry JSON consumed by two Rust tests. C03 reads `MESH_3D_SPEC.md`,
`M2C_GATE_STATUS.md`, the qualification record and benchmark scripts. Table
replay executes commands declared in benchmark Markdown. The release checks
read notices and the Cargo inventory, and the development tables use archived
graph data. These inputs, paper evidence, results, figures with provenance,
scripts, manifests and unlisted paths all require full validation, even in
a mixed change. The optional graph refresh reads a named historical snapshot.
No serial replay takes the permitted narrative or movie files as inputs.

### Reproduction

After [#102](https://github.com/arm2arm/openmhd-rs-/pull/102) and
[#367](https://github.com/arm2arm/openmhd-rs-/pull/367), lint and each shard
checked out the repository before independently routing Rust steps. Archive
and NumPy replays ran unconditionally. In [#548's lint log](https://github.com/arm2arm/openmhd-rs-/actions/runs/52803626847/job/163447183096),
merge `2406bc9c` of head `c4768137` into `e9981893` selected full.
Replaying that exact tree diff locally showed that `README.md` and
`prompt.md` passed, but both `Orszag-Tang-4K.mp4` and
`Orszag-Tang-poster.jpg` under `docs/images/orszag_tang_vortex/` failed the
single-directory, lowercase-only pattern before the API lookup.
[Base push 52766794678, attempt 1](https://github.com/arm2arm/openmhd-rs-/actions/runs/52766794678/attempts/1)
passed the separate baseline check and the revised router selected docs.
The [#101](https://github.com/arm2arm/openmhd-rs-/pull/101) 13-path diff
from `41ccb33d` to `c7b292ae` passes both path classifiers.

Local evaluation of the job conditions with `@actions/expressions` 0.3.62
selected zero heavy steps on the verified route and 168 across seven
runners on the full route, including the four shards. The [workflow tests](../.github/scripts/test_serial_route.py)
execute the aggregate shell with failed, cancelled and unexpected skipped
results. These are local routing checks. They do not measure hosted savings.

## Historical experiments

Plan frozen at 2026-12-11 12:53 UTC, before new test measurements.

## Baseline

| Hosted Linux run | Event | `check` runner time | `cargo test` step |
| --- | --- | ---: | ---: |
| [48773781344](https://github.com/arm2arm/openmhd-rs-/actions/runs/48773781344) | Main push at `41ccb33d` | 36m 38s | 32m 01s |
| [48740030422](https://github.com/arm2arm/openmhd-rs-/actions/runs/48740030422) | PR | 41m 25s | 38m 47s |
| [48736740353](https://github.com/arm2arm/openmhd-rs-/actions/runs/48736740353) | PR | 50m 11s | 47m 17s |

PR [#101](https://github.com/arm2arm/openmhd-rs-/pull/101) head `c7b292ae` generated both a [push](https://github.com/arm2arm/openmhd-rs-/actions/runs/48782408088) and a [PR run](https://github.com/arm2arm/openmhd-rs-/actions/runs/48782417447) despite changing presentation files only. Older heads also ran concurrently. The logs attribute about 15–19 minutes to `mhd-vector-pot` unit tests, 5–6 minutes to `m2c_coupled`, and 3–4 minutes to `m2c_shared_motion`. The repository cache API reported zero active entries and neither workflow restores Cargo artifacts. The rules API requires the `check` context from GitHub Actions (integration `15368`). Hybrid MPI has its own existing path filters and workflow.

## Original routing and coverage, 11 December 2026 UTC

Keep one `check` job. Run it on PRs, pushes to `main`, and manual dispatch. Supersede only earlier runs in the same PR group. Both routes run `python3 scripts/check_m0_spec.py`, `python3 scripts/check_reference_packet.py`, and `python3 benchmarks/m2/c03/check_freeze.py`. The full route also installs Rust 1.85.1 with rustfmt and Clippy, runs `cargo fmt --check`, `cargo clippy --all-targets --all-features -- -D warnings`, `cargo build --workspace --locked`, and `cargo test --workspace --locked`.

Require a checked-out GitHub PR merge result whose first parent is the event's main base SHA and whose second parent is the PR head SHA. Diff its complete tree against that base with NUL-delimited raw Git records and rename detection disabled. Require an authenticated Actions result showing a successful serial workflow on a push to main at the same base SHA. An unknown event, missing baseline, unverified diff, empty diff, deletion, mode change, or path outside the audited set runs the full route. Both routes write their reason to the job summary. Mixed changes take the full route. The MPI workflow stays independent.

Allow exactly `README.md`, `prompt.md`, the rotating-disk movie index and ordinary `.jpg`/`.mp4` files directly in the rotating-disk media directory, and this CI note. The audit covers Rust inclusion macros, Cargo manifests and default targets, build scripts and test file reads, and the inputs to all three Python gates. The restart build fingerprint reads selected Cargo files and Rust source trees. REANA bundles the root README for provenance, and its packaging tests use their own temporary README. The serial scientific suite does not consume any allowlisted file. `docs/galaxy/fixtures/geometry3_analytic_v1.json` is compiled into a Rust integration test. The C03 freeze checker reads `MESH_3D_SPEC.md`, `M2C_GATE_STATUS.md`, and qualification records. General `docs/**`, fixtures, and benchmark inputs therefore remain full-route changes. Any future test that reads an allowlisted path must remove that path in the same change.

| Case | Expected route |
| --- | --- |
| PR #101 footprint on a verified, green main base | Docs route with all three Python gates |
| Executable, mixed, benchmark, freeze input, workflow, lockfile, toolchain, shared inputs, or unknown path | Full |
| Rename crossing the allowlist, deletion, type/mode change, malformed diff, wrong parents, missing or failed base proof | Full |
| Main push or manual dispatch | Full |

## Test profile experiment

Run the same pinned workspace on GitHub-hosted `ubuntu-latest` runners using the existing format, Clippy, build and test commands. Compare default test profile against test-step-only `CARGO_PROFILE_TEST_OPT_LEVEL=1` with debug assertions and overflow checks explicitly true. Use one fresh runner per variant, preserving the existing pre-test build, then repeat `cargo test --workspace --locked` in the same job for a warm target. Capture `rustc -Vv`, CPU count, Cargo build and test step durations, cold job duration through the Python gates, and complete per-suite names and `ok`/`ignored` statuses (including doc tests) with deterministic color-free logs. Compare both variants and both repetitions. Adopt only with all statuses and inventories preserved and a clear cold end-to-end gain after compilation. The optimizer may increase compile cost or affect debug-time checks, so keep the full existing invocation and default flags if the evidence misses those criteria. Main and PR full runs keep the same checks.

Measure elapsed time from GitHub job start and record workflow queue time separately. Sum each job's elapsed time and report rounded-up runner minutes separately from exact seconds. Compare a verified docs replay of the #101 merge result with the observed duplicate runs and record checkout cost separately. Compare the implementation PR full run with the pinned experiment and historical range. The pre-measurement expectation is that docs runs save nearly all Rust runtime, feature-branch push deduplication saves one full run per PR head, and profile tuning has the highest potential for code changes. These are estimates.

Run router regression tests and workflow syntax linting. Check the visible required check, exact head, and review state on the implementation PR. Roll out with normal review and compare the first main and docs-only runs after merge. Revert the CI patch if routing or coverage regresses. The test profile change, if adopted, can be reverted independently by removing the test-step environment override. If optimization leaves substantial execution time, profile each executable and consider separate test jobs only with identical features, doc tests and inventory, unchanged ignore state, balanced shards, and a fail-closed aggregate. Evaluate caches only if measured restore and save costs beat rebuild/download time. Registry downloads can be keyed by OS, architecture, toolchain and lockfile. Compiled dependencies also need profile, flags and a trusted writer, with cold fallback and measured hit/miss checks. Cache test verdicts under no circumstances.

## Observed results

- The [hosted replay](https://github.com/arm2arm/openmhd-rs-/actions/runs/48787251667) used PR #101's exact merge commit `cdd8c0db`, base `41ccb33d` and head `c7b292ae`. It selected the docs route with trusted main run `48773781344` and passed all three Python gates. The job took 1m 47s (2 runner minutes after rounding), with 48s for the replay-only implementation checkout, 50s for the movie merge checkout, about 2s for routing and 3s in the queue. The [replay with the submitted router](https://github.com/arm2arm/openmhd-rs-/actions/runs/48789302871) also passed. It took 5m 05s, including 3m 55s for the extra checkout. The original #101 push took 41m 17s and its PR run took 51m 42s. Together they consumed 92m 59s of runner time (94 minutes when rounded per job) and had the same test inventory and outcomes as the exact base. The replays used a temporary branch and a reconstructed PR event payload. The first native documentation-only PR after rollout is the remaining event-level check.
- The [opt-level 1 job](https://github.com/arm2arm/openmhd-rs-/actions/runs/48786599420/job/149988467253) compiled the test profile in 9m 26s on four hosted Linux vCPUs, then failed `mhd-core`'s `completion_is_continuous_covariant_and_preserves_conservative_fluxes` with debug assertions and overflow checks enabled. The observed comparison exceeded the existing `1e-11` tolerance, with the largest component discrepancy about `6.50e-3`. Cargo reported 91 passes and one failure before failing fast. The workflow skipped the warm repetition for the failed profile, so there is no comparable complete optimized duration or test inventory. The PR keeps the default profile and existing test command. [The default cold and warm control](https://github.com/arm2arm/openmhd-rs-/actions/runs/48786599420/job/149988467764) is separate from the required check. The original main run completed 809 cases, kept the same 10 release-scale M01 cases ignored, and reached all nine doc-test targets.
- The original main job spent 7m 34s reaching the first test executable and 28m 58s in the reported suite durations. Keeping all 61 Rust test binaries and nine doc-test targets as units, a largest-first split puts 15m 04s on one shard and 13m 55s on the other. With duplicated setup and compilation, this estimates 22m 38s to finish and 44m 06s of combined runner time before per-job rounding, versus the observed 36m 38s on one runner. Three or four shards cannot shorten the 15m 04s executable. The midpoint frozen-path uniform-MHD test alone took about 14m 40s, estimated from its 60-second timeout notice and completion timestamp. This PR keeps a single Cargo invocation. Any later shard trial should derive the executables from a single locked workspace Cargo build and verify that every target and doc-test run is represented before aggregating statuses.
- Main's registry index and downloads occupied less than a second in the Clippy log. Compiled dependency reuse could only save compilation, and the dominant time is in workspace executable tests. The evidence supports leaving both caches and sharding out of the first PR.

## Face covariance investigation, 11 December 2026 UTC

At `85c82313` on REANA, the unmodified completion target reproduced the
failure with test optimization levels 1 and 3. A release-profile copy
passed. In the instrumented level-1 run the very first rotation call saw
left x velocity 0.84 and right x velocity 0.04. Rotation maps the original
z component to x. Both z components started at 0.04 and the previous boost
added 0.8. The left input arrived at the solver already transformed twice.
The in-place mutation of the closure parameter was on a by-value copy.
This observation does not identify a particular compiler pass or prove a
general toolchain defect.

A scratch control using an immutable struct update for the boost passed,
while a caller annotation alone and explicit component additions alone
still failed. Commit `560e6189` uses independent immutable states for
both transformations and checks that both source velocities remain intact.
It preserves the original 1e−11 comparison and the production solver.
All four completion tests passed in each of the debug, level-1, level-3
and release runs. [Workflow identities, raw log hashes and traced inputs](../tests/reference/face_covariance/workflows.json)
The `flux-opt1` and `flux-opt3` keys designate the unaltered test target.
The `opt1-*` keys designate instrumented or control copies, and
`covariance-*` the revised test target. CI defaults have not changed.

## Rotation followed by magnetic reversal, 12 December 2026 UTC

With the first change in place, the optimized workspace check at `90a45ad6`
passed the completion target and stopped at a second test in `flux.rs`.
In the failing instrumented copy, the original inputs printed correctly
between calls. Tracing the solver arguments instead showed that the reversal
received the left velocity [0.2, 0.6, −0.3] from the preceding rotation,
along with its reversed rotated magnetic field. The right state used the
correct laboratory frame. Negating the magnetic field should have left the
left velocity at [0.6, −0.3, 0.2]. The mass fluxes consequently differed by
about 0.529. The original source uses by-value copies. The underlying
code-generation cause remains unresolved.

Commit `d21be0ac` constructs both states independently and checks both
original velocities. The same 31 core tests passed in each of the debug,
level-1, level-3 and release runs. No solver expression or tolerance changed
to address either failure. [Recorded arguments, commands and results](../tests/reference/face_covariance/magnetic_reversal.json)

## Hosted serial profile comparison, 13 December 2026 UTC

The [optimized job](https://github.com/arm2arm/openmhd-rs-/actions/runs/49145949780/job/151181520713)
checked out the screened [#119 source](https://github.com/arm2arm/openmhd-rs-/commit/3bb09eb5486a2e870440a7256e310b05a3ad53c5)
on a fresh four-vCPU hosted Linux runner. Rust 1.85.1 compiled the test
profile in 8m 48s. Cargo reported a further 5m 18s across the 70 targets.
The second invocation used the existing target directory. The
[matched default job](https://github.com/arm2arm/openmhd-rs-/actions/runs/49148626459/job/151190093176)
uses the same checkout, toolchain, commands and cold and warm sequence.
Compare both inventories before merging a profile change.

| Hosted run | Start through last Python check | First Cargo test step | Repeat test step |
| --- | ---: | ---: | ---: |
| [#115, default](https://github.com/arm2arm/openmhd-rs-/actions/runs/49132791577/job/151139594299) | 60m 03s | 55m 58s | — |
| [#119, default](https://github.com/arm2arm/openmhd-rs-/actions/runs/49142010965/job/151168976040) | 66m 03s | 61m 57s | — |
| [#116, default](https://github.com/arm2arm/openmhd-rs-/actions/runs/49144834138/job/151178036667) | 42m 53s | 36m 52s | — |
| [#119 source, level 1](https://github.com/arm2arm/openmhd-rs-/actions/runs/49145949780/job/151181520713) | 17m 37s | 14m 08s | 5m 02s |

Times exclude queueing. The three PRs carry the same Rust sources and
Cargo inputs. The first optimized pass saved 48m 26s compared with #119.
The spread between default runs shows why one timing cannot predict a
future runner's speed. Each of these five Cargo invocations and the
separate REANA level-1 run matched by target, test name, result and
ignored-test explanation. All 61 executables and nine doc-test targets
ran, with 877 passes, zero failures and the same ten separately scheduled
geometry tests ignored.

The proposed setting is local to the serial Cargo test step. It sets
optimization level 1 and explicitly enables debug assertions and overflow
checks. Retain the locked command, routing tests, exact main baseline
requirement, Python gates, build, Clippy, compiler pin and MPI workflow.
To revert the profile change, remove the three environment variables
and their enclosing `env` key. Keep the two historical optimized test
failures above for comparison.

Six pushes superseded previous checks on #119. Four pushes updated only
the request log. Batch new owner entries on a separate local branch during
a pending review. Push the batch with the next change that needs CI.

## Cold development build, 20 December 2026 UTC

The ten first-parent merges ending at `4004c906` all passed the full
serial job on main. Times below are seconds from the Actions job and
step timestamps, excluding queueing. The test column includes the
compile time reported by Cargo. The [PR scorecard](paper/VALIDATION_LATENCY.md)
measures a different interval across all final workflows on a PR head.

| Main run | Revision | Job | Build | Test | Test compile | Passed |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| [50655227511](https://github.com/arm2arm/openmhd-rs-/actions/runs/50655227511/job/156305546295) | `4004c906` | 1611 | 119 | 1236 | 614 | 1148 |
| [50655199171](https://github.com/arm2arm/openmhd-rs-/actions/runs/50655199171/job/156305446839) | `d3c428e3` | 1966 | 151 | 1560 | 964 | 1148 |
| [50655176960](https://github.com/arm2arm/openmhd-rs-/actions/runs/50655176960/job/156305369244) | `9ff45812` | 1646 | 114 | 1223 | 607 | 1148 |
| [50655152860](https://github.com/arm2arm/openmhd-rs-/actions/runs/50655152860/job/156305293624) | `598d9958` | 1480 | 117 | 1138 | 705 | 1146 |
| [50655121023](https://github.com/arm2arm/openmhd-rs-/actions/runs/50655121023/job/156305191962) | `cfb41ded` | 1553 | 112 | 1198 | 599 | 1146 |
| [50655096664](https://github.com/arm2arm/openmhd-rs-/actions/runs/50655096664/job/156305114711) | `227db79c` | 1591 | 118 | 1222 | 618 | 1146 |
| [50655060335](https://github.com/arm2arm/openmhd-rs-/actions/runs/50655060335/job/156304999132) | `bc738c89` | 1561 | 115 | 1202 | 601 | 1143 |
| [50655018808](https://github.com/arm2arm/openmhd-rs-/actions/runs/50655018808/job/156304867528) | `7b6e2227` | 1574 | 114 | 1199 | 614 | 1143 |
| [50654982160](https://github.com/arm2arm/openmhd-rs-/actions/runs/50654982160/job/156304750587) | `0e6dd57c` | 1311 | 100 | 979 | 496 | 1139 |
| [50654914564](https://github.com/arm2arm/openmhd-rs-/actions/runs/50654914564/job/156304537921) | `dd4728d7` | 1089 | 73 | 745 | 403 | 1139 |
| Median | | 1567.5 | 114.5 | 1200.5 | 610.5 | 1146 |

Each run reported 71 Rust suite summaries, zero failures and ten
ignored release tests. The test step dominates, with about half of its
time in compilation. It already emits only source line tables. The
largest separate compiler step still emitting full debug information
was the unoptimized workspace build. Use `CARGO_PROFILE_DEV_DEBUG=line-tables-only`
for that step alone. This retains source locations for backtraces and
omits local variable and type information from the CI build. The test
optimizer, debug assertions, overflow checks and all five Rust gate
commands stay unchanged. Local developer builds keep their defaults.

On `4004c906`, Slurm job 7133 ran `cargo build --workspace --locked` twice
with Rust 1.85.1, two CPUs, a 12 GiB allocation, offline dependencies
and a fresh target directory each time. The line-table build ran first.

| Dev debug information | Wall seconds | Max RSS (KiB, GNU time) | Target (KiB, `du -sk`) |
| --- | ---: | ---: | ---: |
| Full (default) | 191.99 | 2,669,988 | 684,828 |
| Line tables | 159.71 | 2,125,284 | 270,068 |

Both produced the same seven executable names and identical generated
restart settings. Job 7147 checked all 134 workflow steps against the
base revision. Only the build environment changed. All 23 CI tests
passed. The workflow tests also rejected five deliberate regressions in
checkout depth, permissions, test optimization and failure handling.
Job 7149 confirmed line tables in all seven binaries from each build.
Both `cargo test -p mhd-core --locked` runs used the CI test profile.
The unit test executable hash and all 33 passing test names matched.
Formatting and strict all-target, all-feature Clippy passed.

The measured 16.8% saving applies to one pair of standalone cold builds.
Hosted CI runs Clippy first and can reuse its artifacts. Compare future
hosted build and job times separately before extrapolating the saving.

## Incremental test compilation, 20 December 2026 UTC

The serial workflow builds the test profile once on a fresh runner.
Trial `CARGO_PROFILE_TEST_INCREMENTAL=false` on that step alone to avoid
writing data for a later recompile. Both Slurm jobs ran on the same
four cores with 16 GiB, Rust 1.85.1 (`4eb161250`, Linux x86-64) and
[source d84bb669](https://github.com/arm2arm/openmhd-rs-/commit/d84bb66949b434b4d277a69a3d3cfc8bef38d274).
Preflight 7206 verified the compiler's incremental flag was present
only for the default build. Both profiles passed 33 core tests.

| Test profile and job | Compile (s) | Execute (s) | Test (s) | Four Rust gates (s) | Test max RSS (KiB) | Target (KiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Default, 7207 | 611.69 | 671.78 | 1283.47 | 1449.95 | 3,667,536 | 6,185,745 |
| Incremental off, 7208 | 562.74 | 664.68 | 1227.42 | 1390.92 | 3,058,808 | 3,753,343 |

To repeat on the measured source with the locked dependencies available
offline, run each profile in a separate clean checkout with an empty
target directory. Add `CARGO_PROFILE_TEST_INCREMENTAL=false` to the final
command only on the second run.

```bash
set -e
unset CARGO_INCREMENTAL CARGO_PROFILE_TEST_INCREMENTAL
export CARGO_BUILD_JOBS=4 RUST_TEST_THREADS=4 CARGO_NET_OFFLINE=true
export RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
cargo fmt --check
cargo clippy --all-targets --all-features -- -D warnings
CARGO_PROFILE_DEV_DEBUG=line-tables-only cargo build --workspace --locked
CARGO_PROFILE_TEST_OPT_LEVEL=1 CARGO_PROFILE_TEST_DEBUG=line-tables-only \
CARGO_PROFILE_TEST_DEBUG_ASSERTIONS=true CARGO_PROFILE_TEST_OVERFLOW_CHECKS=true \
  /usr/bin/time -v cargo test --workspace --locked --timings
```

Split wall time at Cargo's test-profile completion message. RSS is GNU
time's maximum process RSS. Target size is `du -sk` after testing.
Both runs and the [hosted control](https://github.com/arm2arm/openmhd-rs-/actions/runs/50655227511/job/156305546295)
matched the [exact test inventory and ignore reasons](ci/serial-tests-d84bb669.txt.gz).
It includes all 71 suites in Cargo order, 1,148 passes and ten ignored
release cases. Each header gives the zero-based index, target, passed
and ignored counts. Sort result lines by name within each target.
The uncompressed SHA-256 is
`c0be05cc139a8d5ddd8b085b7590a1d57f596fa5fe9702b07991ee65caacc4e1`.

The test step saved 56.05 seconds (4.37%) in this one sequential pair.
Load varied and [Cargo's default code generation units](https://doc.rust-lang.org/cargo/reference/profiles.html#codegen-units)
also change with incrementality. The later workflow base `4122d133`
has new tests. Run its full inventory and measure hosted latency
separately. The historical inventory never selects or skips tests.

## Parallel jobs, 22 December 2026 UTC

In three hosted runs (50690944707, 50690877664, 50691002481) `cargo test`
took 1,242–1,468 s of about 30 minutes. In the first one 716 s were
compilation and 695 s test execution, of which one program, the
`mhd-vector-pot` unit tests, used 590 s. The archive replays run for a few
minutes on one core.

The workflow now runs these jobs side by side:

| Job | Content |
| --- | --- |
| `archives` | every Python replay, in the previous order |
| `lint` | format, Clippy, build with examples, documentation tests of `mhd-vector-pot` |
| `tests` | four shards of `cargo test --workspace` |
| `check` | passes only if all jobs above succeeded; the protected branch requires it |

[`shard_inventory.py`](../.github/scripts/shard_inventory.py) lists the tests
of the single command and of the shards. All 1,226 tests appeared in exactly
one shard. Run it again after changing the shards. A router test checks that
the two unit-test shards use one filter, kept in one and skipped in the other.
The documentation route still needs a verified full run of the same base
commit, now with every required step in every job.

The [first hosted run](https://github.com/arm2arm/openmhd-rs-/actions/runs/50991837109)
took 9m 54s from creation to the last job. The eight runs of the single job
before it took 16–28 minutes, 23.5 in the median. The slowest part was
`potential-local-steps` at 9m 37s, then `potential-library` at 7m 25s. The four shards
reported 1,206 passes and 20 ignored tests, the same 1,226 as the listing.
Total job time was about 40 minutes, because each shard compiles its own
dependencies.
