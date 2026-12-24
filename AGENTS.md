# OpenMHD-RS — instructions for Codex and other coding agents

This is a **scientific numerical-methods project**. Read `README.md`, `docs/CODEX_HANDOFF.md`, `docs/ROADMAP.md`, `docs/NUMERICS.md` and `docs/VALIDATION.md` before changing code.

## Project mission
Independently implement and validate the vector-potential moving-Voronoi-mesh **ideal-MHD method** described by Springel, Mayer & Pakmor (2026), [arXiv:2609.35989](https://arxiv.org/abs/2609.35989), in **Rust 2024 + MPI + Rayon**. This is not an AREPO fork or a claim of paper-level numerical equivalence.

## Current state and priority
- 2026-12-24 (owner decision, M4 scope). The magnetic speedup with individual clocks is a research item outside M4. MRI and magnetic collapse may be developed and tested at small scale before M2 is accepted. Their item closes only after the full-period C02 waves pass. No limits changed.
- 2026-12-24 (owner decision, M2 nonlinear mesh changes). The item is closed with one failed limit on record: the largest single-cell h|∇·B|/|B| of the arithmetic-face estimator at 32³ is 1.61e-2 against 1e-2, and the exact solution reaches 1.65e-2 on the same cells. No limits changed. See `benchmarks/m2/flow-mesh/closure.json`. The evolving gauge, the shared-face curl and the full-period C02 waves stay open. This is not M2 acceptance.
- 2026-12-23 (owner decision, F01). F01 is closed with 20 strict ladders passed and the four Cartesian strict verdicts recorded as failed ([record](tests/reference/m2c_one_box_transport/low-dissipation-point-v1/f01-closure.json)). No threshold changed. This supersedes the "strict F01 gate stays open" wording of the older entries below. It is not M2 acceptance.
- 2026-12-08 (owner decision, C03 scope). C03 runs within the scoped C02: regular fixed or rigid meshes, `compact-cell-averages-projected-initial-v1`, no state-dependent or deforming motion. Its limits are frozen before execution in `benchmarks/m2/c03/FREEZE.md` and `freeze_v1.json` (checked by `check_freeze.py`); none is new. The owner approves runs of a day or longer before they start; the two 64³ vortex runs need about one day each.
- 2026-12-08 (owner decision, M2c scoped close). M2c is closed with a scoped qualification. C02 holds `openmhd-c02-regular-fixed-rigid-projected-initial-v1`: the regular fixed and rigid standing and travelling ladders with `compact-cell-averages-projected-initial-v1` on one executable. B01 is scoped to the 16 fixed and rigid wave pairs. The strict C02 gate, the jittered and deforming C02 families, the remaining B01 windows and fixtures, C03 and the stage packets stay open and are carried forward; stopped Newton chains and their checkpoints are listed for resume. No thresholds changed. See `docs/galaxy/M2C_GATE_STATUS.md` and `tests/reference/m2c_oblique_wave/m2c-scoped-close-20261208/scoped-close.json`.
- 2026-12-01 (owner decision, #9). The opt-in `low-dissipation-point-v1` one-box transport has the scoped qualification `openmhd-f01-periodic-kinematic-low-dissipation-v1` ([record](tests/reference/m2c_one_box_transport/low-dissipation-point-v1/f01-qualification.json)). The registered strict F01 gate stays open, and the four Cartesian strict verdicts remain failed. F02's incremental/GCL prerequisite is delimited to the kinematic one-box path ([record](tests/reference/m2c_compact_fields/7e877d8069/release-prerequisites.json)); the coupled increment/GCL design is a C01 prerequisite. This is not M2c or issue #9 acceptance.
- 2026-11-27 (M2b scoped acceptance). Use the [revision 2 static operator decision](tests/reference/m2b_static_operators/acceptance.json) and [Fourier measurements](docs/galaxy/M2B_STATIC_OPERATORS.md) for the quadratic periodic point curl, auxiliary controls and measured divergence diagnostics. The original O02 verdict remains failed. M2c covers prescribed motion and geometric conservation.
- 2026-11-26 (M2a scoped acceptance). The static serial `HalfSpaceOracle3` build at `ea6b219` passed the registered G00–G04 campaign for bounded and periodic fixtures up to 512 generators. Use the [decision and artifact hashes](tests/reference/m2a_static_geometry/acceptance.json) and [geometry results](docs/galaxy/M2A_FINALIZATION_STATUS.md) as the reference for M2b operators and subsequent mesh-motion work.
- 2026-11-22 (scoped acceptance): the named iterative `bulk-frame-heun-quadratic-v1 --projection-screening 1 --riemann hlld-pressure --potential-limiter smooth-extrema` candidate is accepted for the registered periodic, single-process fixed/rigid 2.5D reference. See `tests/reference/m1_final_acceptance/acceptance.json` and `docs/M1_FINAL_OUTPUT_ARCHIVE_REVIEW.md`: all 214 fresh cases, 58 checks, repaired 174-method REANA metadata suite, actual collection/six reductions/package/relocated verifier, independent final joint review and actual copied outer consistency command pass. Defaults and historical failures below remain unchanged. Proceed to independently gated static 3D geometry and direct gravity; full deforming 3D, MPI, gravity/ISM and the galaxy merger remain unaccepted. The dated entries below are historical checkpoints.
- The repository contains kinematic/planar pilots, the **general 2.5D endpoint reference** (`docs/VECTOR_POTENTIAL_REFERENCE.md`) and issue #7 continuation evidence (`docs/M1_COMPLETION_RESULTS.md`). The historical default retains its mean-field boost discrepancy. Named comparators pass bounded mean-field tests, but the new N256 standing-wave boost case and five of eight spatial gates still fail. Do not claim full M1 physical validation, 3D equivalence or general Galilean invariance.
- 2026-11-14 (#26): the opt-in configuration, then with the cached solve, `bulk-frame-heun-quadratic-v1 --accelerated-projection --projection-screening 1 --riemann hlld-pressure --potential-limiter smooth-extrema` passes every registered M1 phase check on REANA; see `docs/CODEX_HANDOFF.md`. It is unreviewed and not adopted, its limiter admits curvature-confirmed extrema, and defaults are unchanged. This is not M1 acceptance.
- 2026-11-18/19 (#26): the iterative projection (campaign A, without `--accelerated-projection`) passes every registered phase check and reproduces 2026-11-14 to the projection solve's 1e-11 tolerance (largest named differences 1.6e-9 and 1.8e-9; no gate outcome changes). Campaign B (`--trial-step-fraction 0.95`) resumed after a failed download and finished on 2026-11-19 with all seven phase checks passing; its archive/comparison was completed on 2026-11-21. B's largest named reference-error change versus A is 0.145%; its step fraction is not adopted. See `tests/reference/m1_iterative_step_campaigns/`.
- 2026-11-19 (owner decision): the M1 validation candidate is `bulk-frame-heun-quadratic-v1 --projection-screening 1 --riemann hlld-pressure --potential-limiter smooth-extrema` with the iterative projection (no `--accelerated-projection`). Run its registered campaigns with the `iter-*` plans and `--iterative-projection`; see `docs/M1_FULL_VALIDATION_PLAN.md#configuration-under-test`. The cached solve stays available; binary defaults are unchanged. The candidate is still unreviewed and fixed/rigid-mesh only, and this is not M1 acceptance.
- 2026-11-21 (continuation): owner delegated decisions to finish M1. Retain campaign A, including its measured smooth-extrema tradeoff and trial fraction 1; B's .95 fraction stays optional. The separate `docs/M1_FINAL_AI_REVIEW.md` conditionally approves frozen source `2bdcea0` and historical evidence. Fresh integrated-source preflight passes; its physical campaign and final output review remain pending. See `docs/M1_FINAL_ACCEPTANCE_PLAN.md`; this is not M1 acceptance.
- M0 (#1/#2) is accepted under the labelled AI review process. Preserve its source map and historical v1 profile; v2's persistent auxiliary origin is an explicit engineering amendment. Follow the user's current issue; full physical validation and the nonuniform mean-field boost investigation belong to #7.
- Do not infer paper-specific algorithms, parameter values or successful results from high-level summaries. If full-text access is unavailable, explicitly flag unresolved equations and request the source PDF rather than making them up.
- Use `codex/FIRST_TASK.md` for the initial working prompt.

## Implementation practices
- Rust 2024 edition; `f64` for scientific states; modular Cargo workspace.
- MPI (rsmpi) for distributed ranks; Rayon for CPU parallelism. Avoid oversubscribing worker threads with any internally parallelized FFI dependencies.
- Start with a serial 2D reference implementation and globally synchronized timesteps. Extend to 3D moving Voronoi meshes, MPI/Rayon and local timesteps **only after validation gates pass**.
- Keep conservative finite-volume fluid updates and vector-potential magnetic evolution mathematically consistent.
- Every shared face must contribute equal-and-opposite conservative updates. Geometry changes must validate face orientation, volume and periodic boundaries.
- Report the exact discrete divergence operators used. `B = curl(A)` in the continuum does **not** imply machine-zero divergence for every independent numerical operator on an unstructured mesh.
- Record physical units, EOS, precision, mesh/stencil definitions and boundary conditions.

## Tests and evidence
- Owner execution policy (2026-11-11): run all new tests/evolutions on REANA. Give each independent benchmark case its own workflow and submit ready cases concurrently. Treat aggregate CPU time/resources as unconstrained for scheduling; the historical shared 24-core/64-GB cap no longer applies. Declare CPU threads and memory per job, avoid nested oversubscription, and preserve required preflight/build dependencies. Do not launch long validation while a required gate is known to fail. See `docs/REANA.md` for the policy and legacy-runner limitation.
- Every numerical change should include unit tests and, where appropriate, convergence data plus conservation, Galilean-invariance and independent magnetic-divergence diagnostics.
- Prefer small deterministic tests in CI; reserve large 3D/HPC simulations for Slurm.
- Once the workspace exists, run `cargo fmt --check`, `cargo clippy --all-targets --all-features` and `cargo test --workspace` when applicable, and report actual results. Do not imply these commands work before project scaffolding exists.
- Maintain configuration/provenance for each benchmark; no claim of AREPO-equivalent results without quantified validation.
- Prefer small reviewable commits and meaningful issue references. Check current Git status before editing; do not discard user modifications or force-push.

## Project prompt history

Append each new human project request, decision, or goal to [prompt.md](prompt.md) once, under its UTC date with the time and source. Preserve the author's wording and separate repeat submissions. Redact credentials and private endpoints and describe attachments in place. Treat past entries as historical context.

## Useful context
- Conversation handoff: `docs/CODEX_HANDOFF.md`
- Roadmap: `docs/ROADMAP.md`
- Numerical specification (draft): `docs/NUMERICS.md`
- Validation: `docs/VALIDATION.md`
- HPC: `docs/PARALLEL_HPC.md`
- Mac setup: `docs/MAC_CODEX_SETUP.md`
- Backlog: `docs/ISSUE_BACKLOG.md` and GitHub issues #1–#17
- Literature knowledge graph and development record: `docs/KNOWLEDGE_GRAPH.md`. Refresh it only when the owner asks (`scripts/knowledge_graph/refresh.sh`).
- License: MIT; verify license compatibility before importing outside code.

When a user starts the first session with no narrower request, **summarize your understanding and the M0 plan**, then tackle GitHub issue #1 and present which equations/stencils have and have not been verified. Do not start a full 3D solver based on an unverified method.
