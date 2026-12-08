# C03 Phase 0 driver and tools: independent source review

**Targets.** Commit `4a57b4ba` on `arm2arm/m2-c03-driver`, compared with `8062f9e1` on main (17 files). Item 8 covers the follow-up commit `bebb0b8e`, which adds `review_c03_campaign.py`, `slurm/review.sbatch` and `slurm/ct_tables_newton.txt`.

**Reference.** The frozen plan in `benchmarks/m2/c03/FREEZE.md` and `freeze_v1.json`. Nothing in the freeze was changed or re-interpreted. All line numbers refer to `4a57b4ba`, except in item 8, which refers to `bebb0b8e`.

**Review type.** Read-only. Nothing was committed, pushed or posted.

**Severity.**
- **Blocking:** the campaign would produce wrong or unreviewable evidence.
- **Non-blocking:** should be fixed or recorded, but the evidence stays correct.
- **Nit:** minor.

## Local verification

These are local review checks on macOS arm64 with rustc 1.85.1 and Python 3.11. They are **not** campaign evidence.

| Check | Result |
| --- | --- |
| `cargo build --release -p mhd-vector-pot --features moving-mesh/large-geometry-budget --example m2c-c03-initial` | OK |
| `cargo fmt --all -- --check` | OK |
| `cargo clippy --locked --release -p mhd-vector-pot … --example m2c-alfven --example m2c-c03-initial -- -D warnings` | OK |
| `check_freeze.py` | "C03 freeze consistent: 28 runs, 9.87 estimated node-hours, no new threshold" |
| `test_c03_reviews` and `test_voronoi_cartesian_remap` | 11 pass, 1 error. The error is the existing `test_project_real_independently_reviewed_moving_endpoint`, which needs REANA sample files (`sample-native.json`). Phase 0 does not run it. |
| `f02_targets.py` sphere and `tube_z` at 8³ and 16³ | Complete. The widest sphere component at 8³ is 4.75e-9 (the limit is 1e-7). |
| `check_projected_controls.py` at 8³ | **Passed.** See the details below. |
| `run_c03_case.py`, run end to end on real freeze rows | **Passed.** See the details below. |
| Rest-frame `advection-sphere-n16-rigid` (1024 capped steps), comparing chart-shift signs | See item 6. |
| `review_c03_campaign.py phase1` (`bebb0b8e`) on the local runs | Conservative decision: `phase2_may_start` is false for both fixtures because the staging runs are absent. The boost passed. |

**Phase 0 controls at 8³:**
- All 16 fixture and frame controls passed: initial review, restart identity, stitched budgets and a binding cap.
- All 8 fail-closed rejections passed.
- The fixed blast cells equal the default-profile export byte for byte.
- Minimum `cfl/dt`: blast 8.86, vortex 6.01–6.67, advection 1.384.
- Vortex target deviation is 1.5e-10 of the field scale.

**End-to-end runs with `run_c03_case.py`:**
- `advection-sphere-n8-fixed` and `advection-sphere-n8-rigid` each ran as 3 segments (200, 200 and 112 steps). The partial stitches passed and the final stitch passed with 512 capped steps.
- `blast-n16-fixed` and `blast-n16-boost-b1` each ran 256 capped steps plus 1 shorter final step, with minimum `cfl/dt` 1.675.
- `review_c03_boost.py` passed: largest gated value 7.5e-13 against the 1e-8 limit, geometry 3.4e-13.

## 1. `m2c-c03-initial.rs` with `--projected-initial-v1`

**a. Methods and initializer: OK.**
- `projected_methods()` (`m2c-c03-initial.rs:33-39`) sets `CompactCellAverages` and `MeshScaledResidual`; everything else is `..CoupledMethods3::default()`.
- The defaults are `LinearUpwind` and `Topological` (`moving3.rs`).
- Initialization goes through `PeriodicMhd3::from_conserved_integrals_with_projected_field` (`:324-349`).
- This matches C02 `m2c-alfven.rs:1219-1223`.

**b. Targets: OK.**
- **Blast.** The target is `model.mean_field`, which is 10(1,0,1)/√2 (`:235`), with zero seed (`:174`). The defect is exactly zero, so the increment is zero. The control confirms the 512 fixed-blast `CELL` rows equal the default export byte for byte.
- **Vortex.** For B_x, the y-average of sin 2πy over width h is sin(2πy_c)·sinc(πh); the code uses `sinc(0.5*TAU*width)` (`:239`). For B_y, the x-average of sin 4πx is sin(4πx_c)·sinc(2πh); the code uses `sinc(TAU*width)` (`:240`). The scale is 1/√(4π).
  - The independent Python target (`review_c03_initial.expected`) agrees to within `LOCAL_LIMIT` in the energy check.
  - The projected field reaches it to 1.5e-10 of the field scale.
  - The seed A_z = (2cos 2πy + cos 4πx)/(4π)^{3/2} curls to the registered field.
- **Advection.** The targets come from the `--targets` file by `CellId` (`:244-247`), with fail-closed field and mesh checks (`:306-312`).

**c. Energy: OK.**
- `conserved[4] += 0.5 * V * |target|²` is applied after the frame shift (`:338-339`).
- The magnetic energy is frame-invariant.

**d. Frames: OK.**
- **Rigid-rest.**
  - `frame_shift = -u` (`:98`).
  - Generator velocity is `u + (-u) = 0`, exactly (`:107-110`).
  - Fluid is `shift_frame(q, s)` (`:338`), and `reference_velocity += s` (`:321-323`).
  - This is the same as C02 `m2c-alfven.rs:1104-1128,1145-1151,1211-1215`, where the boost is `-translation`, generators get `velocity+boost`, and `reference_velocity += boost`.
- **Boosts.** b1 = (2,−1,1/2) and b2 = (10,7,−3) are applied as generator velocity b, fluid +b and reference velocity +b (`:89-90,99,106`).
- **Galilean transform.** `shift_frame` (`:119-131`) gives m′ = m + Ms and E′ = E + s·m + M|s|²/2. This is the exact transform of the cell integrals.
- **Runtime checks.** The mean fluid velocity in the rest frame is exactly FLOW−u. The boost comparison closes to 7.5e-13.

**e. Checkpoint identity: OK.**
- The tag differs by profile (`:561-566`).
- The identity digest binds fixture, n, motion (and therefore frame), end, cap and audit, plus the target digest for the projected profile (`:568-581`). Restore compares all of these and also checks both operators (`:583-596`).
- The controls confirm that a default-profile resume of a projected checkpoint, and a projected resume in another frame, both fail closed.
- A resume with a different target file is rejected by the digest. This is verified statically, not by a control (see N6).

**f. Clock: OK.**
- `dt = cap.min(limit).min(end - start)` with `cap = end / cap_count` (`:689,737`).
- `cap_count` comes from the freeze row through `run_c03_case.arguments`. It is 16N, 96N or 64N, and `check_freeze.py:128` ties `cap_count` to `cap_per_axis*n`.

## 2. `m2c_c03/advection.rs`: OK

**Potentials** (`advection.rs:47-74`) match `COMPACT_FIELDS.md` and `compact_field.point`:
- A0 is 1e-3.
- Sphere: R = 0.2, direction (1,2,3)/√14, A0(1−q)₊⁴; zero at q ≥ 1.
- `tube_z`: R = 0.3, A0(R²−r²)/(R+r), the F02 rationalized form; r is transverse (x, y) only; zero at r ≥ R.
- Nearest image: `v − floor(v+½)` about ½, the same as F02.

**Fixture:** FLOW is (1, ½, −¼) (`:15`), with ρ = p = 1 and γ = 5/3 (`m2c-c03-initial.rs:198-207`).

**Target-file parser** (`:86-135`):
- Requires the schema, field and n header.
- Requires exactly n³ canonical `CELL` rows in order, each with three 16-digit binary64 words checked for finiteness.
- Requires a closing `END n³`, no trailing lines and a final newline.
- The file's SHA-256 is bound into headers and checkpoints.
- The Python writer (`f02_targets.target_text`) and reader (`load_targets`) use the same canonical ordering, i → (i%n, i/n%n, i/n²), as `cartesian_sites`.

**Target order check:** the point curl at the centres matches the targets: L1 4.5e-5 against 1.0e-4 with x and z transposed at 8³, and 1.1e-5 against 9.0e-5 at 16³.

Nits are N4 and N5.

## 3. `stitch_segments.py`: OK

**Checkpoint envelope** (`:38-39,85-118`):
- Version `0x4D32_4333_0000_000B` (MESH_SCALED_RESIDUAL_FORMAT), followed by method words `(0x…05 CompactCellAverages, 0x…01 Topological, 0 LinearUpwind)`.
- This matches the native writer (`checkpoint.rs:196-208`).
- The prefix is metadata plus 15 floats, the same as before. The checkpoint identity encoding (`:68-82`) mirrors `Encoder::bytes`, including the target digest.
- All real checkpoints in the controls and end-to-end runs verified.

**Binding cap** (`:194-201`, called for predictor rows at `:226-227`):
- Every step must have `dt == cap`, except a final step with `dt < cap` that ends at T.
- `read_stage` already requires `dt == min(cap, cfl, T−t)`, and the predictor and corrector clocks must match.
- `minimum_cfl_to_dt` and `capped_steps` are recorded. See N3 on "every stage".

**Divergence** (`:189-192,255-258`):
- r = (3V/4π)^{1/3}; the term is r·div/(|B_cell| + 1e-12·B_scale), with |B| from the cell's own field (`data[9:12]`).
- It is reduced as a volume-weighted RMS for all three operators.
- The column indices match the 29-word endpoint `CELL` record.

**Partial mode** (`:309-366`):
- Every segment must be unfinished and the endpoint absent.
- All stage checks still raise.
- The schema is `openmhd-c03-partial-chain-v1`.

**Limits:** `BUDGET_LIMIT` 1e-10, `MEAN_LIMIT` 1e-9, `GCL_LIMIT` 1e-12 (also the terminal unit volume), `PROJECTION_LIMIT` 1e-9 and `DIVERGENCE_FLOOR` 1e-12. All are the frozen constants.

## 4. `voronoi_cartesian_remap.py`: OK

**Signs:**
- `project` translates the overlap tables, or the fallback polygons, by `u·t` (`:142,181`, `:196`).
- `laboratory_state` (`:165-173`) applies m + Mu and E + u·m + M|u|²/2.
- In the rest frame the fluid velocity is v_lab − u, so this gives the laboratory state. The translation is +u·t because the laboratory mesh moved by +u·t.
- The rigid blast therefore ends centred at ½ in the laboratory frame, which is what the CT comparison and the central inversion need.

**Frame check.** `c03_origin` (`:244-271`) accepts only `fixed` and `rigid-rest` projected exports with the label `-`. It checks the `FRAME` row (u, then −u), and boosts are rejected.

**Pipeline.** `main` passes the velocity and the snapshot time (`:310`). The new unit test checks exact whole-bin translation and the transform for both the product path and the polygon path.

## 5. `review_c03_boost.py`: OK

- **Matching:** cells are matched by owner at t = 0 (initial exports) and t = T (final snapshots), requiring identical key sets.
- **Geometry:** `|pos′ + w′ − b·t − pos − w|` is checked using the winding (`:65-67`), together with relative volume and centroid offsets, against `LOCAL_LIMIT` 2e-11.
- **Inverse transform:** `undo_boost` (`:32-36`) applies p − Mb and E − b·p + M|b|²/2.
- **Scales** (`:46-55`) come from the base run at t = 0:
  - mean density;
  - volume-weighted mean pressure;
  - mean total-energy density;
  - ρ̄·√(γp̄/ρ̄) for momentum;
  - `field_scale` for B.
- **Limits:** 1e-8 (`BOOST_LIMIT`) on every group. For `tube_z` the limit is 1e-3 on the magnetic field only (`:104-106`).
- **Same case:** the base and the boost must agree on threads, cap, build and targets.
- **Real run:** the 16³ blast b1 pair passed at 7.5e-13.

`LOOP_LIMIT` is a new local constant; see N7.

## 6. `review_c03_advection.py` and `f02_targets.py`: OK

**Chart shift.** The evaluator uses `origin = center(t) − chart_shift` (`m2c_compact_mesh.py:36`). The reviewer passes `u·T` for `rigid-rest` and 0 for `fixed` (`review_c03_advection.py:48-50`).
- In the rest frame the field centre at T is ½ + (FLOW−u)T = center(T) − uT, so the sign is right.
- This is the same convention F02 used for comoving meshes (`shift = FLOW`).

**Measured check, 16³ rest frame:**

| Chart shift | L1 error |
| --- | --- |
| +u·T (used) | 1.043e-4 |
| −u·T | 1.678e-4 |
| 0 | 1.678e-4 |

The wrong shifts give an error equal to the sum of the two norms. The |B|² centroid of the evolved field is (0.980, 0.236, 0.136), against the expected (0, 0.25, 0.125).

**Ladder rule.** `ladder_trend` and `magnetic_error` are imported unchanged from `compact_diagnostics`. The endpoint cells are checked to be the canonical Cartesian cells.

The interpretability finding is N2.

## 7. Runner, Slurm and Phase 0: OK

- **`run_c03_case.py`:** each of the 28 rows maps to the right command. Fixed rows go to `fixed`, rest-frame rows to `rigid-rest`, laboratory boosts to `boost-b1` or `boost-b2`, and advection fixtures to `FIXTURE:field`. The exact `repr` endpoint and `cap_count` come from the freeze. This is covered by `test_c03_reviews`.
- **`run.sbatch`:** under `set -euo pipefail`, a failed segment (`status=$(…)` returns nonzero) or a failed or partial stitch (exit 3) ends the job before the next `sbatch`. Only `continue` resubmits, and a `STOP` file halts the chain. Advection IDs resolve to `targets/{field}-{n}/targets.txt`.
- **`launch.py`:** the vortex 64³ rows run as 3 segments of 2049 steps under a 16:21:00 limit, which covers 6144 capped steps plus 1 shorter final step. All other rows run as 1 segment of `cap_count+1` steps.
- **`phase0.sbatch`** runs, in order:
  - the pinned rustc check;
  - `fmt --check`;
  - strict Clippy (`-D warnings`) on both examples;
  - the build;
  - the byte-identity check of the rebuilt `m2c-alfven` against the archived C02 `result.json` `stdout_sha256` for fixed and rest-frame rigid runs, standing and travelling, at 8³ and 16³ (args from `case.json`, matching the archive records);
  - the F02 targets at 8³, 16³ and 32³;
  - the 8³ controls;
  - the named remap tests and `test_c03_reviews`.

  The library has changed since C02 source `63e37d09` (30 non-example files under `crates/`), so this identity check is required. It uses `m2c-alfven` built from the C03 source, which is the only way to replay C02 waves.

The finding is N1. Nits are N8 and N9.

## 8. `bebb0b8e`: phase reducers

**Phase 1** (`review_c03_campaign.py:80-127`):
- The margin is read from the freeze (`minimum_cfl_to_dt_margin`, 1.25).
- A missing or failed 32³ staging run counts as a margin failure, so it stops all of Phase 2, which is conservative.
- The decision for each fixture requires that fixture's n16 and n32 fixed runs to have passed physically.
- The boost and ladder reviewers are called with the correct arguments.
- `run_status` treats `stitched.json` as passing. This is correct because the stitcher writes it only on success; failures go to `*-failure.json`.

**Dependency reading.** The reducer treats the 64³ runs as depending on the 16³ and 32³ fixed runs of their own fixture. Boost failures and the advection rest-frame runs do not stop them. This is a reasonable reading of "stops the runs that depend on it", but it is not written in the freeze; record it in the Phase 1 report.

**Phase 2** (`:149-205`):
- The divergence gate is `face_limited` ≤ the frozen 0.1 for each fixture.
- The snapshot extraction feeds the rest-frame-aware remap.
- `case.json` matches `read_reference`:
  - comparison n 16 and levels 32, 64 and 128;
  - the CT cycles in `ct_tables_newton.txt` (597, 1290, 2744 and 333, 702, 1467) equal those in `reference_accuracy_v1.json`;
  - the `{bytes, sha256}` pins have the same format, so wrong tables fail closed.
- `review_c03_fields.py --reference-accuracy` applies the registered limits, including the blast central inversion.
- `review.sbatch` adds `c03/athena` to `PYTHONPATH` for `reference.pin`.

The CT table paths on Newton could not be checked here; their pins will. Findings are N1 (launch side), N10 and N11.

## Findings

No blocking findings.

### Non-blocking

**N1. `launch.py` cannot enforce the Phase 1 stop decision.**
- **Where:** `benchmarks/m2/c03/slurm/launch.py:27-31,43-44`, together with `review_c03_campaign.py:111-115` (`bebb0b8e`).
- **Problem:** `launch.py phase2` always submits all four 64³ rows (it asserts 4). It never reads `reviews/phase1.json`.
- **Failure scenario:** suppose the vortex 32³ staging run fails positivity while the blast passes. Then `phase2_may_start` is `{blast: true, vortex: false}`. The only launcher still starts both vortex 64³ runs, about 16 node-hours against the stop rule, unless the operator bypasses it by hand. A staging margin below 1.25 is likewise not enforced at launch.
- **Fix:** before Phase 2, have `launch.py phase2` require `reviews/phase1.json` with `staging_margins_passed`, and submit only the rows whose fixture is `true`.

**N2. The ladder review omits the initial projection misfit, which is about the size of the 8³ error.**
- **Where:** `benchmarks/m2/c03/review_c03_advection.py:52-56`.
- **Problem:** the ladder record does not carry the t = 0 projection misfit of each level. That misfit is recorded only in each run's `stitched.json` under `physical.initial` (`target_l1_over_scale`, `max_target_deviation_over_scale`).
- **Measured misfit:** at 8³ the two screened projections leave the sphere field with L1 misfit **1.33e-4**, which is 1.9 times the target's own L1 (6.98e-5); the largest cell misfit is 0.85 of the field scale. At 16³ it is 1.23e-5. For `tube_z` it is 3.86e-5 at 8³ and 2.93e-5 at 16³. The target ordering was checked and is correct.
- **Failure scenario:** the measured endpoint error at 8³ is 1.13e-4 (fixed) and 1.12e-4 (rest frame). This is close to the initial misfit, so E₈, and with it the frozen ½log₂(E₈/E₃₂), partly measures initialization rather than transport. A sphere pass or fail could not be read correctly from the ladder record alone. The frozen rule stays as it is.
- **Fix:** add each level's initial misfit to the ladder JSON and the final report.
- **Note:** the local 16³ rest-frame sphere kept only 22% of its |B|² and had E₁₆ = 1.04e-4, close to E₈. The sphere ladder is therefore likely to fail its order check. That would be a result, not a defect.

**N3. The CFL margin is measured at the start of each step only.**
- **Where:** `m2c-c03-initial.rs:736,742-776` and `stitch_segments.py:194-201`.
- **Problem:** both `STAGE` rows of a step print the same start-of-step `limit`. `minimum_cfl_to_dt` is therefore the margin at each step's start state, which is every accepted corrector state. The CFL limit at the predicted state is not recorded.
- **Failure scenario:** the freeze asks for Δt_CFL/Δt ≥ 1.25 "on every stage". The rule itself is the old-stage limit, and the certified predictor rejects CFL violations, so the evidence is consistent. A reader could still take the recorded margin to cover predictor states.
- **Fix:** state this interpretation in the Phase 1 report.

### Nits

**N4. Non-canonical hex accepted.** `advection.rs:116-119`: `u64::from_str_radix` accepts a leading `+` and uppercase hex. A non-canonical word such as `+000000000000000` would parse. The file digest still binds the exact bytes.

**N5. Seed potential in binary64.** `advection.rs:47-74`: the seed potential is evaluated in binary64, while F02 evaluates the point potential in exact rationals. They differ by about 1 ulp of 1e-3. This only affects the seed, which the projection then corrects.

**N6. No resume control with a different target file.** `check_projected_controls.py:109-139` has no control for a resume with a different target file. The identity digest covers it statically (`m2c-c03-initial.rs:577-579`).

**N7. `LOOP_LIMIT` not tied to the freeze.** `review_c03_boost.py:28`: `LOOP_LIMIT` is a new constant that `check_freeze.py` does not compare with the freeze (`check_freeze.py:89-91` hard-codes 1e-3 instead).

**N8. Reviewers trust the case for cap, threads and end.**
- `review_c03_advection.py:35-36`, `review_c03_boost.py:87-93` and `stitch_segments.py:313-319` do not compare `cap_count`, `threads` or `end` with `freeze_v1.json`.
- They rely on `run_c03_case.py` building `case.json` from the freeze. A hand-built `case.json` with another cap would pass review.

**N9. Operational edges in the runner and Phase 0.**
- `run_c03_case.py:114` raises `KeyError` on a failed segment record, which has no `finished` key. This still fails closed.
- `run.sbatch:41` does not append to `jobs.log` when a segment fails.
- `"${targets[@]}"` under `set -u` needs bash ≥ 4.4.
- `phase0.sbatch` does not run `check_freeze.py` or `cargo test`, and `advection.rs` has no Rust unit test. The Python controls cover it end to end.

**N10. Reducer reruns and stale outputs** (`bebb0b8e`).
- `review_c03_campaign.py:72-77` silently reuses an existing output file when the reviewer subprocess fails (the reviewers open with `"x"`), which can hide a crash.
- `phase1.json` and `phase2.json` are written with `"x"` (`:123,202`), so a Phase 1 reduction run too early must be deleted before the next run.
- The printed `failed` list (`:125`) also includes incomplete runs.

**N11. Phase 2 reduction robustness** (`bebb0b8e`).
- `review_c03_campaign.py:173-174`: a remap failure (`check=True`) aborts the reduction for every row.
- A half-written `inputs/` directory is reused on the next run (`:171`).
- The rows in `phase2.json` have no combined `passed` field covering physical, divergence and accuracy (`:194-201`).

## Verdict

**Approve with non-blocking findings.**

The driver, frames, targets, checkpoint identity, clock, stitcher, remap, boost and ladder reviewers, runner and Phase 0 script implement the frozen plan exactly. No threshold, cap, endpoint or fixture differs from `freeze_v1.json`.

Fix N1 before Phase 2 is launched, or have the operator follow `phase1.json` explicitly. N2 and N3 should be recorded in the Phase 1 and final reports.

---

## Disposition (author, after the review)

The review above is reproduced as written by the independent reviewer (a
separate Claude worker; the first Codex worker stopped at its usage limit).
The fixes below are in the commit that follows `bebb0b8e`. Phase 0 was rerun
on Newton on that commit before Phase 1.

| Finding | Disposition |
| --- | --- |
| N1 launch ignores the Phase 1 decision | Fixed. `launch.py phase2` reads `reviews/phase1.json`: no 64^3 row starts unless both staging margins passed, and a fixture starts only if its own 16^3 and 32^3 staging runs passed. Unit-tested. |
| N2 initial projection misfit | Fixed. Each ladder level records `initial_projection_misfit` (absolute L1, L1 over the field scale, largest cell deviation). The Phase 1 and final reports state it next to E_n. The frozen ladder rule is unchanged. |
| N3 start-of-step CFL margin | Recorded. `minimum_cfl_to_dt` is the old-stage (start-of-step) CFL limit over the step size, which is the frozen clock rule; the certified predictor rejects any CFL violation at the predicted state. The reports say so. |
| N4 non-canonical hex | Fixed. The target parser accepts only 16 lowercase hex digits; a new control (`noncanonical_target_word`) checks that the driver rejects them. |
| N5 binary64 seed | No change. Only the seed potential, which the projection then corrects. |
| N6 resume with other targets | Fixed. New control `other_targets_resume`: a sphere checkpoint resumed with a target file one ulp away fails closed. |
| N7 `LOOP_LIMIT` | Fixed. `review_c03_boost.py` reads every boost limit and the geometry tolerance from `freeze_v1.json` and checks them against `BOOST_LIMIT` and `LOCAL_LIMIT`. |
| N8 case trusted | Fixed. Every reviewed run must be a single `freeze_v1.json` row with its frozen threads, cap and endpoint, and no audit. |
| N9 runner edges | Fixed. A failed segment record stops the chain explicitly, and `jobs.log` records failed segments. Newton runs bash 5. |
| N10 reducer reruns | Fixed. Reviewer outputs are removed before each call, phase summaries are rewritten, and incomplete runs are listed apart from failed ones. |
| N11 Phase 2 robustness | Fixed. A remap failure is recorded for its row only; inputs are built aside and renamed; each row has a combined `passed`. |
