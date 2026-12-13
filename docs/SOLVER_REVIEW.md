# How close is OpenMHD-RS to the moving-mesh paper?

Review of [main at 4b28fa13](https://github.com/arm2arm/openmhd-rs-/tree/4b28fa13ce6e40949d78d58c4911cbbcb298ae51)
and [draft #100 at aaf0eafd](https://github.com/arm2arm/openmhd-rs-/pull/100), 11 December 2026 UTC.
The 13 December update includes the local Drift, TreePM, first crossing and moving-clock measurements.
The comparison uses [Springel, Mayer & Pakmor, v1](https://arxiv.org/abs/2609.35989v1)
and the [equation and stencil map](PAPER_IMPLEMENTATION_SPEC.md). The evidence below
separates results on main, branch experiments and the changes in this review.

**Keep the Rust solver. Make an accurate, conservative 3D solution the next milestone.**
The project still evolves a vector potential on Voronoi cells and uses one moving-face
Riemann flux for both gas neighbours. Several central numerical choices have changed
since the paper specification. A reproducing executable must name its profile, and
every comparison needs to say which profile ran. Neither the successful regular waves
nor agreement between MPI ranks validates the shock solution.

For the subsequent C03 recovery, measured planar motion, current
milestone status and implementation order, see the
[development review](DEVELOPMENT_STATUS.md). The pressure-blend analysis
below describes the original comparison and its historical candidates.

## What changed on this branch

Verification completed on REANA on 12 December 2026 UTC. Each row describes
the source actually run. Numerical controls are small and independently
scheduled. No accepted profile, CI default or scientific limit changed.

| Change and source | Observed result | Remaining limit |
| --- | --- | --- |
| [Peano–Hilbert ownership](M3_CURVE_COMPARISON.md), `85c82313` | All 16 distributed results matched six serial controls byte for byte. Of 54 jittered cell assignments, 47 changed rank. | One node. The spatial curve is optional and Morton remains the default. |
| [Time-bin weighting](../crates/mhd-parallel/src/time_bins.rs), `4523bf87` | All six controls matched. Forecast peak/mean fell from 1.731 to 1.017 for Hilbert on the clustered 64-cell case. | Forecast events only. Communication slightly increased. There is no distributed subcycling result here. |
| [Fixed-mesh MHD impulse](../benchmarks/gravity/gas-blob/MAGNETIC.md), `ca54ba59` | 22/22 paired checks, two kick tests and byte-identical unmagnetized outputs. Core mass rose 6.403% relative to the stationary control. | One fixed periodic resolution, total-energy closure, global time. |
| [Compact full HLLD weight](../benchmarks/m2/c03/HLLD_CONTROL.md), `90a45ad6` | 17 workflows matched the original and literal-weight controls, with exact restart and rejection of the wrong profile. | Two steps at 8³, fixed and rigid-rest. The separate 64³ experiment below is still outside this branch. |
| [Face test inputs](CI_SPEEDUP.md#face-covariance-investigation-11-december-2026-utc), `560e6189` and `d21be0ac` | All 31 core tests passed in debug, release and test optimization levels 1 and 3. | Two optimized test failures were retained with argument traces. Their compiler-level cause remains open. |

[Build commands, workflow IDs and test counts](../tests/reference/rust_mhd_review/verification.json)
cover Rust 1.85.1, formatting and strict Clippy for the workspace. The two
default-profile `cargo test --workspace --locked` runs each passed 813 at
`85c82313` and `560e6189`. The latest Rust source, `d21be0ac`, passed
815 using test optimization level 1 with overflow checks and debug assertions
enabled, plus `--no-fail-fast`. The only inventory additions were the two bin
tests. All ten ignored mesh-motion tests passed separately on the release
build. The updated 3D face restart regression also passed separately in debug.
The standalone MPI builds passed formatting, strict Clippy and release linking.
The 13 M0 algebra checks, independent packet integrity and C03 freeze checks
passed. These runs do not establish the performance criterion for changing CI.

## Findings in priority order

### 1. The pressure blend is the strongest lead on the vortex error

[The M2 decision](../tests/reference/m2_close/not-passed-20261209/m2-close.json)
records six missed gates. In [C03](../benchmarks/m2/c03/RESULTS.md), both 64³ blast
frames and the fixed 64³ vortex missed all twelve field comparisons and the magnetic
spectrum. The original rigid-rest vortex lost positive pressure at time 0.1774.
The sphere order lower bounds were 0.642 and 0.679 against 1.8.
These are different failure modes.

In [the coupled stage](../crates/mhd-vector-pot/src/moving3/stage.rs), each cell
takes the smallest adjacent pressure ratio, with ratios bounded above by one. The
face weight is the cube of the smaller of its two cell ratios. Even a perfectly
admissible HLLD fan can therefore acquire an HLL contribution from a pressure jump
on a different face. This changes both gas and induction. The fallback in
[the face solver](../crates/mhd-core/src/lib.rs) for an inadmissible HLLD state
is a separate decision.

A recent local experiment on branch `arm2arm/c03-vortex-ct128-gap` at
`bce7329c` materially changes the recommendation for
[#105](https://github.com/arm2arm/openmhd-rs-/issues/105). Its archived fixed,
projected-initial, global-step vortex uses 64³ cells, a 1/6144 cap, time 1,
and a common 16³ comparison grid against the pinned Athena++ CT128 endpoint.

| Fixed case | CT128 checks passed | Magnetic vector L1 | Spectrum L1 |
| --- | ---: | ---: | ---: |
| Historical C03 | 0/13 | 0.067535 | 0.005064 |
| Full HLLD weight, job 1662 | 13/13 | 0.034453 | 0.001363 |
| Gas-only directional van Leer, job 1663 | 0/13 | 0.081145 | 0.007266 |
| Frozen maximum | | 0.053875 | 0.003334 |

The full-weight run kept the original signal-weighted face completion and HLL
fallback. Initial jumps were unchanged, with 749,536 blended faces switching to
HLLD. The minimum stage pressure was 0.000329. The largest stage budget residual
was 8.98e−14. This is a strong single-fixture result. It cannot change the
historical verdict or establish stability in the other frame. The experiment is
outside the reviewed GitHub main and uses a separately patched executable.
Its local evidence can be read with

```sh
git show bce7329c:benchmarks/m2/c03/issue105/pr97/verified-endpoints/README.md
```

The SHA-256 of the companion `summary.json` is
`0842b300c071e5b4b87020a30438629efe325a5cda15ebbe2d8779d433d9d85c`.
Preserve that series and review the patches before adoption. Keep the M1 profile
and defaults intact. The new [full-weight integration check](../benchmarks/m2/c03/HLLD_CONTROL.md)
gives the compact face method distinct output and checkpoint identities.
Before carrying this result to larger cases, match the 64³ control's
initial jumps, branch counts and short prefix. Then check rigid-rest positivity
through the old failure, both blast frames, shock tubes and boosts before
expensive refinement. Report the raw energy ledger even when entropy is enabled.

### 2. Positive pressure and conserved total energy require separate checks

The [opt-in entropy closure](../crates/mhd-vector-pot/src/dual_energy.rs) takes a
cold threshold of 0.1 times generator-relative kinetic plus magnetic energy and a
compressive shock threshold of Mach 1.1. These are engineering choices. Section
4.7 describes low plasma beta at both endpoints and a bound on the maximum
Riemann Mach number. The paper does not supply the two numerical thresholds there.

The [replacement vortices](../benchmarks/m2/dual_energy/RESULTS.md#accelerated-64³-vortex-results)
both reached time 1. Including the energy added by the closure, maximum raw stage
residuals were 1.473e−4 and 1.085e−3 against 1e−10. Subtracting the recorded
injection gives 8.65e−14 and 5.45e−14. That verifies accounting. Both runs still
missed all thirteen CT128 limits. Do not silently replace the raw budget with
the corrected one.

### 3. Motion, reconstruction and adaptation have different evidence

| Paper requirement | Rust implementation and boundary of the evidence |
| --- | --- |
| Cell-centred A, cleaning scalar, smoothed auxiliary velocity, prescribed mean flux | [General endpoint reference](VECTOR_POTENTIAL_REFERENCE.md) and [3D stage](../crates/mhd-vector-pot/src/moving3/stage.rs). The auxiliary origin and gauge frame must survive restart. [M1](../tests/reference/m1_final_acceptance/acceptance.json) accepts only the named iterative quadratic Heun profile on single-process periodic fixed or rigid 2.5D. |
| Section 5.1 centroid least-squares curl and endpoint prediction | [Static point operators](../crates/mhd-vector-pot/src/operators3.rs) and [coupled 3D magnetic stage](../crates/mhd-vector-pot/src/moving3/magnetic.rs) are distinct. The coupled path builds a shared-face cell-average curl plus mean field, and [screens the curl-rate defect](../crates/mhd-vector-pot/src/moving3/projection.rs) against a finite-volume induction target. Compact conserved traces, projected initialization, re-evaluated Heun slopes and the screened correction are project choices. |
| One oriented moving-face solve, opposite extensive updates | [Face reconstruction and flux scatter](../crates/mhd-vector-pot/src/moving3/stage.rs) and [physical face ledger](galaxy/M2C_PHYSICAL_FACE_LEDGER.md). A common normal field and signal-weighted face completion are explicit choices. Density and pressure recovery can switch compact traces back to limited linear. A stage budget can close even when the solution is too diffusive. |
| Moving mesh, changing neighbours | [M2c scope](galaxy/M2C_GATE_STATUS.md) includes prescribed motion, transient faces, kinematic F01/F02, a coupled uniform state, four regular wave families and 16 boost pairs. Jittered and deforming waves, further boosts and general state-dependent topology changes still need qualification. |
| Section 5.3 refinement and derefinement | [Synchronized 3D implementation](../benchmarks/m4/adaptation/RESULTS.md) uses seeded conflict resolution, farthest vertices, conservative single-site overlap, a free intercept at the new centroid and Jacobian shifts for survivors. The project transfers the cleaning scalar with the same rule as A. [#13](https://github.com/arm2arm/openmhd-rs-/issues/13) still needs longer nonlinear comparisons. |

The independent [divergence measurements](../crates/mhd-vector-pot/src/operators3.rs)
are the trace of the unrestricted linear least-squares gradient of cell B,
the signed sum of face area times normal component of the two-cell arithmetic
mean divided by volume, and the same face sum using averaged component-limited
traces. Keep all three. Global periodic cancellation and a small projection
residual do not bound local divergence. For the [sphere](../benchmarks/m2/c03/SPHERE_INVESTIGATION.md),
isolate the diffusive A transport using the qualified characteristic transport
as a control, then repeat the coupled ladder under a new freeze.

### 4. Individual timesteps and moving volumes

The integrated [moving update](../benchmarks/m4/moving-bins/METHOD.md)
uses a private smooth trajectory, a conservative time integral for
each face and common-time reconstruction of A and the scalar.
Each tick rebuilds the actual geometry and checks swept volumes.
A one-bin window takes the synchronous path. The [four-level, boost,
time-refinement and restart controls](../benchmarks/m4/moving-bins/RESULTS.md)
pass. The irregular fluid law has short 3D evidence. A transition that
changes face incidence must synchronize and pass a separate event
review. The [smooth 27-cell trial](../benchmarks/m4/moving-bins/RESULTS.md#returning-to-individual-clocks-after-synchronous-review)
verified a withheld review, accepted state and return to individual
clocks with exact restart. A face birth and death between two mixed
windows still need validation.

The following observations about the earlier fixed chart and its
computational cost remain relevant.

[Draft #100](https://github.com/arm2arm/openmhd-rs-/pull/100) has a working
[dyadic scheduler and deferred flux registers](https://github.com/arm2arm/openmhd-rs-/blob/aaf0eafd9b8858b0ded8b13259aaf112583e0744/crates/mhd-vector-pot/src/moving3/local_steps.rs).
A face posts on the faster clock. Signed contributions to mass, three momenta,
energy and entropy are held for the passive cell. The draft uses common-time
midpoint states and still evaluates full stages. Section 5.2 instead describes
cell endpoint rates for A and the scalar, with temporal prediction for passive
neighbours. Quantify that difference, including the cost of the global curl
correction. Keep the fixed calculation chart and rigid mesh-rest transformation
distinct from a deforming mesh.

- [#104](https://github.com/arm2arm/openmhd-rs-/issues/104) retains 3/8 passing
  cap ladders. A lower ceiling can repartition bins without halving actual times.
  The [separate true clock-halving runs](https://github.com/arm2arm/openmhd-rs-/blob/aaf0eafd9b8858b0ded8b13259aaf112583e0744/benchmarks/m4/mhd_local_steps/ISSUE_104_NEWTON.md)
  passed 8/8, reducing the magnetic discrepancy by 16.13–16.36 over two halvings.
- The [64³ comparison](https://github.com/arm2arm/openmhd-rs-/blob/aaf0eafd9b8858b0ded8b13259aaf112583e0744/benchmarks/m4/mhd_local_steps/SCALE_RESULTS.md)
  passed all local-to-global field and spectrum checks, while both missed all
  thirteen CT128 comparisons. Only 18/4,634 and 15/4,724 synchronized intervals
  were mixed. There were 4,657 and 4,803 rejected trials. Measure actual solves,
  mixed intervals, projections and retries on a sustained multirate case before
  claiming speedup or adopting the draft.

On the integrated [Drift 16³ comparison](../benchmarks/m4/drift-steps/README.md#measured-cost-at-comparable-accuracy)
the two mixed schedules committed fewer cells. They nevertheless used
35–38% more Riemann solves than the 128-step controls. At projection
times the [stage calculation](../crates/mhd-vector-pot/src/moving3/stage.rs)
uses the finite-volume induction update on the entire mesh to form
the defect. Omitting inactive face rows without addressing that term
would change the magnetic method.

### 5. MPI ownership is real, but a full 3D step still needs distribution

[The MPI dispatch](../apps/openmhd-mpi/src/main.rs) covers meshing, single-epoch
3D operators, 2.5D evolution, comparison kernels and direct gravity.
[Transport](../apps/openmhd-mpi/src/transport.rs) keeps MPI on the initializing
thread and uses a Rayon team per rank. Sparse exchange covers selected rows.
Geometry catalogues and some stages remain replicated or globally gathered.
The [separate MPI example](../apps/openmhd-mpi/examples/coupled-box-mpi.rs)
now advances synchronized gas and particle trajectories. It distributes
face and short-range work with replicated state and rank-zero PM.
[Newton first crossing](../benchmarks/cosmology/coupled-box/RESULTS.md#two-node-first-crossing)
passed up to 96 ranks. The [moving solver](../benchmarks/m4/moving-bins/RESULTS.md#mpi-and-work)
has since matched pending and endpoint serial checkpoints on both nodes.
Each rank still holds every cell, so distributed storage remains open.
The [adaptive comparison](../benchmarks/m4/adaptation/RESULTS.md#balancing-face-work)
found three idle ranks on the 48-rank restart. The current replicated
Riemann sweep can now divide a single producer's face list at a rank
boundary. Unique IDs fix the order even when the work moves.

This review adds [Peano–Hilbert ownership and time-bin work estimates](M3_CURVE_COMPARISON.md).
Stable IDs determine face ownership, the curve determines which rank holds the
ID, and the scientific accumulation order stays fixed. Time-bin weighting
uses a forecast of the counts of cell closes and face exchanges. It does not
remove the draft's full-stage work or migrate partially synchronized state.

### 6. Gravity has several implementations with different boundaries

| Path | Present scope | Work remaining |
| --- | --- | --- |
| [Direct gravity](../crates/gravity/src/direct.rs) and [KDK](../crates/gravity/src/kdk.rs) | Isolated collisionless pair reference, symmetric impulses, global clock, restart and MPI ownership | A scalable force tree or equivalent, force error versus direct, joint gas and particle source bookkeeping |
| [Cosmological PM](../crates/cosmology/src/mesh.rs) and [block stepping](../crates/cosmology/src/block.rs) | Periodic mesh force, Gaussian split, finer pair kicks in logarithmic scale factor | [C1](C1_PERIODIC_DARK_MATTER.md) matched GADGET-4 power at 0/12 bands at 32³ and 6/12 at 64³. The project's 64³ timestep comparison passed 1/12. [Short-window clocks](../benchmarks/cosmology/nonlinear-clock/RESULTS.md) improve the nonlinear restart. Resolve full force and time convergence before a matched two-species campaign. |
| [Coupled gas and particles](../crates/cosmology/examples/coupled/mod.rs) | Fixed comoving sites and one synchronized clock. The three 64³ + 64³ early growth tests passed. | [First crossing](../benchmarks/cosmology/coupled-box/RESULTS.md#gravitational-work-and-positivity) exposes excess work with velocity kicks and lost pressure with face work. [Plane-symmetric gravity](../benchmarks/cosmology/coupled-box/RESULTS.md#spatial-comparison-at-fixed-softening) reduces the energy error. Central heating fails at 16³ and passes at 32³ with local entropy loss. Test the [measured mass flux and impulse](../benchmarks/cosmology/coupled-box/RESULTS.md#local-heat-loss-during-first-crossing) together. |
| [Adaptive 3D gas and live particles](../benchmarks/m4/adaptation/GRAVITY.md) | Mixed hydro clocks, a shared periodic PM field at fixed scale factor and a restart of both species. Keeping the original quadrature sites suppressed the energy jump at edits. | Fixed sampling limits force resolution. The dense assignment is for small tests. Check spatial error, combined energy drift, independent gravity clocks and reciprocal short-range forces. |
| [Gas blob](../benchmarks/gravity/gas-blob/README.md) and [magnetic extension in this review](../benchmarks/gravity/gas-blob/MAGNETIC.md) | Fixed and [moving periodic 8³ cells](../benchmarks/m4/moving-bins/RESULTS.md#self-gravity), with synchronized particle-mesh half-kicks on either side of the hydro interval. No collisionless matter in the box. | Refine force resolution and dt independently. Check potential energy, frame and mesh dependence, then the coupled collapse problem with its specified boundaries. |

Preserve two further unmerged local experiments. At `cef1e942`,
`benchmarks/gravity/gas-blob-moving-100/ONE_TFF.md` records 32/32 checks
for an unmagnetized product-mesh cloud pair over one free-fall time.
Its limited-linear HLLD diagnostic rejects magnetized states. Reuse its
branch-count instrumentation when comparing the compact vortex method. At
`b889ecf5`, `benchmarks/gravity/gas-blob-evrard/SIX_HOUR_RESULT.md` records
the unstructured pilot through time 0.2. The projected cost stopped escalation
to time 3. The [initial-state audit](../benchmarks/gravity/evrard-audit/README.md)
found a 37.75% deficit in cloud mass inside the target radius when
integrating the cell averages. Retire this setup as a collapse demonstration.
Neither covers a magnetized deforming collapse. The MHD paper
does not determine the project's force boundary, softening or domain split.

## Implementation order and exit conditions

1. **Preserve the 28-case Drift recovery** under [#9](https://github.com/arm2arm/openmhd-rs-/issues/9)
   and #105. The [recovery decision](../tests/reference/m2_c03_recovery/bdeda42e1f/outcome.json)
   covers the regular fixed and rigid-rest cases. Complete the jittered
   and deforming wave ladders and the missing stage records.
2. **Finish the single-rank clock and adaptation contracts** under
   [#14](https://github.com/arm2arm/openmhd-rs-/issues/14) and #13. Compare actual
   equal-clock and mixed-clock steps on longer fluid-driven paths. Keep the
   pending restart and rejected predictor regressions. Extend the synchronized
   split and merge checks to sustained adaptation. Preserve total gas
   integrals, periodic mean field and smooth magnetic accuracy.
3. **Distribute state across ranks** under
   [#10](https://github.com/arm2arm/openmhd-rs-/issues/10). Retain the
   synchronized fixed-grid comparisons. Compare every stage to one rank
   before allowing motion. Exchange geometry, primitive and reconstruction data, A, scalar,
   auxiliary state and projection contributions. Next add advertised times,
   rates and pending face registers. Repartition at synchronization and restart
   on a different rank count. Include a self face, an empty rank, a periodic
   crossing and a transient face. Measure peak memory per rank, forecast error,
   communication bytes and per-stage wall time on multiple nodes under
   [#12](https://github.com/arm2arm/openmhd-rs-/issues/12).
4. **Combine gravity and MHD** under [#15](https://github.com/arm2arm/openmhd-rs-/issues/15)
   after the core tests. Use the direct force as an independent small-system
   reference. Test reciprocal gas and particle impulses, work versus changes in
   gravitational potential energy, asynchronous force updates and collapse.
   Retain separate acceptance for isolated and periodic boundaries.
5. **Publish the evidence** under [#16](https://github.com/arm2arm/openmhd-rs-/issues/16).
   Keep cosmology, discs, star formation and the merger as downstream scientific
   applications. They cannot establish solver accuracy by themselves.

Use the [execution policy](REANA.md) for new tests. Run short preflights before
longer campaigns, keep independent cases separate, and retain every failed
decision. The changes here do not modify an accepted profile or relax a limit.
