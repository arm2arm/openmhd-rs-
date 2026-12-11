# Serial CI speedup

Plan frozen at 2026-12-11 12:53 UTC, before new test measurements.

## Baseline

| Hosted Linux run | Event | `check` runner time | `cargo test` step |
| --- | --- | ---: | ---: |
| [48773781344](https://github.com/arm2arm/openmhd-rs-/actions/runs/48773781344) | Main push at `41ccb33d` | 36m 38s | 32m 01s |
| [48740030422](https://github.com/arm2arm/openmhd-rs-/actions/runs/48740030422) | PR | 41m 25s | 38m 47s |
| [48736740353](https://github.com/arm2arm/openmhd-rs-/actions/runs/48736740353) | PR | 50m 11s | 47m 17s |

PR [#101](https://github.com/arm2arm/openmhd-rs-/pull/101) head `c7b292ae` generated both a [push](https://github.com/arm2arm/openmhd-rs-/actions/runs/48782408088) and a [PR run](https://github.com/arm2arm/openmhd-rs-/actions/runs/48782417447) despite changing presentation files only. Older heads also ran concurrently. The logs attribute about 15–19 minutes to `mhd-vector-pot` unit tests, 5–6 minutes to `m2c_coupled`, and 3–4 minutes to `m2c_shared_motion`. The repository cache API reported zero active entries and neither workflow restores Cargo artifacts. The rules API requires the `check` context from GitHub Actions (integration `15368`). Hybrid MPI has its own existing path filters and workflow.

## Routing and coverage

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
