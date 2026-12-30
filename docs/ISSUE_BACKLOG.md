# OpenMHD-RS development issue backlog

Use the [GitHub Issues tab](https://github.com/arm2arm/openmhd-rs-/issues) to track tasks. This file is a version-controlled map of milestone dependencies and proposed acceptance criteria.

## Seven open issues on 30 December 2026

The GitHub list at 14:23 UTC spans several [roadmap items](ROADMAP.md).
The following links include local results under review.

| Issue | What the latest comparisons leave open |
| --- | --- |
| [#9](https://github.com/arm2arm/openmhd-rs-/issues/9) · 3D MHD | The [Figure 15 rim test](../benchmarks/m2/inclined-tube/recovery/rim-history/README.md) preserved the ordering of the two resolutions but raised three magnetic divergence estimates. Agreement with the published curves remains open. |
| [#66](https://github.com/arm2arm/openmhd-rs-/issues/66) · matched dark matter | The [close-pair clock restarts](../benchmarks/cosmology/nonlinear-clock/softening/histories/crossing-restart/RESULTS.md) reproduce six snapshots. The [halo comparison](../benchmarks/cosmology/nonlinear-clock/softening/histories/matched-objects/RESULTS.md) still gives 35 against 42 in one bin. |
| [#486](https://github.com/arm2arm/openmhd-rs-/issues/486) · magnetic discs | The [static field check](../benchmarks/galaxy/stellar-winds/magnetic/COLUMNS.md) passed. The [48 pc pilots](../benchmarks/galaxy/stellar-winds/magnetic/DAMPING.md) leave a matched damped 40 pc control and magnetic boundary checks open. |
| [#488](https://github.com/arm2arm/openmhd-rs-/issues/488) · maintenance | The [repository and workflow review](MAINTENANCE_REVIEW_20261230.md) identifies archived work, unique histories and outstanding cluster checks. |
| [#492](https://github.com/arm2arm/openmhd-rs-/issues/492) · rotating collapse | A [centered opening kick](../benchmarks/gravity/blob-surface/isolated/projected/stencil/cross/RESULTS.md) raised the minimum closing error on all 256 recorded steps. The combined error, isolated boundary force and outflow still need verification. |
| [#546](https://github.com/arm2arm/openmhd-rs-/issues/546) · UV reionization | [Serial and MPI UV histories](../benchmarks/cosmology/ultraviolet/README.md) include explicit prehistory and matched synthetic controls. Resolve the pressure mismatch and timestep sensitivity and verify physical FG20 execution on an authorized private route. |
| [#547](https://github.com/arm2arm/openmhd-rs-/issues/547) · Cooling tables | [Thermal source controls](../benchmarks/cosmology/cooling-tables/coupled/README.md) exercise primordial tables and hot carbon gas. Enriched low-temperature rates, shielding, star formation and BH fueling need matched validation. |

Both additions belong to [C3](https://github.com/arm2arm/openmhd-rs-/milestone/2).
The [current controls](galaxy/COSMIC_STARS.md#radiation-and-cooling-in-cosmological-runs)
remain reproducible.

## Update on 27 December 2026

[#15](https://github.com/arm2arm/openmhd-rs-/issues/15) closes on a magnetized slab.
[What was asked and measured](../benchmarks/gravity/ISSUE_15.md) lists the limits.
Rotating collapse, outflow and higher contrast continue in
[#492](https://github.com/arm2arm/openmhd-rs-/issues/492).

## Update on 17 December 2026

The [three-level PM comparison](../benchmarks/m4/gravity-clocks/README.md)
extends [#14](https://github.com/arm2arm/openmhd-rs-/issues/14)
and [#15](https://github.com/arm2arm/openmhd-rs-/issues/15).
Short gas and particle runs with different gravitational timesteps
restarted exactly. The [fixed gas cadence comparison](../benchmarks/m4/gravity-clocks/held/README.md)
reduced the gas momentum discrepancy before the change of neighbours.
The improvement persisted through the contact. Next, compare work and
potential energy under independent spatial refinement and test
a changing ownership cut. Track the potential change at edits separately.

## Update on 14 December 2026

The [two-node moving MHD campaign](../benchmarks/m4/moving-bins/owners/scaling/README.md)
supplies the Slurm measurements for [#12](https://github.com/arm2arm/openmhd-rs-/issues/12)
and M5. It covers conservation, divergence, affinity, per-rank timings,
memory and traffic for all 36 trials. Job 2330 reproduced the complete
figure. The separate [#10](https://github.com/arm2arm/openmhd-rs-/issues/10)
geometry work and [#16](https://github.com/arm2arm/openmhd-rs-/issues/16)
release matrix remain open.

## Open issue review on 13 December 2026

The table covers the eleven issues open at review time. It compares
their requested outcomes with evidence on [main at 1106c518](https://github.com/arm2arm/openmhd-rs-/tree/1106c518534c5fc6e62f64f1326b2adba6e3368c).
The older numbered sections below retain their original scope.

After [#122](https://github.com/arm2arm/openmhd-rs-/pull/122) merged,
GitHub closed #73. Ten issues remained open at the next check on
13 December. The [volume and contact comparisons](../benchmarks/m4/adaptation/volume/CONTACT.md)
extend #13–#15. Gravity work through a change in gas density remains open.

| Issue | What the evidence supports | Recommended disposition or next test |
|---|---|---|
| [#73](https://github.com/arm2arm/openmhd-rs-/issues/73) · Two MHD papers | [Formal comparison and code review](MHD_METHOD_COMPARISON.md) traces the evolved variables, gauge, moving faces, discrete divergence, clocks and refinement. | Close with the documentation. Track validation separately. |
| [#104](https://github.com/arm2arm/openmhd-rs-/issues/104) · Wave step ceilings | [All five reversals persist on matched synchronization times](../benchmarks/m4/mhd_local_steps/ISSUE_104.md). Two disappear against finer global references. [True time refinement](../benchmarks/m4/mhd_local_steps/ISSUE_104_NEWTON.md) passes 8/8. | Closed by the owner on 20 December 2026. Preserve each 3/8 historical result and the cap regression. Report convergence separately, through true time refinement (8/8). |
| [#105](https://github.com/arm2arm/openmhd-rs-/issues/105) · 64³ vortex | Drift passes 13/13 frozen comparisons in each chart at 64³ to t = 1, with [global steps](MHD_METHOD_COMPARISON.md#wave-clocks-and-vortex-accuracy) and with [per-cell steps](../benchmarks/m4/drift-steps/scale/RESULTS.md). Both older local and global runs failed 13/13. | Closed on 20 December 2026. Drift remains opt-in. The original failures stay recorded. |
| [#9](https://github.com/arm2arm/openmhd-rs-/issues/9) · 3D MHD | [All six C03 recoveries](../benchmarks/m2/c03/RECOVERY.md#drift-28-case-review) on regular fixed or rigid-rest charts. | Complete the [irregular transport](../benchmarks/m2/advection/EVOLUTION.md) and [full-period gauge](MHD_METHOD_COMPARISON.md#gauge-and-field-preservation) checks. Compare deforming shocks and boosts. |
| [#13](https://github.com/arm2arm/openmhd-rs-/issues/13) · Adaptation | [Synchronized split, merge, A transfer and restart](../benchmarks/m4/adaptation/RESULTS.md) pass short controls. | Compare repeated nonlinear edits against fixed-count motion for divergence, magnetic energy and remap mixing. |
| [#14](https://github.com/arm2arm/openmhd-rs-/issues/14) · Local clocks | [Moving intervals](../benchmarks/m4/moving-bins/RESULTS.md) and [changing contacts](../benchmarks/m4/topology-clocks/RESULTS.md) pass registered comparisons with pending transfers. | Retain #104, measure sustained mixed-bin accuracy and face work, then include independent particle clocks. |
| [#10](https://github.com/arm2arm/openmhd-rs-/issues/10) · MPI | [Peano–Hilbert weighting](M3_CURVE_COMPARISON.md), [sparse halo controls](M3_SPARSE_HALOS.md) and [adaptive restart across ranks](../benchmarks/m4/adaptation/RESULTS.md#two-node-restart-on-96-cores) work in bounded cases. | Distribute state and the correction solve. Check migration with pending flux at a changing rank boundary against serial. |
| [#12](https://github.com/arm2arm/openmhd-rs-/issues/12) · Scaling | [Strong and weak scaling](M3_PARALLEL_RESULTS.md) and [thread comparisons](M3_SINGLE_NODE_EXTENSION.md) cover specific kernels. | Run the coupled Slurm matrix with affinity, per-rank phases including I/O, memory, conservation and divergence at every point. |
| [#15](https://github.com/arm2arm/openmhd-rs-/issues/15) · Self-gravity | [Adaptive moving gas with live particles](../benchmarks/m4/adaptation/GRAVITY.md) passes short periodic checks. | Resolve [two contradictory input values](MHD_METHOD_COMPARISON.md#a-separate-constraint-on-gravity), validate force and gas work, then test isolated gravity with the specified magnetic cloud and equation of state. |
| [#66](https://github.com/arm2arm/openmhd-rs-/issues/66) · GADGET-4 | [64³ nonlinear clock restart](../benchmarks/cosmology/nonlinear-clock/RESULTS.md) works. With shared steps [matched power](C1_PERIODIC_DARK_MATTER.md) passes 6/12 bands. With [adaptive steps](../benchmarks/cosmology/nonlinear-clock/MATCHED.md) it passes 12/12 and both halo bins. The [softening histories](../benchmarks/cosmology/nonlinear-clock/softening/histories/RESULTS.md) missed one of 24 halo counts. | The owner closed the last item of C1 on 2026-12-30 with that failure on record. |
| [#16](https://github.com/arm2arm/openmhd-rs-/issues/16) · Release | [Scoped numerical results](DEVELOPMENT_STATUS.md) and archival references exist. | Publish only after the remaining physics and scaling comparisons have recorded decisions. Include failed cases, provenance and license review. |

[Recheck #104, #105 and the six C03 recoveries](MHD_METHOD_COMPARISON.md#reproduce-this-review)
from committed results without submitting new evolutions.

## M0: numerical specification

1. **[M0] Extract exact vector-potential algorithm from arXiv:2609.35989**
   - Document gauge, A evolution, smooth velocity, cleaning, mean field, discrete curl, exact RK stages with page/equation references.
   - Done: implementation-ready, reviewed equation-to-code traceability matrix.
2. **[M0] Define benchmark reference data and acceptance thresholds**
   - Define reference cases, resolutions, norms, conservation/error budgets and Galilean boosts.
   - Done: reproducible, preregistered acceptance conditions.

## M1: serial baseline

3. **[M1] Bootstrap Rust workspace and CI**
   - Create Cargo workspace, toolchain configuration, fmt/clippy/test workflow and a real tested utility.
   - Done: CI executes reproducible tests.
4. **[M1] Implement conservative ideal-MHD states and face flux**
   - EOS, primitives/conserved, face-frame HLLD, positivity guards and robust fallback.
   - Done: standard Riemann fixtures match references.
5. **[M1] Implement 2D Voronoi geometry and reconstruction**
   - Cell/face geometry, periodicity, orientation, gradients and degeneracy checks.
   - Done: geometric identities and convergence pass.
6. **[M1] Implement vector-potential update and diagnostics**
   - Paper-faithful A update, gauge/cleaning, discrete curl and independent div(B) diagnostics.
   - Done: analytic potential tests and gauge stability pass.
7. **[M1] Run Alfvén-wave and field-loop benchmarks**
   - Quantify convergence and bulk-velocity invariance.
   - Done: scripts generate checked-in error tables and plots.
   - Current evidence: [continuation](M1_COMPLETION_RESULTS.md) and [separate AI review](M1_COMPLETION_AI_REVIEW.md). Full wave measurements retain failed spatial gates and an unresolved N256 comparator boost failure; benchmark execution does not imply full M1 acceptance.

### M1 follow-up reports (created 2026-11-08)

The user requested these reports before pausing development until the next
session planned for 2026-11-09. The user resumed local development that day.
They are linked to #7 and retain its unresolved physical acceptance gates.
No long jobs are restarted. Numerical source and tooling are checkpointed in
`4c5341a`, `76470eb`, `b5bea83` and `5175240`; the archived source versions
remain authoritative for reproducing earlier executions.

| Step | Report | Completion condition |
| --- | --- | --- |
| 1 | [#18 — checkpoint source and evidence](https://github.com/arm2arm/openmhd-rs-/issues/18) | Reviewable commits and immutable reproduction links |
| 2 | [#19 — audit paper-to-code interfaces](https://github.com/arm2arm/openmhd-rs-/issues/19) | Explicit equation map and regressions for identified errors |
| 3 | [#20 — pressure failure in cell 253](https://github.com/arm2arm/openmhd-rs-/issues/20) | Isolated cause and positive, conservative short shocks |
| 4 | [#21 — jittered Bx representation/gate conflict](https://github.com/arm2arm/openmhd-rs-/issues/21) | Verified evidence and explicit scientific disposition |
| 5 | [#22 — bounded regression and validation sequence](https://github.com/arm2arm/openmhd-rs-/issues/22) | Short checks pass before full physical validation |

## M2: 3D moving mesh

8. **[M2] Evaluate and implement dynamic 3D Voronoi mesh**
   - Compare candidate libraries and implement periodic moving geometry.
   - Done: 3D topology-change and geometry regressions pass.
9. **[M2] Match 3D published MHD benchmarks**
   - 3D Orszag–Tang, blast and magnetic field advection.
   - Done: quantitative paper/reference comparison.

## M3: hybrid HPC

10. **[M3] Implement MPI ownership and halo exchange**
    - Space-filling decomposition, global IDs, geometry/state/A/gauge ghost updates.
    - Done: boundary consistency and MPI-rank invariance.
11. **[M3] Implement race-free Rayon parallel kernels**
    - Independent face flux buffering and reductions, parallel gradients and cleaning.
    - Done: 1-thread vs N-thread physical diagnostics agree.
12. **[M3] Establish Slurm strong/weak scaling campaign**
    - Profile geometry/physics/communication and record environment.
    - Done: automated scaling figures with scientific correctness checks.

## M4/M5: advanced features and release

13. **[M4] Implement cell refinement/derefinement and A transfer**
    - Conservative remapping and stable potential reconstruction.
    - The [synchronized 3D benchmark](../benchmarks/m4/adaptation/RESULTS.md)
      checks periodic gas budgets, potential transfer, magnetic energy,
      two spatial resolutions, local clocks and restart.
    - Continue with sustained nonlinear adaptation and distributed storage.
14. **[M4] Implement hierarchical local timesteps**
    - Timestep scheduler, deferred flux and stage/mesh consistency.
    - Done: agreement with global-step reference.
15. **[M4] Implement optional self-gravity and collapse benchmark**
    - Add optional gravity, then reference collapse test with assumptions recorded.
    - Done: reproducible comparison.
16. **[M5] Publish scientific validation and architecture release report**
    - Archive configs, reference metrics, numerical limitations and HPC performance.
    - Done: tagged, reproducible scientific artifact.

## Administrative work before a licensed software release

- Follow the [contribution and review policy](../CONTRIBUTING.md) and update the [license inventory](DEPENDENCIES.md) for changed dependencies or imports.
- Use the [software citation](../CITATION.cff) and add the release tag and artifact-specific notices when preparing a release.
