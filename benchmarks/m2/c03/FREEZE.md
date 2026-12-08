# C03 frozen before execution (8 December 2026)

C03 is the final M2 gate: 3D field advection, the MHD blast and the
Orszag–Tang vortex, with quantitative conservation and uniform-boost tests,
compared with the Springel, Mayer & Pakmor reference (issue #9). On
8 December 2026 the owner decided that C03 runs **within the scoped C02**:
fixed or rigidly moving meshes, the projected-initial-v1 configuration, no
state-dependent motion and no deforming meshes.

This page freezes the scope, configuration, limits and run plan **before any
C03 run**. Nothing has been executed under it. Every limit below comes from an
existing registration. No threshold is new and none is changed. The owner
approves any run of a day or longer before it starts.

[Machine-readable freeze](freeze_v1.json) ·
[Consistency check](check_freeze.py) ·
[Cost calibration](../../../tests/reference/m2c_c03_initial/c03-cost-calibration-20261208/calibration.json) ·
[C02 scoped close](../../../tests/reference/m2c_oblique_wave/m2c-scoped-close-20261208/scoped-close.json)

`python3 benchmarks/m2/c03/check_freeze.py` recomputes every accuracy limit
from the pinned CT reference-uncertainty registration and compares every
physical and boost limit with the constant in the reviewer that enforces it.
CI runs it.

## Scope

The scope is named `openmhd-c03-regular-fixed-rigid-projected-initial-v1`. It
builds on the scoped C02 qualification
`openmhd-c02-regular-fixed-rigid-projected-initial-v1`.

| Item | Frozen choice |
| --- | --- |
| Mesh | Regular Cartesian generators at the cell centres of the periodic unit cube |
| Fixed motion | Generator velocity zero |
| Rigid motion | Generator velocity $(1/2,-1/4,1/8)$, the registered C03 driver value, evolved in the mesh rest frame (`rigid-mesh-rest-v1`) as the scoped C02 rigid families were |
| Uniform boosts | Joint fluid, generator and reference-frame boosts $(2,-1,1/2)$ and $(10,7,-3)$ of the fixed case, in the laboratory frame, at $16^3$ |
| Profile | `compact-cell-averages-projected-initial-v1`: `CompactCellAverages` faces, `MeshScaledResidual` correction, otherwise `CoupledMethods3::default()` |
| Initialization | `PeriodicMhd3::from_conserved_integrals_with_projected_field`: the registered gas integrals plus $V\lvert B_\mathrm{target}\rvert^2/2$, the registered centroid potential as seed, two screened projections onto the analytic cell-average field |
| Executable identity | The C02 scope's executable is `m2c-alfven` (source `63e37d09`, binary `8c2813ee`). The C03 executable may differ from that source only in driver code. Otherwise it must first reproduce the archived C02 regular fixed and rigid $8^3$ and $16^3$ standing and travelling periods with byte-identical native output |
| Clock | The existing C03 driver rule $\Delta t=\min(T/(cN),\ \Delta t_\mathrm{CFL},\ T-t)$, with a cap that binds at every step |
| Cap per axis $c$ | Blast 16, vortex 96, field advection 64 |

The projection targets are the uniform field $10(1,0,1)/\sqrt2$ for the blast,
with zero seed (the projection is then a no-op, and the initial state must
equal the reviewed C03 initial state byte for byte). The vortex uses the exact
Cartesian cell averages of $(-\sin 2\pi y,\ \sin 4\pi x,\ 0)/\sqrt{4\pi}$.
Field advection uses the midpoint of the independent F02 cell-average interval,
whose width is at most $10^{-7}$.

**Why the cap must bind.** With $\Delta t$ equal to the old-stage CFL limit,
the existing driver rejected the vortex at step 1 (`predictor CFL exceeded`)
at $8^3$, $16^3$ and $32^3$. The blast ran with the CFL limit, but its cap
already binds at $c=16$. Each $c$ was chosen so the CFL limit exceeds the cap
by at least 1.25 everywhere. Every accepted step except a shorter final step
must use the cap. The blast and vortex $32^3$ staging runs must also show
$\Delta t_\mathrm{CFL}/\Delta t\ge1.25$ on every stage before the $64^3$ runs
start. If either check fails, the campaign stops and is reported. The cap is
not changed silently.

## Benchmarks

| Benchmark | Initial conditions | End time | Reference | Gate resolutions |
| --- | --- | ---: | --- | --- |
| Blast `periodic-blast-v1` | [Registered fixture](README.md): $\rho=1$, $p=100$ inside radius $1/8$ and 1 outside, $B=10(1,0,1)/\sqrt2$ | 0.02 | Athena++ HLLE donor-cell CT at $32^3$, $64^3$, $128^3$ and $64^3$ at half CFL | $64^3$ fixed and rigid; boosts at $16^3$ |
| Vortex `periodic-orszag-tang-v1` | [Registered fixture](README.md), Eq. 111 with perturbation 0.2 | 1 | Athena++ HLLD linear CT at $32^3$, $64^3$, $128^3$ and $64^3$ at half CFL | $64^3$ fixed and rigid; boosts at $16^3$ |
| Field advection `c03-field-advection-v1` | F02 [sphere and `tube_z` potentials](../advection/COMPACT_FIELDS.md), $A_0=10^{-3}$, zero imposed field, in uniform gas with the C01 values $\rho=p=1$, $\gamma=5/3$, moving with the F02 flow $(1,1/2,-1/4)$ | 1 | Analytic translated cell averages from the independent F02 interval evaluator | $8^3$, $16^3$, $32^3$ fixed and rigid; boosts at $16^3$ |

The advected field is weak (plasma beta at least about $2\times10^4$) but
coupled. As for the M1 coupled loop, the analytic kinematic solution is the
reference.

## Frozen limits

### Every stage of every run

| Check | Limit | Source |
| --- | --- | --- |
| Positivity | density > 0 and pressure > 0 at every accepted predictor and corrector stage | [Stage stitcher](stitch_segments.py) |
| Gas budgets (mass, momentum, energy), normalized | $\le10^{-10}$ | `BUDGET_LIMIT` |
| Mean magnetic field, normalized by the field scale | $\le10^{-9}$ | `MEAN_LIMIT` |
| Geometric conservation residual; terminal unit volume | $\le10^{-12}$ | `GCL_LIMIT` |
| Projection residual | $\le10^{-9}$ | `PROJECTION_LIMIT` |

### Blast and vortex accuracy at $64^3$

These are the [registered reference allowances](reference_accuracy_v1.json),
applied by the existing [accuracy reducer](review_c03_accuracy.py). The
$64^3$ Voronoi endpoint is conservatively remapped to the common $16^3$ grid.
Its absolute volume-weighted $L_1$ difference from the CT $128^3$ endpoint
must not exceed the CT $64^3$-to-$128^3$ spatial difference plus the CT
$64^3$ half-CFL difference, field by field. This applies to the fixed and
rigid runs alike. Values are rounded for display; the reducer uses the full
binary64 limits.

| Fixture | Density | Pressure | Magnetic vector | Total energy | Magnetic energy | Magnetic spectrum |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Blast | 0.006151 | 0.1493 | 0.03971 | 0.3496 | 0.3193 | 0.02469 |
| Vortex | 0.01226 | 0.01444 | 0.05387 | 0.01804 | 0.009661 | 0.003334 |

The momentum components, gas energy and each magnetic component have their
own limits in [freeze_v1.json](freeze_v1.json). The blast also passes central
inversion (odd momentum, even field). Its residual must not exceed the CT
$128^3$ inversion residual plus the field limit.

The blast reference is first-order donor-cell CT. Its own error at $128^3$ is
comparable to the allowance, so the blast comparison is tight. This is a
measured property of the reference. The limit is not changed.

### Field advection ladder

The F02 rule ([`ladder_trend`](../advection/compact_diagnostics.py)) applies to
the cell-average magnetic $L_1$ error intervals at $8^3$, $16^3$ and $32^3$
against the translated analytic field, for each motion.

| Field | Criterion |
| --- | --- |
| Sphere | Lower bound of $\tfrac12\log_2(E_8/E_{32})\ge1.8$ |
| `tube_z` | Each finer upper error bound is below the preceding lower bound |

### Uniform boosts at $16^3$

Each boosted run is compared with its fixed base run, matched by cell ID at
$t=0$ and $t=T$, after removing $bt$ and transforming $p'=p-Mb$ and
$E'=E-b\cdot p+M|b|^2/2$. Geometry must agree within $2\times10^{-11}$.
Volume-weighted $L_1$ differences are normalized by fixed nonzero scales: the
initial mean density, pressure and energy density, $\bar\rho\bar c$ for
momentum and the field scale for $B$.

| Benchmark | Limit | Source |
| --- | ---: | --- |
| Blast, vortex, advected sphere | $10^{-8}$ | `BOOST_LIMIT`; [MESH_3D_SPEC §9](../../../docs/galaxy/MESH_3D_SPEC.md#9-prospective-reana-fixtures-gates-and-dependencies) wave/shock boost |
| Advected `tube_z`, magnetic field only | $10^{-3}$ of the field scale | MESH_3D_SPEC §9 loop boost; gas differences are reported, as for the M1 loop |

### Divergence

For the $64^3$ blast and vortex, the volume-weighted RMS of the dimensionless
limited-face divergence $r\,\nabla\cdot B/(|B|+10^{-12}B_\mathrm{scale})$,
with $r=(3V/4\pi)^{1/3}$, must be at most 0.1. This is the registered M1
vortex value in the dimensionless form of the M0 engineering decisions.
Applying it to the blast reuses that value; no new number is introduced. All
three divergence operators are reported for every run. Advection divergence
is reported only, as registered for F02.

### Reported, not gated

- Vortex symmetry. The reference study registered no residual for it.
- Blast and vortex convergence order. Only the finite CT reference is
  available.
- Advection divergence and level-set topology, as for F02.

## What C03 will not claim

- Equivalence with AREPO or with Springel, Mayer & Pakmor, or reproduction of
  the paper's figures and resolutions.
- Machine-precision magnetic divergence.
- Jittered, deforming, topology-changing or state-dependent meshes.
- Galilean invariance beyond the two registered boosts at $16^3$.
- A convergence order for the blast or vortex.
- Strict C02, strict F01, or B01 beyond its scoped pairs.
- MPI, local timesteps or nonperiodic boundaries.

## Run plan and cost on Newton

Newton's partition `pilot` has two nodes of 48 cores and 360 GB each. Each
run is a single process with one Rayon pool. Costs use the measured per-step
time of the projected-initial operators on regular meshes in the C02
full runs. These were 0.020, 0.175 and 1.58 s per step at $8^3$, $16^3$ and
$32^3$ on 4 threads, and 13.9 s at $64^3$ on 8 threads. A laboratory-frame
$16^3$ step is assumed to take 1.0 s. At $64^3$ the step time barely falls
with more threads (12.35 s at 8, 11.25 s at 16, 10.84 s at 24), so each
$64^3$ run uses 8 threads. Node-hours are wall hours × threads / 48. Reviews
and reductions are extra and small (minutes each, on one or two cores).

### Phase 0: driver and controls (engineering; minutes on Newton)

1. Wire the frozen profile, the rest-frame rigid motion, the joint boost and
   the advection fixture into the C03 driver. Extend the stitcher, the remap
   (rest-frame translation) and the boost reader. Get an independent source
   review.
2. Build on Newton. Run formatting, strict Clippy and the identity check above.
3. Run the $8^3$ controls: initial-state review, checkpoint restart and
   stitched stage budgets for each fixture and motion.

### Phase 1: staging, field advection and boosts (hours)

| Benchmark | Resolution | Runs | Steps each | Threads | Wall time each | Node-hours (all runs) |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| Blast | $16^3$ | fixed (boost base) | 256 | 4 | 45 s | 0.001 |
| Blast | $16^3$ | 2 boosts | 256 | 4 | 4 min | 0.01 |
| Blast | $32^3$ | fixed (staging, margin check) | 512 | 4 | 14 min | 0.02 |
| Vortex | $16^3$ | fixed (boost base) | 1,536 | 4 | 4.5 min | 0.006 |
| Vortex | $16^3$ | 2 boosts | 1,536 | 4 | 26 min | 0.07 |
| Vortex | $32^3$ | fixed (staging, margin check) | 3,072 | 4 | 1.35 h | 0.11 |
| Field advection | $8^3$ | 2 fields × fixed, rigid | 512 | 4 | 10 s | 0.001 |
| Field advection | $16^3$ | 2 fields × fixed, rigid | 1,024 | 4 | 3 min | 0.02 |
| Field advection | $32^3$ | 2 fields × fixed, rigid | 2,048 | 4 | 54 min | 0.30 |
| Field advection | $16^3$ | 2 fields × 2 boosts | 1,024 | 4 | 17 min | 0.10 |

The 24 Phase 1 runs fit on the two nodes at once (96 cores). The wall time
is about 1.5 hours, set by the $32^3$ vortex. Total about 0.6 node-hours.

### Phase 2: accuracy runs at $64^3$ (about one day)

| Benchmark | Runs | Steps each | Threads | Wall time each | Node-hours (both runs) |
| --- | --- | ---: | ---: | ---: | ---: |
| Blast | fixed, rigid | 1,024 | 8 | 4.0 h | 1.3 |
| Vortex | fixed, rigid | 6,144 | 8 | 23.8 h | 7.9 |

The four runs start together after Phase 1 passes. Each uses 32 GB, and
together they use 32 of the 96 cores. Each vortex run is a checkpointed chain
of three segments of about 8 hours with the existing stitcher. The cost
estimate is conservative: the 3-step calibration measured 12.35 s per step,
which would give 21.1 hours.

### Totals and verdict

| Plan | Runs | Node-hours | Wall time |
| --- | ---: | ---: | --- |
| Full plan (Phases 1–2) | 28 | 9.9 | about 25 hours, set by the two $64^3$ vortex runs |
| Without the $64^3$ vortex | 26 | 2.0 | about 5.5 hours |

Everything except the two $64^3$ vortex runs fits in hours. Those two need
**about one day each**, run concurrently. No run needs several days. The
$64^3$ resolution is fixed by the registered CT allowances, so no cheaper
vortex run can meet the accuracy gate. The cap per axis of 96 keeps a
predicted CFL margin of about 1.6–1.75. A cap of 80 (17.6–19.8 hours) would
leave a margin of 1.3–1.45.

**Cheaper option.** Dropping the two rigid $64^3$ runs saves 4.6 node-hours
but no wall time. C03 would then claim fixed-mesh accuracy only, with rigid
motion covered by the rest-frame $32^3$ staging physics and the $16^3$
boosts.

### Stop rules

- A failed physical check (positivity, budget, mean field, GCL, projection)
  in any run stops the dependent runs and is reported. Nothing is rerun with
  changed limits.
- A staging margin below 1.25 stops the campaign before Phase 2.
- Failed accuracy or boost comparisons are reported as failures.

## Calibration (8 December 2026)

The calibrations ran on Newton in `c03-cost-calibration-20261208`, jobs
1507–1515, each under 2 hours. They are calibration only, not C03 evidence.
The C03 driver runs used its default operators, not the C03 configuration.

| Measurement | Result |
| --- | --- |
| Vortex with $\Delta t$ = CFL limit, $8^3$, $16^3$, $32^3$ | Rejected at step 1: `predictor CFL exceeded` (jobs 1508, 1510, 1511) |
| Vortex $16^3$, cap 2,048 | Reached $t=1$ in 2,048 steps (330 s). Smallest CFL limit $1.148\times10^{-3}$ at $t=0.18$, 0.732 of the initial value; margin at least 2.35 |
| Vortex $32^3$, cap 4,096 | Cancelled at $t=0.353$ after 1,445 steps (42 min), past the minimum. Initial CFL limit $7.72\times10^{-4}$; smallest $5.565\times10^{-4}$ at $t=0.24$, 0.721 of the initial value and 2.06 times smaller than at $16^3$. With $c=96$ the margin would be 1.71 |
| Blast $16^3$, cap 256 | Reached $t=0.02$ in 257 steps. The CFL limit stayed at $1.351\times10^{-4}$ (the cleaning bound in the hot gas), margin 1.73 |
| Blast $32^3$, cap 512 | Reached $t=0.02$ in 513 steps (916 s on 8 threads). Margin 1.71 |
| Laboratory-frame rigid, 4 steps | $8^3$ and $16^3$ took 0.5–6.2 s including initialization |
| $64^3$ projected-initial step (C02 executable) | 12.35 s at 8 threads, 11.25 s at 16, 10.84 s at 24; initialization 34, 25 and 22 s |

The $16^3$ to $32^3$ CFL ratio stayed between 1.96 and 2.15 up to $t=0.35$.
Projected to $64^3$, the vortex CFL limit is about $2.6$–$2.85\times10^{-4}$
at its smallest. With $c=96$ the step is $1.63\times10^{-4}$, a margin of
about 1.6–1.75. The vortex minimum pressure fell to 0.0086 at $16^3$ and to
0.0063 at $32^3$ (by $t=0.35$) with the default operators, below the CT
reference's 0.088. Positivity is a real risk,
which the staging runs test first.

## Decisions for the owner

1. Approve the two $64^3$ vortex runs (about one day each, concurrently), or
   choose the cheaper option above.
2. Confirm the cap per axis: 96 for the vortex (80 is about 17% cheaper but
   leaves less margin).
3. Confirm the reuse of the M1 vortex divergence limit (0.1) for the blast.
4. Confirm the field-advection fixture: the F02 sphere and `tube_z` in uniform
   gas with $\rho=p=1$, moving with the F02 flow.
