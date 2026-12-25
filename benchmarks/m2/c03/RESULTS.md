# C03 results: 3D field advection, blast and vortex (8–9 December 2026)

C03 ran as frozen in [FREEZE.md](FREEZE.md), with no change to any limit,
cap or run. All 28 runs were on Newton under user `arm2arm`, in the campaign
folder `c03-campaign-20261208-a02`. One owner-approved diagnostic replay of
the failed rigid vortex ran outside the plan and changes no verdict. The scope is
`openmhd-c03-regular-fixed-rigid-projected-initial-v1`: regular fixed and
rigidly moving meshes with `compact-cell-averages-projected-initial-v1`.

[Machine-readable verdicts and archive](../../../tests/reference/m2c_c03_initial/c03-campaign-20261208-a02/verification.json) ·
[Sphere investigation](SPHERE_INVESTIGATION.md) ·
[Driver](../../../crates/mhd-vector-pot/examples/m2c-c03-initial.rs) ·
[Phase reducer](review_c03_campaign.py)

## Verdicts against the frozen limits

**C03 fails.** Staging, stage budgets, geometric conservation, projection,
mean field, uniform boosts, the `tube_z` advection ladder, divergence,
blast inversion and fixed-mesh positivity pass. Six gates fail against
their frozen limits:

- the sphere advection order;
- the blast $64^3$ accuracy and spectrum;
- the fixed vortex $64^3$ accuracy and spectrum;
- the rigid rest vortex positivity.

No limit changed, no run was repeated and no run was added to the plan.

| Gate | Frozen limit | Measured | Verdict |
| --- | --- | --- | --- |
| Phase 0: build, `fmt`, strict Clippy, C02 identity, $8^3$ controls | All pass | All pass | Pass |
| Phase 1 stage budgets, mean field, GCL, projection (24 runs) | $10^{-10}$, $10^{-9}$, $10^{-12}$, $10^{-9}$ | $6.8\times10^{-14}$, $2.0\times10^{-14}$, $2.8\times10^{-13}$, $1.0\times10^{-11}$ | Pass |
| Phase 1 positivity | $\rho,P>0$ at every stage | Minimum pressure 0.00503 ($32^3$ vortex) | Pass |
| Staging margin, $32^3$ blast and vortex | $\ge1.25$ | 1.667 and 1.494 | Pass |
| Uniform boosts at $16^3$ (8 runs) | $10^{-8}$; `tube_z` field $10^{-3}$ | $\le7.5\times10^{-13}$ | Pass |
| Field advection, `tube_z` ladder, fixed and rigid | Strict decrease | 0.223 → 0.100 → 0.067; 0.218 → 0.091 → 0.065 | Pass |
| Field advection, sphere ladder, fixed and rigid | Order lower bound $\ge1.8$ | 0.642 and 0.679 | **Fail** |
| Blast $64^3$ stages and divergence, fixed and rigid | As Phase 1; divergence $\le0.1$ | Budgets $\le9.8\times10^{-14}$; divergence $2.7\times10^{-4}$ | Pass |
| Blast $64^3$ common-grid accuracy, 12 fields | CT $64^3\to128^3$ plus half-CFL difference | 1.36–1.78 (fixed) and 1.29–1.67 (rigid) times the limit | **Fail** |
| Blast $64^3$ spectrum | $\le0.0247$ | 0.0400 and 0.0377 | **Fail** |
| Blast $64^3$ central inversion | Registered | $\le0.023$ of the limit | Pass |
| Vortex $64^3$ rigid rest, positivity | $\rho,P>0$ at every stage | Pressure lost in step 1092, $t=0.1774$; run stopped | **Fail** (no accuracy verdict) |
| Vortex $64^3$ fixed, stages, positivity and divergence | As Phase 1; $\rho,P>0$; divergence $\le0.1$ | Budgets $\le8.7\times10^{-14}$; minimum pressure $7.8\times10^{-4}$; divergence 0.017 | Pass |
| Vortex $64^3$ fixed, common-grid accuracy, 12 fields | CT $64^3\to128^3$ plus half-CFL difference | 1.09–1.35 times the limit | **Fail** |
| Vortex $64^3$ fixed, spectrum | $\le0.00333$ | 0.00506 | **Fail** |

On 8 December 2026 the owner decided that C03 records the sphere gate as a
failure and narrows its claim. **The field-advection claim rests on the
`tube_z` ladder only.** No $64^3$ sphere run, characteristic transport or
new fixture was added, and the freeze and limits are unchanged.

## Configuration and provenance

| Item | Value |
| --- | --- |
| Source | `dea3a7c4` (PR #87, merged at `4030df90`) |
| Executables | `m2c-c03-initial` `a0a0370d…`, `m2c-alfven` `3a703450…` (rustc 1.85.1 on Newton) |
| Profile | `CompactCellAverages` faces, `MeshScaledResidual` correction, `LinearUpwind` potential transport, `Topological` curl; projected initial field |
| Clock | $\Delta t=\min(T/(cN),\ \Delta t_\mathrm{CFL},\ T-t)$ with $c$ = 16 (blast), 96 (vortex), 64 (advection) |
| Frames | Fixed; rigid in the mesh rest frame, generator velocity $(1/2,-1/4,1/8)$; joint boosts $(2,-1,1/2)$ and $(10,7,-3)$ in the laboratory frame |
| Machine | Newton partition `pilot`, one process per run, 4 threads at $\le32^3$ and 8 threads at $64^3$ |
| Units | Ideal MHD code units with $\mu_0=1$, $\gamma=5/3$, binary64 |

## Phase 0: driver, review and controls

The driver gained the frozen profile, the rest-frame rigid motion, the joint
boosts and the advection fixture. An independent source review approved
it with no blocking findings. [Review and dispositions](PHASE0_REVIEW.md)

Newton job 1518 built both examples. It passed `cargo fmt --check` and
`cargo clippy -D warnings` on both. The C02 executable reproduced all eight
archived C02 regular fixed and rigid standing and travelling periods at
$8^3$ and $16^3$ with byte-identical native output. The $8^3$ controls passed
16 cases, covering the initial review, checkpoint restart and stitched stage
budgets for each fixture and motion. They also covered 10 rejections, for
example a resume into another frame or with other targets, and a
non-canonical target word.

## Phase 1: staging, field advection and boosts (jobs 1519–1543)

All 24 runs finished. Every accepted predictor and corrector stage passed
positivity and the frozen budgets. The stage maxima were:

<!-- replay: python3 tables.py stages -->

| Check | Largest value | Run | Limit |
| --- | ---: | --- | ---: |
| Gas budgets, normalized | $6.8\times10^{-14}$ | `tube_z` $32^3$ rigid | $10^{-10}$ |
| Mean field over field scale | $2.0\times10^{-14}$ | blast $32^3$ | $10^{-9}$ |
| Geometric conservation | $2.8\times10^{-13}$ | vortex $16^3$ boost $b_1$ | $10^{-12}$ |
| Projection residual | $1.0\times10^{-11}$ | vortex $16^3$ boost $b_1$ | $10^{-9}$ |
| Minimum density, pressure | 0.0326, 0.00503 | vortex $32^3$ | $>0$ |

**Staging margins.** The smallest ratio of the CFL limit to the accepted
step was 1.667 for the $32^3$ blast and 1.494 for the $32^3$ vortex,
against 1.25. Every step except the final shorter one used the cap, so
Phase 2 started without a further decision. As review finding N3 records,
the ratio uses the start-of-step (old-stage) limit, which is the frozen
clock rule. The certified predictor separately rejects any CFL violation
at the predicted state, and none occurred.

**Uniform boosts at $16^3$.** All eight pass. The largest gated volume-weighted
$L_1$ difference over its scale was:

<!-- replay: python3 tables.py boosts -->

| Fixture | Boost $b_1=(2,-1,1/2)$ | Boost $b_2=(10,7,-3)$ | Limit |
| --- | ---: | ---: | ---: |
| Blast | $7.5\times10^{-13}$ | $5.9\times10^{-13}$ | $10^{-8}$ |
| Vortex | $4.7\times10^{-13}$ | $5.8\times10^{-13}$ | $10^{-8}$ |
| Advected sphere | $2.3\times10^{-15}$ | $3.0\times10^{-14}$ | $10^{-8}$ |
| Advected `tube_z`, magnetic | $1.8\times10^{-15}$ | $1.2\times10^{-14}$ | $10^{-3}$ |

Geometry agreed within $3.4\times10^{-13}$ against $2\times10^{-11}$. The
ungated `tube_z` gas differences were at most $3.0\times10^{-14}$.

**Field-advection ladders.** The F02 rule compares the endpoint cell-average
field with the independent F02 enclosure of the translated analytic field.

<!-- replay: python3 tables.py ladders -->

| Field and frame | $E_8$ | $E_{16}$ | $E_{32}$ | Rule | Verdict |
| --- | ---: | ---: | ---: | --- | --- |
| `tube_z`, fixed | 0.2229 | 0.1000 | 0.0673 | strict decrease | **Pass** |
| `tube_z`, rigid rest | 0.2179 | 0.0914 | 0.0645 | strict decrease | **Pass** |
| Sphere, fixed | 0.1133 | 0.1049 | 0.0465 | order lower bound 0.642 ≥ 1.8 | **Fail** |
| Sphere, rigid rest | 0.1123 | 0.1043 | 0.0438 | order lower bound 0.679 ≥ 1.8 | **Fail** |

Errors are volume-weighted vector $L_1$ norms over $A_0=10^{-3}$. The
initial projection misfit (review finding N2) is 0.133, 0.0123 and 0.0011.
It is larger than the sphere's $E_8$ but small at $16^3$ and $32^3$.
[SPHERE_INVESTIGATION.md](SPHERE_INVESTIGATION.md) traces the failure to
dissipative face-upwind potential transport on a narrow, compact field that
is pre-asymptotic on this ladder. The earlier F02 fixed-mesh results for
non-characteristic transport show the same limit. Advection divergence is
reported only: the face-limited dimensionless RMS was 0.10–0.23.

## Phase 2: blast and vortex at $64^3$ (jobs 1544–1547, 1557 and 1558)

Phase 2 started at 14:36 UTC on 8 December 2026: four single-process runs,
8 threads each. It ended at 11:43 UTC on 9 December 2026, when the fixed
vortex reached $t=1$ after 21.1 hours in three chained segments (jobs 1546,
1557 and 1558).

### Blast (jobs 1544 and 1545)

Both runs finished all 1025 steps by 18:13 UTC (3.6 hours each): 1024
capped steps and one shorter final step. Every accepted stage passed:

<!-- replay: python3 tables.py checks blast-n64-fixed blast-n64-rigid -->

| Check | Fixed | Rigid rest | Limit |
| --- | ---: | ---: | ---: |
| Gas budgets, normalized | $9.8\times10^{-14}$ | $4.7\times10^{-14}$ | $10^{-10}$ |
| Mean field over field scale | $6.4\times10^{-14}$ | $4.5\times10^{-14}$ | $10^{-9}$ |
| Geometric conservation | 0 | 0 | $10^{-12}$ |
| Projection residual | $5.0\times10^{-13}$ | $4.6\times10^{-13}$ | $10^{-9}$ |
| Minimum density, pressure | 0.111, 0.304 | 0.102, 0.304 | $>0$ |
| Smallest CFL limit over step | 1.687 | 1.687 | reported |
| Divergence, face-limited dimensionless RMS | $2.7\times10^{-4}$ | $2.4\times10^{-4}$ | 0.1 |

**The accuracy gate fails in both frames, for all 12 fields.** The 64³
endpoint, conservatively remapped to $16^3$, must lie within the CT
$64^3\to128^3$ difference plus the half-CFL difference of CT128. The
reference is Athena++ HLLE donor-cell CT.

<!-- replay: python3 tables.py blast -->

| Field | Limit | Fixed | Ratio | Rigid rest | Ratio | CT $32^3\to64^3$ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Density | 0.00615 | 0.01021 | 1.66 | 0.00960 | 1.56 | 0.00827 |
| Momentum $x$ (and $z$) | 0.0244 | 0.0434 | 1.78 | 0.0409 | 1.67 | 0.0308 |
| Momentum $y$ | 0.0227 | 0.0324 | 1.42 | 0.0306 | 1.35 | 0.0285 |
| Total energy | 0.350 | 0.600 | 1.72 | 0.575 | 1.64 | 0.350 |
| Gas pressure | 0.149 | 0.230 | 1.54 | 0.224 | 1.50 | 0.190 |
| Gas energy | 0.236 | 0.386 | 1.63 | 0.372 | 1.58 | 0.303 |
| $B_x$ (and $B_z$) | 0.0239 | 0.0330 | 1.38 | 0.0314 | 1.31 | 0.0334 |
| $B_y$ | 0.0121 | 0.0179 | 1.48 | 0.0170 | 1.40 | 0.0151 |
| Field vector | 0.0397 | 0.0557 | 1.40 | 0.0528 | 1.33 | 0.0544 |
| Magnetic energy | 0.319 | 0.434 | 1.36 | 0.411 | 1.29 | 0.441 |

The values are volume-weighted $L_1$ norms on the $16^3$ grid. **The
spectrum gate also fails**: 0.0400 (fixed) and 0.0377 (rigid) against
0.0247. Central inversion passes: the largest error is $4\times10^{-14}$
(fixed) and 0.023 (rigid) of its limit.

**Where the error sits (post hoc, no new run).**
[`diagnose_phase2.py`](diagnose_phase2.py) classifies the $16^3$ cells by the
CT128 state. The hot cavity has pressure above 5 (212 cells). The front is
every other cell whose density or pressure departs from the ambient state
by more than 2% (852 cells). The ambient medium is the other 3032 cells.
Fixed mesh:

<!-- replay: python3 tables.py regions -->

| Field | Share in cavity / front / ambient | C03 error over CT $64\to128$ (cavity / front / ambient) | C03 error over CT $32\to64$ (cavity / front / ambient) |
| --- | --- | --- | --- |
| Field vector | 0.31 / 0.56 / 0.13 | 1.74 / 1.44 / 0.91 | 1.27 / 1.11 / 0.57 |
| Magnetic energy | 0.26 / 0.62 / 0.12 | 1.60 / 1.44 / 0.87 | 1.07 / 1.12 / 0.55 |
| Density | 0.58 / 0.37 / 0.05 | 1.85 / 1.60 / 0.90 | 1.57 / 1.15 / 0.44 |
| Gas pressure | 0.64 / 0.36 / 0.00 | 2.13 / 1.09 / 0.39 | 2.26 / 0.73 / 0.09 |
| Total energy | 0.38 / 0.53 / 0.09 | 2.05 / 1.80 / 0.89 | 2.31 / 2.02 / 0.56 |

- The field error sits mostly at the shock front (56% of the vector error),
  and the gas pressure and density errors mostly in the cavity (64% and 58%).
  In the ambient medium C03 is closer to CT128 than CT64 is.
- At the front the C03 field error is 1.44 times the CT $64\to128$
  difference and 1.11 times the CT $32\to64$ difference. Over the whole box
  it equals the CT $32\to64$ difference (1.02 for the field vector, 0.98 for
  magnetic energy). The gas error is 1.2–1.7 times that difference.
- The C03 minus CT128 difference points along the last CT refinement step
  (CT128 minus CT64), with correlation 0.80–0.90. Its projection
  coefficient is 1.3–1.8. C03 lies beyond CT128 in the direction the CT
  refines: a sharper shell and a hotter cavity, as the figure below shows.
  The rigid rest run gives the same shares and directions within 0.1.

This is consistent with the first-order CT reference approaching C03 from
the diffusive side. But the frozen gate measures the distance to CT128,
and no finer reference exists to test the reading. **It does not change
the verdict: the blast accuracy and spectrum gates fail.**

### Vortex (jobs 1546, 1557 and 1558 fixed; 1547 rigid rest)

**The rigid rest vortex fails positivity.** Segment 0 stopped at 18:20 UTC
in step 1092 ($t=0.1774$), after 3.7 hours, with `primitive state requires
finite values, positive density and pressure`. The last accepted
corrector stage (step 1091) had minimum pressure $7.7\times10^{-4}$. Under
the stop rules the run has no accuracy or divergence verdict and is not
repeated. Phase 1 had no rigid vortex run, only the fixed $16^3$ and $32^3$
runs and the joint boosts, so this was the first rigid rest vortex.

![Minimum vortex pressure per corrector stage](../../../docs/galaxy/results/m2c_c03/vortex-pressure-history.png)

**What the archived histories show (post hoc, no new run).**

- Through step 1072 ($t=0.1744$) the rigid minimum pressure stayed within
  0.15% of the fixed run's. At step 1073 it was 2.1% lower, at step 1076
  13% lower. Over its last ten steps it fell by $1.4\times10^{-3}$ per step,
  against $4\times10^{-5}$ for the fixed run. The minimum density stayed
  within 0.11% of the fixed run's throughout and within $1.3\times10^{-5}$
  at the last step: the collapse is in pressure only.
- It does not follow the fixed runs' resolution trend. At $t=0.17$ the fixed minimum pressures
  are 0.0223 ($16^3$), 0.0237 ($32^3$) and 0.0238 ($64^3$). The $64^3$
  fixed run follows the $32^3$ run within 0.2% to $t=0.18$. The $32^3$ run
  reached its lowest pressure, 0.00504, at $t=0.323$ and the $16^3$ run
  0.0059 at $t=0.290$. The $64^3$ fixed run fell to 0.0041 at $t=0.335$
  and, in a brief dip, to $7.8\times10^{-4}$ at $t=0.618$: the level at
  which the rigid run failed. All three are later, and all stay positive.
- The stage lines carry global minima only, and the segment checkpoints
  only at its end (step 2049). Finding the cell needed the replay below.

**Diagnostic replay (owner-approved, outside the frozen plan).** On
8 December the owner approved one replay of segment 0 to find where the
pressure collapsed. It is not a rerun of the gate. The verdict above
stands, and no limit, configuration or physics changed. The replay used
the registered source plus an opt-in, output-only option of
`m2c-c03-initial`, `--watch COUNT FIRST IDS` (patch `b743ea9e…`,
executable `520ee40a…`). After step FIRST it writes, for the COUNT
lowest-pressure cells, the COUNT largest pressure falls since the last
step, any listed cells, and all their face neighbours:

- the state and the energy split;
- the magnetic ledger;
- the geometry;
- the exchange through each face.

It used job 1547's arguments, mesh, rigid motion and seed on 8 threads
with the same binding ([replay scripts](slurm/replay/),
[analysis](diagnose_rigid_vortex.py)).

- **The option changes only the output.** On an $8^3$ vortex, three runs
  wrote identical traces once the watch lines were removed: the registered
  executable, the new executable, and the new executable with `--watch`.
  The new executable writes the same checkpoint with and without
  `--watch`. Its checkpoints differ from the registered executable's only
  in the 64 bytes that hold the executable fingerprint and the seal digest.
  A restart needs the executable that wrote the checkpoint, so the replay
  first ran to step 1060 with the watch off and wrote its own checkpoint.
  It then resumed from that checkpoint with `--watch 8 1060 -`.
- **The replay reproduced job 1547 exactly.** It matched the trace byte for
  byte: all 2120 stage lines through step 1060, then steps 1061–1091, and
  the same error in step 1092. At every one of the 62 watched stages, the
  watched minimum pressure equals the stage minimum to the bit. For every
  watched cell (801 cell stages), the change in conserved quantities
  equals the sum of its face exchanges to within $7.8\times10^{-15}$.
- **Where it failed.** The failing cell is cell (60, 30, 14). In the mesh
  rest frame its centre is (0.945, 0.477, 0.227), which is
  (0.034, 0.432, 0.249) in the fixed-run frame at $t=0.1776$. It lies in a
  thin column of low-pressure cells along $z$: cells (60, 30, 10–17) and
  (61, 31, 12–17). There the vortex flow crosses the grid diagonally at
  $(-2.0, 1.8, 0)$ relative to the mesh.
- **The pressure drained steadily; nothing broke suddenly.** From step
  1062 to step 1091:
  - the cell's pressure fell from 0.057 to $7.7\times10^{-4}$, by about
    $1.9\times10^{-3}$ per step;
  - its density fell only from 0.190 to 0.159;
  - kinetic energy rose from 84% to 97% of the total;
  - the sonic Mach number relative to the mesh rose from 3.5 to 30.

  Adiabatic expansion over that density change would keep 74% of the
  internal energy. The cell kept 1.4%, and $p/\rho^\gamma$ fell from 0.91
  to 0.017.
- **Which term drove it down.** Per step and per unit volume:

  | Term | Range |
  | --- | --- |
  | Net face flux of total energy | $-1.7$ to $-2.6\times10^{-3}$ |
  | Change in kinetic energy | $+0.9$ to $+1.2\times10^{-3}$ |
  | Change in curl-field magnetic energy | $-0.2$ to $-0.3\times10^{-3}$ |
  | Resulting change in internal energy | $-2.5$ to $-3.2\times10^{-3}$ |

  Internal energy fell from 0.089 to 0.0012. Internal energy is the small
  remainder of total minus kinetic minus magnetic energy, and the face
  fluxes drain it. The falling magnetic energy slightly offsets the loss.
- **Which faces.** The right-hand panel below shows each face's share of
  the change in internal plus magnetic energy, linearised about the cell's
  velocity. The two downwind faces, $-x$ and $+y$, remove
  $4.4$–$4.8\times10^{-3}$ and $2.9$–$3.4\times10^{-3}$ per step. The two
  upwind faces, $+x$ and $-y$, bring in only $2.7$–$2.8\times10^{-3}$ and
  $1.8$–$2.0\times10^{-3}$. The $\pm z$ faces contribute less than
  $10^{-4}$.
- **The break at step 1073 is a handover between cells.** Through step
  1072 the global minimum sat in a slowly varying cell near the vortex
  centre, at (0.477, 0.508, 0.117) in the rest frame. That cell behaved
  like the fixed run. The column then took over the minimum, in turn
  through cell (61, 31, 14) from step 1073, cell (61, 31, 15) from step
  1080 and the failing cell from step 1085. The column's pressure had
  already been falling at least since step 1061.

![Failing cell pressure and face shares in the replay](../../../docs/galaxy/results/m2c_c03/vortex-rigid-replay.png)

**Interpretation.** The failure looks like a truncation effect of the
total-energy update at $64^3$, made worse by the uniform flow through the
mesh. It does not look like a defect in the rigid-motion code path:

- In the rest frame the mesh is static: generator and face velocities are
  zero, and so is the GCL residual.
- The joint boosts, where the fluid and the mesh move together, match the
  fixed runs within $7.5\times10^{-13}$ at $16^3$ (Phase 1).
- The only difference from the fixed run is the uniform flow of
  $-(1/2,-1/4,1/8)$ through the mesh. At the failing cell this flow adds to
  the vortex flow: speed relative to the mesh is 24% higher and kinetic
  energy relative to the mesh 54% higher than in the fixed-run frame.
- Advection through a fixed grid is not Galilean invariant at finite
  resolution, so a larger mesh-relative Mach number means larger truncation
  errors in the small internal-energy remainder.
- The fixed $64^3$ run comes just as close to zero pressure, later. Its
  minimum fell from 0.0067 at $t=0.60$ to $7.8\times10^{-4}$ at $t=0.618$,
  then recovered to 0.009 by $t=0.65$. The positivity margin of this
  profile at $64^3$ is therefore small in both frames. The rigid run lost
  it earlier, where the uniform flow adds to the vortex flow.

One limit on this reading: no per-cell data exists for the fixed run at
the same place, so the two runs are not compared cell by cell.

**What a fix would take.** Every remedy changes the method outside the
frozen profile, so it would need a new freeze and a C03 rerun. The
options:

- a positivity-preserving reconstruction or flux limiter;
- a dual-energy (entropy) update for kinetic-dominated cells;
- a mesh that moves with the local flow, as in Springel, Mayer & Pakmor,
  which removes the mesh-relative Mach number (state-dependent motion is
  outside the C03 scope);
- higher resolution, which narrows the margin but may not remove it.

The replay cost about 0.67 node-hours: 3.8 hours on 8 threads, plus the
build and a first attempt cancelled after 6 minutes.

**The fixed vortex reaches $t=1$ and passes every physical check.** It took
6145 steps (6144 capped and one shorter final step). Every accepted stage
passed:

<!-- replay: python3 tables.py checks vortex-n64-fixed -->

| Check | Fixed | Limit |
| --- | ---: | ---: |
| Gas budgets, normalized | $8.7\times10^{-14}$ | $10^{-10}$ |
| Mean field over field scale | $7.5\times10^{-17}$ | $10^{-9}$ |
| Geometric conservation | 0 | $10^{-12}$ |
| Projection residual | $9.7\times10^{-13}$ | $10^{-9}$ |
| Minimum density, pressure | 0.0289, $7.8\times10^{-4}$ | $>0$ |
| Smallest CFL limit over step | 1.542 | reported |
| Divergence, face-limited dimensionless RMS | 0.0170 | 0.1 |

**The accuracy gate fails for all 12 fields.** The fixed vortex is
1.09–1.35 times the limit. That limit is the CT $64^3\to128^3$ difference
plus the CT128 half-CFL difference. The reference is Athena++ HLLD linear
CT, and the values are volume-weighted $L_1$ norms on the $16^3$ grid.

<!-- replay: python3 tables.py vortex -->

| Field | Limit | Fixed | Ratio | CT $32^3\to64^3$ | Fixed over CT $32\to64$ |
| --- | ---: | ---: | ---: | ---: | ---: |
| Density | 0.01226 | 0.01472 | 1.20 | 0.02551 | 0.58 |
| Momentum $x$ | 0.01497 | 0.01917 | 1.28 | 0.03329 | 0.58 |
| Momentum $y$ | 0.01691 | 0.01880 | 1.11 | 0.03660 | 0.51 |
| Momentum $z$ | 0.00768 | 0.00904 | 1.18 | 0.01207 | 0.75 |
| Total energy | 0.01804 | 0.02276 | 1.26 | 0.03265 | 0.70 |
| Gas pressure | 0.01444 | 0.01595 | 1.10 | 0.02913 | 0.55 |
| Gas energy | 0.01995 | 0.02478 | 1.24 | 0.03953 | 0.63 |
| $B_x$ | 0.03229 | 0.04348 | 1.35 | 0.06309 | 0.69 |
| $B_y$ | 0.03224 | 0.03726 | 1.16 | 0.07499 | 0.50 |
| $B_z$ | 0.01350 | 0.01663 | 1.23 | 0.02154 | 0.77 |
| Field vector | 0.05387 | 0.06753 | 1.25 | 0.1113 | 0.61 |
| Magnetic energy | 0.00966 | 0.01055 | 1.09 | 0.01817 | 0.58 |

**The spectrum gate also fails**: 0.00506 against 0.00333 (1.52 times the
limit).

C03 at $64^3$ is 1.1–1.35 times as far from CT128 as CT64 is. Its distance
is about half to three quarters of the CT $32^3\to64^3$ difference. So
C03 is less accurate than CT at the same resolution, but closer to CT128
than CT at half the resolution would be. Unlike the blast reference, the
vortex reference is second order (HLLD with linear reconstruction). So the
blast reading, a diffusive reference approaching C03, does not carry over,
and no regional analysis was made for the vortex. **The vortex accuracy
and spectrum gates fail.** There is no rigid rest accuracy verdict (see
above).

## Comparison with Springel, Mayer & Pakmor

The source is [arXiv:2609.35989v1](https://arxiv.org/html/2609.35989v1),
read on 8 December 2026. The paper reports no quantitative errors,
convergence orders, divergence values or conservation numbers for these two
tests, so the comparison is qualitative. C03 does not claim to reproduce
the paper's figures or resolutions ([FREEZE.md](FREEZE.md#what-c03-will-not-claim)).

| Item | Springel, Mayer & Pakmor | C03 |
| --- | --- | --- |
| Blast, [§6.7](https://arxiv.org/html/2609.35989v1#S6.SS7) | $B=10(1,0,1)/\sqrt2$; $\rho=1$; $P=100$ inside $R=0.125$, $P=1$ outside; unit box; boundaries not stated | Same material and field, periodic boundaries |
| Blast mesh and output | Moving mesh from a Cartesian $256^3$ start; Fig. 12 shows density, pressure, magnetic and kinetic energy density in the $xz$-plane through the $y$ midpoint at $t=0.02$ | Regular fixed and rigid meshes at $64^3$, $t=0.02$; the same plane is shown below beside Athena++ CT |
| Blast assessment | "An exact quantitative comparison with previous results is not readily possible"; extrema are "very close" to Gardiner & Stone (2008) | Registered common-grid $L_1$ comparison with Athena++ CT at $32^3$–$128^3$ |
| Vortex, [§6.10](https://arxiv.org/html/2609.35989v1#S6.SS10) | Eq. 111 with $\varepsilon=0.2$; $\rho=\gamma^2/4\pi$, $P=\gamma/4\pi$, $\gamma=5/3$; periodic $[0,1]^3$ | Same fixture; the field is the curl of the paper's $A_z$ |
| Vortex mesh and output | Moving mesh from a Cartesian $256^3$ start; Fig. 16 shows magnetic energy density in the $z$ midplane at $t=1$; Figs. 17–18 study the gauge at $t=2$ | Regular fixed and rigid meshes at $64^3$ to $t=1$; the $z$-midplane magnetic energy density is shown below |
| Vortex assessment | "Compares favourably" with Tu et al. (2022) | Registered common-grid $L_1$ comparison with Athena++ CT |
| Galilean invariance | The gauge field $\psi$ "establishes numerical Galilean invariance"; no boost test is run for these problems | Two joint boosts at $16^3$ agree within $7.5\times10^{-13}$ |

### The blast plane of Fig. 12

![Blast at t = 0.02, xz-plane through the y midpoint: C03 64³ fixed, Athena++ CT 128³ restricted to 64³, and their difference](../../../docs/galaxy/results/m2c_c03/blast-midplane.png)

The panels show the quantities and plane of the paper's Fig. 12. C03 and CT
have the same structure. Dense caps sit at both ends of the cavity along
the field direction, and the magnetic energy is raised on the outer shell
across the field. C03 is much sharper than CT128 restricted to $64^3$:

| Quantity in the plane | C03 $64^3$ fixed | CT128 on $64^3$ |
| --- | --- | --- |
| Density | 0.24–2.51 | 0.41–1.80 |
| Gas pressure | 0.37–36.4 | 0.83–24.7 |
| Magnetic energy density | 25.0–65.1 | 28.0–60.6 |
| Kinetic energy density, maximum | 32.2 | 15.5 |

The differences sit on the dense caps and on the inner edge of the
magnetic cavity, with a central pressure peak, as in the regional table
above. The paper gives its extrema only as "very close" to Gardiner and
Stone (2008), without numbers. C03 therefore cannot be placed against the
paper quantitatively.

### The vortex plane of Fig. 16

![Vortex at t = 1, z midplane: C03 64³ fixed, Athena++ CT 128³ restricted to 64³, and their difference](../../../docs/galaxy/results/m2c_c03/vortex-midplane.png)

The panels show magnetic energy density in the $z$ midplane at $t=1$, the
quantity and plane of the paper's Fig. 16, with density below. C03 and CT
have the same large-scale structure: two diagonal magnetic ridges near
(0.25, 0.35) and (0.75, 0.65), and the same low-density channels. C03 has
lower magnetic peaks and less fine structure in the central region. Its
minima of density and pressure are deeper:

| Quantity in the plane | C03 $64^3$ fixed | CT128 on $64^3$ |
| --- | --- | --- |
| Density | 0.066–0.398 | 0.077–0.391 |
| Gas pressure | 0.015–0.425 | 0.029–0.397 |
| Magnetic energy density | 0.0003–0.233 | 0.0012–0.275 |
| Kinetic energy density, maximum | 0.205 | 0.198 |

The paper's assessment is that its result "compares favourably" with Tu
et al. (2022), without numbers. Its mesh moves with the flow from a
$256^3$ start, where C03 uses a fixed $64^3$ mesh. C03 cannot be placed
against the paper quantitatively.

## Cost

Node-hours are thread-hours divided by 48, from each run's segment wall
times.

| Item | Runs | Wall time | Node-hours | Frozen estimate |
| --- | ---: | --- | ---: | ---: |
| Phase 1 | 24 | up to 1.3 h each, 4 threads | 0.70 | 0.6 |
| Blast $64^3$, fixed and rigid | 2 | 3.6 h each, 8 threads | 1.20 | 1.3 |
| Vortex $64^3$ fixed | 1 | 21.1 h, 8 threads | 3.52 | 3.96 |
| Vortex $64^3$ rigid rest (stopped) | 1 | 3.7 h, 8 threads | 0.62 | 3.96 |
| **Frozen plan** | **28** | | **6.05** | **9.87** |
| Phase 0 build and controls | 1 job | 7 min, 16 threads | 0.04 | |
| Diagnostic replay (owner-approved) | 1 | 3.8 h, 8 threads, plus build | 0.67 | |
| **Campaign total** | | | **6.76** | cap about 12 |

The reductions, diagnostic dumps and plane extractions were 2-thread jobs
of a few minutes each and are not counted. Because the rigid vortex
stopped early, the plan used about 3.3 node-hours less than estimated.

## Evidence

The archive is in
[`tests/reference/m2c_c03_initial/c03-campaign-20261208-a02/`](../../../tests/reference/m2c_c03_initial/c03-campaign-20261208-a02/),
following the C02 records:

| File | Contents |
| --- | --- |
| `verification.json` | Gates, frozen limits, measured values and verdicts. It also holds the source commit, executable hashes, job numbers, the authorizations (dispatch, owner and coordinator decisions), the replay record, stitched-trace hashes for every run and the sha256 of each file below |
| `phase1.json`, `phase2.json` | The registered phase reducer's output on Newton (Phase 2 rerun after the fixed vortex finished; the blast rows are unchanged byte for byte) |
| `diagnosis-phase2.json` | Blast regional diagnosis and the vortex history comparison |
| `diagnosis-rigid-vortex.json` | Replay analysis: checks, the failing cell, its history and budget, and per-face shares |
| `evidence.tar.gz` | `phase0-1/`: Phase 0 return codes, identity and controls, launch records, per-run segment records and reviews. `phase2/`: accuracy reviews and inputs, run records, logs and the extracted planes. `diagnosis/`: the $16^3$ common-grid fields and vortex histories. `replay/`: the watch trace, equivalence checks, scripts, patch and hashes |

The stdout traces, checkpoints and snapshots (up to 0.6 GB each) stay on
Newton. Their sha256 values are in `verification.json`. Figures:
[blast plane](../../../docs/galaxy/results/m2c_c03/blast-midplane.png),
[vortex plane](../../../docs/galaxy/results/m2c_c03/vortex-midplane.png),
[vortex pressure history](../../../docs/galaxy/results/m2c_c03/vortex-pressure-history.png),
[rigid vortex replay](../../../docs/galaxy/results/m2c_c03/vortex-rigid-replay.png).
