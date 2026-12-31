# OpenMHD-RS development report

The [later measurements on 30 December](DEVELOPMENT_UPDATE_20261230.md)
extend this snapshot with the live shock and Figure 15 comparisons,
gravity and restart checks, MPI placement and gas growth measurements.

**30 December 2026** · [Public main at 5b40cc8b0](https://github.com/arm2arm/openmhd-rs-/commit/5b40cc8b06660a53361daa44698b92848f70f40a) · [Roadmap](ROADMAP.md) · [Validation](VALIDATION.md)

**The code can run gas, dark matter, stars, star formation, paired winds and one accreting black hole together under MPI.** On the local integration branch, a 32³ expanding box activated four levels of short-range gravity and reproduced the physical records after restarting on twice as many ranks. It used manufactured dense gas and two source steps. A physically validated, magnetized galaxy-formation run from cosmological initial conditions remains a development goal.

| Roadmap decisions | Open items | GitHub issues | Open pull requests |
|---:|---:|---:|---:|
| 132 / 142 | 10 | 5 | 1 |

## 1. What runs together

| Capability | Demonstrated | Remaining work |
|---|---|---|
| Expanding gas and dark matter | The [nonmagnetic box](../benchmarks/cosmology/gas-box/README.md) reached redshift zero at 32³, 64³ and 128³ per species. All five internal endpoint checks passed. | Gas temperatures are resolution dependent. Two external halo measurements miss their limits. |
| Star formation and feedback | [Cooling, star formation, enrichment](galaxy/COSMIC_STARS.md), live stars, thermal feedback and kinetic pairs run on gas owners. | Establish star formation rates and feedback in resolved cosmological haloes. The dense test forces a birth in every cell. |
| Black holes | One gas-funded [K08 black hole](galaxy/COSMIC_BLACK_HOLE.md) activates, accretes, heats gas and participates in gravity. Isolated galaxies separately support growing and merging holes. | A cosmological population requires host finding, reproducible seeding, multiple orbits, mergers and convergence. |
| Adaptive timesteps | [Short particle pairs](../benchmarks/cosmology/particle-blocks/README.md) use the faster partner’s interval. Dark matter and existing stars occupied multiple bins. The sink used one substep in the 32³ case. | Gas follows the Courant limit. Long forces, gas interactions, births and feedback synchronize at outer endpoints. Refinement must preserve reserves. |
| MPI and Rayon | The [source driver](galaxy/COSMIC_MPI.md) partitions gas, dark particles and stars, uses local CPU threads and resumes across layouts. | The combined source run has single-node measurements. Multi-node memory, load imbalance, I/O and scaling still need tests. |
| Magnetic fields | Vector-potential MHD, moving cells, magnetic expansion and short disc trials have separate evidence. | Couple and validate this physics with the expanding source driver. Resolve gauge, divergence, work and shock errors. |

## 2. Latest distributed experiment

The [32³ comparison](../benchmarks/cosmology/wind-mpi/owners/README.md) used 32,768 gas cells and 32,768 dark particles in a periodic 50 comoving Mpc/h cube. The scale factor advanced from 0.01 to 0.010101. The four-rank run wrote a checkpoint after the first step. Eight ranks resumed it with an active black hole.

**The restart reproduced 65,536 stars, 32,766 paired kicks and the same final gas, dark matter, stellar and per-cell reserve records.** Black-hole, wind and birth histories agreed. The maximum relative difference in the floating-point source tables was 2.14 × 10⁻¹³ or less against 10⁻¹¹. The largest relative baryon error was below 5.18 × 10⁻¹³.

| Substeps in the second interval | Dark particles | Existing stars | Black holes |
|---:|---:|---:|---:|
| 1 | 32,488 | 32,518 | 1 |
| 2 | 248 | 224 | 0 |
| 4 | 24 | 26 | 0 |
| 8 | 8 | 0 | 0 |

These are opening counts. Another 32,768 stars were born at the end of the interval. The test used zero ultraviolet radiation, a kinetic fraction of 0.25 and an artificial loading of 10⁸ to make whole-cell kicks affordable. At loading 2 the shorter 16³ control accumulated energy without launching a pair. This experiment provides no estimate of the rate at which matter escapes from a galaxy.

### Performance and reliability

| 32³ on one node | Four MPI ranks | Eight MPI ranks |
|---|---:|---:|
| Entire profiled driver, median | 27.96 s | 16.71 s |
| Time for two source steps, median | 18.17 s | 9.68 s |
| Observed source time range | 18.04–21.80 s | 9.58–16.70 s |
| Three checkpoint saves, median | 1.18 s | 1.82 s |
| Peak memory per process, median of maxima | 131.04 MB | 89.76 MB |
| Sent payload in those steps | 207.47 MB | 295.23 MB |
| Wind pairing, median | 19.58 ms | 23.05 ms |

The [three trials per layout](../benchmarks/cosmology/wind-mpi/owners/repeat/results.json) give a median speedup of **1.67 for the driver and 1.88 for source updates**. Each phase uses its own slowest rank. The source timer excludes setup and file I/O. Jobs could share hardware. Communication increased, including a rise from 25 to 74 offer rounds in the wind phase.

The [per-rank breakdown](../benchmarks/cosmology/wind-mpi/owners/repeat/PROFILE.md) shows that the local cell solves and gravity recalculation took **92.65% to 99.42%** of source time on each run’s slowest source rank. The gravity update accounted for 91.53% of outgoing source data at four ranks and 84.96% at eight. Time spent in peer calls, including waiting, grew from a median 2.86% to 7.99% of total source time summed over ranks. One eight-rank trial reached 37.92%. Timing alone cannot identify the cause of the delay.

A separate [16³ algorithm comparison](../benchmarks/cosmology/wind-mpi/README.md) changed how neighbours agree to launch a pair. Each rank now resolves independent local pairs before exchanging offers. On four ranks the algorithm needed 94 rounds instead of 919. The wind payload fell 88.8% and the total source payload fell 45.8%. Checkpoints at fixed layout matched byte for byte.

![Measured outgoing bytes before and after the local pairing change](../benchmarks/cosmology/wind-mpi/batches/payload.svg)

The [restart preflight](../benchmarks/cosmology/resume-audit/README.md) checks histories and old writer shards before append. All 19 final controls passed, including 14 refusals with unchanged files. An earlier diagnostic was lost during MPI shutdown and remains recorded. Six [stationary controls](../benchmarks/cosmology/resume-audit/stationary/README.md) verified zero initial momentum drift and continued rejection of nonfinite histories. The preflight assumes one writer group on shared storage. It detects inconsistent files and does not repair them.

**Other scaling results have narrower scopes.** The [dark-matter solver](../benchmarks/cosmology/treepm/distributed/README.md) reproduced 512³ steps across layouts on four nodes. The [magnetic wave](../benchmarks/m2/shared-solve/README.md) measured 3.60× going from one to eight nodes at 64³ and 2.47× going from two to eight at 128³. The [96-process gas box](../benchmarks/cosmology/gas-box-ranks/README.md) achieved 64× in a separate nonmagnetic test. None measures the full cosmological source model on a cluster.

## 3. All milestones

Counting the same checklist on [25 December](https://github.com/arm2arm/openmhd-rs-/blob/cb8a0cadc1d5cf2c44f0b51c21d5b8f0089839a4/docs/ROADMAP.md) and 30 December gives 101 and 132 checked items, an increase of **31**. The resulting 93.0% records decisions. Some decisions closed a limited scope while retaining failed tests. The percentage cannot estimate the amount of scientific work or time remaining.

| Milestone | Checked | Open | Evidence and limits |
|---|---:|---:|---|
| M0 · Method | 7/7 | 0 | [Equation map](PAPER_IMPLEMENTATION_SPEC.md) separates source equations from project choices. |
| M1 · Serial reference | 9/9 | 0 | [214 cases and 58 checks](M1_FINAL_OUTPUT_ARCHIVE_REVIEW.md) support the named periodic fixed and rigid 2.5D variant. |
| M2 · 3D moving MHD | 39/39 | 0 | All 12 [prescribed motion families](../benchmarks/m2/deforming-ladder/c4/README.md) passed under the registered rule. Eight failed the stricter raw divergence rule. Gauge, curl, nonlinear and [original C03 failures](../tests/reference/m2_close/not-passed-20261209/m2-close.json) remain relevant. |
| M3 · MPI and Rayon | 16/16 | 0 | Distributed operations and restarts work. The general magnetic path still replicates accepted state, cell measures and swept-volume data. |
| M4 · Adaptation, clocks and gravity | 15/15 | 0 | Linear MRI and the adaptive slab met the scoped requirements. High contrast still causes loss of positivity. |
| M5 · Release | 6/6 | 0 | [Eleven scientific families](M5_RELEASE.md) have offline evidence. The Mac grid discrepancy is retained. Binary distribution and manuscript submission are separate. |
| M6a · Thin discs | 8/10 | 2 | [Twelve turbulent runs](../benchmarks/discs/sheet-turbulence/README.md) put stress within 4.4% of energy balance. Six of 15 mean-Q checks failed. The magnetic series is open. |
| M6b · Stratified discs and dust | 9/10 | 1 | [Dust height](../benchmarks/discs/dust-layers/README.md) changed 32.6% and gas height 17.2% when widening the box. Both exceeded 15%. |
| C1 · Cosmological dark matter | 9/10 | 1 | The matched adaptive case passes. The full clock and softening comparison has a halo-count failure. |
| C2 · Expanding gas and MHD | 14/18 | 4 | Gravity and work, pre-shock heat, magnetic coupling and a matched non-radiative volume remain open. |
| C3 · Galaxy formation | 0/2 | 2 | Validate the coupled sources after C2, then demonstrate resolved galaxy formation and its convergence. |

[PR #541](https://github.com/arm2arm/openmhd-rs-/pull/541) added a first-order retry around cells that would lose their heat. The [longer thin-disc study](https://github.com/arm2arm/openmhd-rs-/blob/5b40cc8b06660a53361daa44698b92848f70f40a/benchmarks/discs/sheet-turbulence/LONG.md) still needs its verdict. The [manuscript](../paper/final/CHANGES.md) is at version 25. Authorship, funding information and final submission checks remain outstanding.

## 4. Scientific comparisons and open issues

### Dark matter and gas

[Issue #66](https://github.com/arm2arm/openmhd-rs-/issues/66) asks for matched cosmological dark matter. The [adaptive 64³ history](../benchmarks/cosmology/nonlinear-clock/MATCHED.md) agreed with GADGET-4 in all 12 power bands within 0.24%. Both halo bins passed their registered limits. The earlier shared-step histories passed only six bands and failed both halo bins. A separate [softening study](../benchmarks/cosmology/nonlinear-clock/softening/histories/RESULTS.md) passed 144 power comparisons but only 23 of 24 halo counts. At ε = 0.02 comoving Mpc/h, the coarse and tighter clocks found 35 and 42 groups. The gap of seven exceeds the limit of 6.48.

The latest follow-up traces two of the seven changes in the 256–511 particle bin. Each pair of groups joins when either the particle mesh clock or the local particle clock is refined alone. Both pairs separate again under joint refinement. The table gives the first distance at which a single connected group contains a strict majority of each original set, in comoving kpc/h. A length below 312.5 gives a join. Different particle links control each transition.

| Original group IDs | Coarse | Mesh only | Local only | Joint |
|---|---:|---:|---:|---:|
| 742 and 234278 | 334.56 | 266.64 | 272.65 | 315.61 |
| 5580 and 1549 | 320.79 | 280.45 | 292.64 | 333.61 |

Across 24 verified workflows the follow-up also tested whether a single change in output time could mimic the result. Moving each particle at its measured final velocity over at most one mesh step cannot join either coarse pair or undo either mesh-only join. A shift of +0.00125 in ln a joins 742 under joint refinement. A shift of −0.0025 separates 5580 under local refinement. A common time shift cannot explain these changes within this linear model. The five smaller crossings and any accumulated trajectory error still need investigation.

The [latest 64³ gas comparison](../benchmarks/cosmology/gas-box/angle/README.md) with AREPO passed five of seven limits at redshift zero. Mean temperature is within 2.3%. The largest halo’s mass differs by **7.0% against 5% allowed**, and its temperature by **10.9% against 10%**. The gas heating problem and the [gravitational work correction](../benchmarks/cosmology/coupled-box/common-viscosity/covariance/RESULTS.md) require separate checks of momentum, force, thermal energy and entropy. In the [moving magnetic expansion control](../benchmarks/cosmology/volume-expansion/magnetic/RESULTS.md), halving the timestep changed the energy defect by only 0.027%.

### Figure 15 and the 3D magnetic benchmarks

[Issue #9](https://github.com/arm2arm/openmhd-rs-/issues/9) remains open. Across 33 matched readings where both printed axial curves are visible, N = 32 lies above N = 16. The project’s Drift history gives that ordering with too little separation. Local and Jump reverse it. The energy curves have the correct ordering with a different separation.

At t = 1/16, the printed axial ratios multiplied by 1,000 are 0.952 and 1.117 for N = 16 and 32. Local gives 0.921 and 0.695. The 33 interpolated readings share printed segments from [Springel, Mayer & Pakmor (2026), Figure 15](https://arxiv.org/abs/2609.35989v1), adapted under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

The new paired comparison held the incoming Local state and predictor fixed. At t = 1/16, switching to Drift reduced the fraction outside the discrete curl’s range from 1.2753% to 0.0516% on N = 16 and from 1.0454% to 0.0292% on N = 32. The fine-minus-coarse axial **rate** remained negative with all three rules. This instantaneous test and the cumulative ordering above measure different things. The two available full states were the start and endpoint. The auxiliary smoothing origin was reconstructed from bulk motion. The initial raw-curl assumption failed its control. The corrected test passed 11 controls, four probes and one comparison on REANA.

![Axial-rate contributions and the part outside the curl range on identical saved Local states](images/progress-20261230/probe.png)

The reciprocal experiment separated the incoming magnetic field from the predictor at t = 1/16. With the Drift face rule the incoming field contributed **+6.939006** on average and the predictor **−0.013906**. The table gives the fine-minus-coarse axial rate per crossing multiplied by 1,000. Local and Jump faces gave negative rates in all four combinations. All 27 workflows verified the short comparison. The cumulative mismatch remains.

| Incoming magnetic field | Drift predictor | Local predictor |
|---|---:|---:|
| Drift | +0.120481 | +0.141989 |
| Local | −6.810923 | −6.804619 |

![Effect of magnetic history and predictor on the Figure 15 axial rates](images/progress-20261230/reciprocal.png)

### Magnetic discs and shock convergence

[Issue #486](https://github.com/arm2arm/openmhd-rs-/issues/486) has progressed beyond the original description. The [corrected column mesh](../benchmarks/galaxy/stellar-winds/magnetic/COLUMNS.md) passed its static field check with zero missing curls and a peak of 0.0998191 μG. Motion and adaptation introduced further failures. Separate [48 pc pilots](../benchmarks/galaxy/stellar-winds/magnetic/DAMPING.md) with force, heat and damping ran for 5 Myr. Magnetic energy grew 23.12% in the thermal case and 19.26% in the kinetic case. A damped 40 pc counterpart, magnetic boundary qualification and a full matched magnetic pair remain outstanding.

In the parallel **gas-only shock diagnostic**, the moving cells were 7.43% and 7.84% too dilute behind the front on two meshes. An exact gas Riemann solve worsened the selected mass error on all six tiles. Replacing just the inner pressure by the known solution restored the direction of the first upstream transfer on every tile and reduced the upstream absolute error by 69.6–81.1%. Replacing the complete inner state reduced it by 95.1–97.2%. Pressure alone overcorrected the wider interval. These fixed-trajectory substitutions locate an error. They do not provide a production correction or establish magnetic shock convergence.

![First reversal of upstream mass transfer in the six recorded shock trajectories](images/progress-20261230/reversal.png)

Twelve follow-up workflows reproduced 129 gas steps and 174,712 boundary evaluations. Across 83,371 matched face pairs the analysis traced how predicted pressure becomes the next opening pressure. The accepted cell update supplied 78.4–79.5% of the absolute contributions to the first change. The cell contains some shocked gas even while its outer face is still upstream. Supplying the exact cell pressure with the existing slope increased upstream error by 9.4–10.5%. Supplying the known face-to-cell pressure ratio cut it by 73.0–83.2% in the main window, then failed the wider comparison on every tile. A live method must recover the face conditions without knowing the exact shock location.

![Pressure changes on the same face and controlled substitutions at the first reversal](images/progress-20261230/handoff.png)

### Rotating magnetic collapse

[Issue #492](https://github.com/arm2arm/openmhd-rs-/issues/492) extends the slab test to rotation and isolated gravity. Eight new 8³ and 16³ trajectories passed their energy and entropy checks. The 16³ field case reached 3.4246 times mean density. No polar core outflow was measured. The boundary force still differs from the intended isolated force. Switching to a centered opening kick raised the minimum closing error in all 256 recorded 8³ steps. The work requirement explained 99.755% of the guide-field error under the earlier half correction. Higher contrast, force consistency and convergence remain unresolved.

### Previous applications and maintenance

The [32,000-element SPH and Lloyd disc comparison](../benchmarks/galaxy/isolated-sph-lloyd/fivefold/README.md) evolved for 288 Myr with local timesteps. It used a fixed halo. In the separate [3D galaxy study](../benchmarks/galaxy/merger-3d/README.md) a live galaxy retained its disc for 1 Gyr and two galaxies merged within 2.5 Gyr at both resolutions, without a magnetic field. Neither is a galaxy formed from cosmological initial conditions.

[Issue #488](https://github.com/arm2arm/openmhd-rs-/issues/488#issuecomment-8188259776) tracks REANA and repository maintenance. All seven needed replacement workflows passed. Three obsolete workflows still require administrator cleanup. The December 27 file quota observation is historical. This review did not cancel jobs, delete branches or change remote state.

## 5. Recommended order of work

1. **Resolve the two external discrepancies in parallel.** Track the particles that form the new halo links through earlier snapshots. Test joint reconstruction of pressure, normal velocity and density at upstream, cut and downstream shock faces over the full interval. Check force accuracy alongside the work budget.
2. **Close the magnetic comparisons.** Compare Drift and Local just before and after the first Local sign reversal at t = 12/1024. For collapse vary both kicks and recompute transport. Then test expanding moving cells for convergence of energy and the independent divergence measures before extending magnetic coupling.
3. **Measure multi-node performance on the active source model.** Repeat the exact physical comparisons across nodes, record memory and wait time by rank, test uneven gas partitions and restart from shared storage. Track both strong scaling at fixed total size and weak scaling at fixed cells per rank.
4. **Demonstrate galaxy formation once the prerequisites pass.** Track matched, sufficiently resolved haloes across mass resolution, softening and clock refinements. Measure cosmic star formation rate density, stellar mass against halo mass, feedback and baryon budgets. Confirm a zoom-in recovers its parent halo and quantify coarse-particle contamination.
5. **Continue disc validation independently.** Complete the long Q study and the magnetic parameter series. Compare stratified turbulent support, dust height, box size and resolution with the prescribed limits.

## 6. Revisions and verification

The public revision includes PR #541. The work below is in local development branches. At 11:42 UTC on 30 December, GitHub listed five open issues and [PR #542](https://github.com/arm2arm/openmhd-rs-/pull/542) updating backlog entries for closed issues #104 and #105. No development branch in this report was pushed or merged into main during this work.

| Branch | Revision used | What to inspect |
|---|---|---|
| `codex/cosmic-integration` | `8d0078eb0` | [Source driver](galaxy/COSMIC_MPI.md), [wind results and commands](../benchmarks/cosmology/wind-mpi/README.md), [32³ and restart evidence](../benchmarks/cosmology/wind-mpi/owners/README.md), [rank profiles](../benchmarks/cosmology/wind-mpi/owners/repeat/PROFILE.md) |
| `codex/cosmic-resume-audit` | `3c13d6532` | [History validation](../benchmarks/cosmology/resume-audit/README.md), incorporated into the local integration branch |
| `codex/figure15-transport` | `1a87adb78` | `benchmarks/m2/inclined-tube/recovery/reciprocal/README.md` and the adjacent `same-state` and `phase` studies |
| `codex/magnetic-shock-convergence` | `cdeb904be` | `benchmarks/galaxy/stellar-winds/magnetic/shock/pressure/README.md` and the adjacent `front`, `planar` and `exchange` studies |
| `codex/cloud-opening-audit` | `41728bcbd` | `benchmarks/gravity/blob-surface/isolated/projected/stencil/cross/RESULTS.md` and the parent study |
| `codex/c1-pm-history-check` | `92d651e9b` | `benchmarks/cosmology/nonlinear-clock/softening/histories/bridges/RESULTS.md` and the endpoint timing checks |

The 32³ performance series used the same executable from `6d7d74ae` throughout. Follow-up guards for impossible last-step launch counts and stationary histories were tested separately. The wind series has 52 initial controls, eight MPI jobs, 12 matcher controls, eight matched repeat jobs, five last-step controls, five owner jobs and six timing and restart jobs. All 96 final receipts verified. The 19 restart-preflight and six stationary controls are separate. Failed first attempts are retained.

Workspace and MPI formatting, workspace Clippy with all targets and features, and strict Linux-target Clippy for the two MPI source examples passed. The native Mac environment lacked an MPI compiler, so the MPI examples used the existing MPICH cross-build setup. The compiler built 113 test executables on both the integration branch and a temporary combined source tree including PR #541 and the latest research code. The Mac linker warned about the large unwind table in the MHD test binary. **The complete workspace test suite was compiled only.** New numerical tests and evolutions ran on REANA in individual workflows. A green workflow certifies execution and evidence checks. Scientific comparisons can still miss a limit.
