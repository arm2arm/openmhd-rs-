# C01 coupled stage review

Reviewed the periodic prescribed-motion path at `d1f5b143b88d2319ae89fb449f123b464f847c26`
on 2 December 2026. C01 asks whether uniform magnetized gas remains uniform
when a prescribed Voronoi mesh deforms and changes connectivity. The test
includes a full transient-face path, smooth deformation and oblique-face
exchange controls. The prepared level-8 path uses 69 cells and ends at
$t=0.1$. Its initialization and input preparation have passed on REANA.
The physical release required the scoped F02 qualification and this coupled
stage review.
[Registered C01 gates](MESH_3D_SPEC.md#9-prospective-reana-fixtures-gates-and-dependencies) ·
[Uniform gas and topology fixture](../../benchmarks/m2/events/COUPLED.md#c01-uniform-magnetized-gas-through-a-transient-face).

## Predictor and corrector

The periodic stage rebuild checks the owner catalog, computes the actual
volume and centroid rates, and assembles the shared-face curl and its time
derivative on the endpoint geometry. The old stage forms its induction
target derivative by scattering the completed, oriented face flux and
subtracting $\dot V B$ before division by $V$. The source then subtracts
$\dot C a+C r$ to form the screening defect in S10. The normal operator
coalesces repeated real owners before building the volume-weighted
diagonal. Its active correction uses $\kappa=1$ and checks the true
normal residual after the relative iteration criterion.
[Geometry and stage entry point](../../crates/mhd-vector-pot/src/moving3.rs) ·
[Raw rates and induction defect](../../crates/mhd-vector-pot/src/moving3/stage.rs) ·
[Normal solve](../../crates/mhd-vector-pot/src/moving3/projection.rs).

The Euler predictor uses the old defect and old normal operator. The
predictor potential and gas integrals close on the rebuilt endpoint.
The endpoint Riemann flux, auxiliary field, cleaning source and raw
potential rate use that predictor state. The corrector starts from the
old integrals and old potential, averages the raw rates, solves for the
endpoint half-increment, and adds half the old correction exactly once.
The final rates are rebuilt from the corrected state. Prediction,
correction, CFL checks and ledger capture all precede mutation of the
accepted state. This is the S11–S14 path selected by the event driver.
[Coupled increment and commit](../../crates/mhd-vector-pot/src/moving3.rs) ·
[Event-branch call](../../crates/mhd-vector-pot/src/moving3/event.rs) ·
[Increment specification](MOVING_MHD_STAGE_SPEC.md#6-covariant-rate-residual-and-one-correction-increment-scheme).

## Conservative exchange and geometry

On the start/end face-key union, an absent stage face has zero area and
zero flux. The predictor uses positive old areas in its volume correction
graph. The corrector uses the average of both stage areas. The graph
correction enforces the change of actual rebuilt volume and is applied
once to each integrated face exchange. The predictor samples both old
owners. The corrector samples both old and both predicted owners,
including on a face born at the endpoint. Both stages apply the corrected
exchange with opposite signs to its two owners. Self-images have one
retained ledger record and zero net owner update. The five gas integrals
and the three diagnostic induction exchanges follow the same incidence.
The normalized per-owner volume residual must be at most $10^{-12}$.
[Graph construction and exchange](../../crates/moving-mesh/src/three_d/sweeps.rs) ·
[Independent ledger replay](../../benchmarks/m2/events/review_coupled_branch.py).

The source uses $128\epsilon$ times the component volume/flux scale for
the compatibility check before pinning the multiplier. Section 7 of the
revised stage contract lists $256\epsilon$ for that check. The implemented
value is stricter. Qualification should identify the exact binary and its
guard when comparing outcomes near this limit.
[Compatibility solver](../../crates/moving-mesh/src/three_d/sweeps.rs) ·
[Design constant](MOVING_MHD_STAGE_SPEC.md#7-explicit-qtarget-samples-stages-and-geometry-epochs).

## Evidence and limits

- Initialization, prediction and correction recover positive material and
  enforce the configured periodic mean. The independent event reducer
  reconstructs pressures and means from the actual cell records, rebuilds
  both stage exchanges and verifies the gas budgets, per-owner swept
  volumes and induction targets. The uniform reducer also bounds
  per-cell density, pressure, velocity, field, potential and cleaning
  deviations on both stages. [Uniform reduction](../../benchmarks/m2/events/uniform_flow.py) ·
  [Measured initialization](../../tests/reference/m2_event_initial_states/uniform-69/initial-review.json).
- The prepared binary is pinned to source `60a562b249c36aee221d9912dbec9ebd8e832320`.
  The uploaded source archive, finished build record and actual binary
  match the preparation hashes. In the inspected Rust source set, 73
  files match main and 14 differ. The increment and sweep equations agree.
  Main adds event-clock tagging and refactors the donor helper used by
  the coupled solver. Use the reviewed binary and its matching prepared
  inputs together. A build from main needs its own initialization check.
  [Prepared topology and binary](../../tests/reference/m2_event_initial_states/uniform-69/full-preparation/prepared-topology.json) ·
  [Source and binary audit](../../tests/reference/m2c_compact_fields/20261202-low-dissipation/c01-source-audit.json).
- The event branch takes its prescribed clock and witness knots and
  materializes each cloud from the same macro origin. The reducer checks
  the actual stage times and weights, branch completion and sampled
  transient-face area. Broader claims about arbitrary events and
  state-dependent motion require the full coverage and exchange evidence.
  [Event scope and measured controls](../../benchmarks/m2/events/COUPLED.md) ·
  [Event requirements](MOVING_MHD_STAGE_SPEC.md#9-operational-limited-topologyexchange-controller).
- The uniform packet includes cellwise geometric, raw and projection
  magnetic energy changes and checks their sum against the measured
  magnetic energy change. The finite induction target and the normal
  residual are separately measured. The wider S-PARTITION comparison
  still needs a resolved physical rate mismatch and signed and
  sum-absolute excess magnetic transfers against a refined reference,
  including the positive-pressure magnetic-dominated control.
  [Magnetic and thermal transfer requirements](MOVING_MHD_STAGE_SPEC.md#10-distinct-errors-mean-failure-and-magneticthermal-transfers) ·
  [Stage records](../../crates/mhd-vector-pot/examples/support/event_branch.rs).

The review supports the incremental/GCL design for the prescribed periodic
C01 fixture. The six archived oblique permutations passed on
`054d52864c`. Each checks the 210 oriented faces at both stages and
replays a single face with eight nonzero exchange channels. The largest
normalized analytic rate error was $1.11\times10^{-15}$.
[Exact oblique workflow evidence](../../tests/reference/m2_event_stage_moments/054d52864c/oblique-face-exchange.json).

The smooth uniform fixture records both stages through $t=0.1$ on the
$4^3$ and $8^3$ moving product meshes. Its reviewer reconstructs the
periodic volume and face geometry and replays the swept-volume, gas and
induction ledgers from the accepted states. The C01 release required the
F02 decision, matching binaries and inputs, and independent verdicts for
the smooth and topology-changing uniform trajectories. The
registered C02 wave campaign follows C01.
[Smooth fixture and gates](../../benchmarks/m2/events/COUPLED.md#smooth-prescribed-deformation).

## REANA preflight

The frozen `6cc1ee1285` source passed workspace format and strict Clippy,
release build and test discovery. The independent Python preflight imported
the reviewer and resolved its five source files. The archive retains the
three compiled programs, the six staged smooth selections and the prepared
69-cell topology selection. The physical verdict follows the complete F02
campaign. [Preflight and case manifest](../../tests/reference/m2c_compact_fields/20261202-low-dissipation/c01-smooth-preflight.json) ·
[Build outputs and staged selections](../../tests/reference/m2c_compact_fields/20261202-low-dissipation/c01-smooth-preflight.tar.gz).

All six oblique face permutations passed individually on this build. The
receipt links the exact Rust selector and captured raw output to each
workflow. [Control manifest](../../tests/reference/m2c_compact_fields/20261202-low-dissipation/c01-oblique-controls.json) ·
[Workflow outputs](../../tests/reference/m2c_compact_fields/20261202-low-dissipation/c01-oblique-controls.tar.gz).

## Topology run wall-time continuation

The original 69-cell run reached 146 of its 319 planned intervals at the
30-minute native limit. The wrapper retained 43,858,180 bytes of raw
trajectory and recorded an incomplete native outcome. The separate two-hour
continuation uses the exact same executable, runner and scientific inputs.
Its closure requires the full trajectory to reproduce the original raw prefix
byte for byte and pass a separate review. [Original timeout and verified continuation release](../../tests/reference/m2c_compact_fields/20261202-low-dissipation/c01-topology-walltime-continuation.json).

## Scoped C01 qualification

The six CFL-calibrated smooth trajectories and their independent reviews
passed. They cover 80/160/320 accepted steps at 4³ and 160/320/640 at 8³.
The largest normalized field or material drift was `4.42e-14` and the
largest scaled gas-budget error was `2.59e-16`.

The two-hour continuation reached time 0.1 in all 319 intervals and
reproduced the original 43,858,180-byte partial stream exactly. Its
independent review observed 122 positive stage incidences of the
transient face, including both Heun incidences of the compulsory
witness. Maximum normalized uniform-state drift was `2.97e-15`,
the maximum relative swept-volume residual was `3.57e-15`, and the five
scaled gas budgets were zero at the recorded precision.

The closed decision qualifies the registered periodic uniform-state C01
suite, including the six oblique exchanges. The publication joins the
separately reviewed initial state with the two recorded topology stage
sets. The retained original incomplete run and the passing continuation
have distinct workflow identities. C02 wave convergence and full M2c
validation remain open. [C01 decision](../../tests/reference/m2c_compact_fields/20261202-low-dissipation/c01-uniform-qualification.json) ·
[Independent review and workflow evidence](../../tests/reference/m2c_compact_fields/20261202-low-dissipation/c01-uniform-campaign-evidence.tar.gz) ·
[Complete topology trajectory](../../tests/reference/m2c_compact_fields/20261202-low-dissipation/c01-complete-topology-trace.gz)

### Integrated source check

The Linux build of `0acb61f` on Newton passed formatting, strict Clippy
and release compilation. All six oblique exchanges and the CFL schedule
control passed. The 69-cell initialization reproduced the archived trace
byte for byte. The independent smooth-case reviewer passed the 80-step
replay through time 0.1. Its maximum relative volume residual was
$7.44\times10^{-15}$. Five recorded solver iteration counts differed from
the archived replay. The largest scaled difference among the reported
binary64 words was $8.27\times10^{-12}$.
[Integration receipt](../../tests/reference/m2c_compact_fields/20261202-low-dissipation/c01-merged-source-control-0acb61f.json).
