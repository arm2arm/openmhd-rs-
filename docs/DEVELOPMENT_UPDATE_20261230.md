# OpenMHD-RS development update

30 December 2026 UTC · [Earlier review of all 142 items](DEVELOPMENT_PROGRESS_20261230.md) · [Roadmap](ROADMAP.md) · [Open issues](ISSUE_BACKLOG.md)

[Later results from five parallel studies](SIMULATION_RESULTS_20261230.md)
cover all 170 completed REANA workflows, including the live gravity
comparison and the MPI checkpoint measurements.

**132 of 142 roadmap decisions are checked.** The ten remaining
decisions cover discs (3), collisionless dark matter (1), expanding
gas and magnetic fields (4) and galaxy formation (2). The number
counts decisions. It cannot predict how long the science will take.

The local MPI source model evolves gas, dark matter, stars, winds
and one black hole together with multiple particle step levels.
The magnetic growth experiment uses a separate synchronized solver.
No run has demonstrated a resolved cosmological galaxy with all
these capabilities operating together.

## What changed in the expanding box?

The [growth comparison](../benchmarks/cosmology/magnetic-expansion/growth/motion/COMPARISON.md)
covers **64 histories** including the failed cases. Each experiment
pairs live gas and dark matter in an expanding universe, with and
without a transverse magnetic field. The first two reconstructions
stopped at 8³. The new product reconstruction passed all 20 cases
at each of two softenings. Each set reproduced 468 checkpoint pairs
exactly. These runs use rectangular cells with planar motion.

![Gas growth error on fixed and moving grids at 8³ against the original two percent limit](../benchmarks/cosmology/magnetic-expansion/growth/motion/growth.svg)

The [smaller softening](../benchmarks/cosmology/magnetic-expansion/growth/motion/half/RESULTS.md)
improved dark growth in all eight 16³ cases. The gas error increased
in every case. The following errors use moving cells with a magnetic
guide, 64 steps and the unsoftened reference.

| Resolution per species | Softening | Gas error | Dark error |
| --- | --- | ---: | ---: |
| 8³ | 1/16 | 1.176% | 0.052% |
| 8³ | 1/32 | 1.800% | 0.171% |
| 16³ | 1/16 | 0.330% | 0.144% |
| 16³ | 1/32 | 0.392% | 0.0063% |

The [opening acceleration](../benchmarks/cosmology/magnetic-expansion/growth/motion/half/force/README.md)
explains the opposite sign at the first kick. With the gas mass at
cell centroids, the contribution from dark particles more than
cancels the increase from gas self-gravity. Integrating just the
gas–dark matter force over the actual initial gas volume restores
the positive sign. At 16³ the response changes from −0.03414
to +0.04594 against +0.04972 in the continuum. At 8³ it reaches
only +0.00468. The volume integral has been checked at the initial
time only. A live test must keep the force, potential, gas work and
opposite particle impulses consistent.

## Time integration and MPI

| Measurement | What it establishes | Outstanding work |
| --- | --- | --- |
| [Close encounters](../benchmarks/cosmology/nonlinear-clock/softening/histories/crossing-clock/RESULTS.md) | Retaining the finer step at a crossing reduced position and momentum differences for all 28 selected pairs. Extra scheduled kicks were 0.058% and 0.040% in the two windows. | The full-box RMS improvement was below 0.5%. Individual errors can increase. The original halo counts pass 23 of 24 comparisons. |
| [Direct gravity restart](../benchmarks/cosmology/nonlinear-clock/softening/histories/crossing-restart/RESULTS.md) | Six later particle files, six clock files and all 110 holds matched. [Repeated crossings](../benchmarks/cosmology/nonlinear-clock/softening/histories/repeated-crossings/RESULTS.md) also preserve release, another justified hold and immediate refinement. | These are short direct-force runs. TreePM and MPI continuation of this specific clock remain open. |
| [One TreePM walk after births](../benchmarks/cosmology/wind-mpi/owners/single-pass/README.md) | The optional policy reduced gravity-refresh traffic by 8.22% on four ranks and 12.51% on eight. Physical results were unchanged, including a four-to-eight restart. | Cost depends on how newly created particles distribute across ranks. |
| [MPI placement and timings](../benchmarks/cosmology/wind-mpi/owners/domains/README.md) | At 32³ the driver took 22.25 s on four ranks and 13.40 s on eight. Saving a checkpoint took 1.29 and 2.14 s respectively. | Each job occupied a single shared-memory group. One observation per layout cannot establish multi-node scaling. |

The [formation history reader](../benchmarks/cosmology/formation-history/README.md)
separates processed gas, returned mass, sampled stars, seeds and
black-hole accretion. The [group catalogue](../benchmarks/cosmology/formation-history/groups/README.md)
assigns baryons to nearby dark matter groups in periodic space.
Neither the cold starts nor the artificial dense controls contain
a resolved host in any of six source checkpoints. Even the dense
32³ case with 65,536 stars has at most one dark particle in each
group. These data cannot measure the stellar mass–halo mass
relation. The reader independently reproduced all seven mass bins
in two clustered dark-only controls, including **35 versus 42**
in the failed 256–511 particle bin.

## Magnetic and disc comparisons

- **Figure 15.** With [live gas feedback](../benchmarks/m2/inclined-tube/recovery/rim-coupled/README.md),
  the final fine-minus-coarse axial difference was +23.443 millionths
  with Local on the rim and −5.064 millionths with Local everywhere.
  Energy loss and translation error fell. All three divergence RMS
  values rose. The [location of that increase](../benchmarks/m2/inclined-tube/recovery/rim-divergence/README.md)
  depends on the operator. On the fine grid the rim accounts for
  79–83% of the limited-face increase. For the least-squares trace
  and arithmetic faces the rim offsets part of the increase elsewhere.
  These two intervals use the known tube radius. Matching the
  published result remains open.
- **Shock.** At [two spacings](../benchmarks/galaxy/stellar-winds/magnetic/shock/subcell/live/clock/timing/motion/feedback/two/README.md)
  the mean central pressure error fell from 0.527% for native gas
  to 0.0511% for Area and 0.0162% for Margin with the correction.
  All twelve entropy comparisons passed on three quiet samples.
  The wide-window instantaneous face-mass discrepancy increased
  from about 0.0002 to 0.0137 for both methods. A time-integrated
  comparison is needed to judge those corrected fluxes. This test
  used gas alone at one resolution.
- **Discs.** The [independent comparison](../benchmarks/discs/matched-width/README.md)
  retained three failed Q checks out of five at 256². Changing the
  box width changed the gas and dust RMS heights by 17.24% and
  32.64%. Both exceed 15%. Dust above half the reference scale
  height accounts for 90.99% of the extra vertical second moment.
- **Rotating collapse.** The [opening kick comparison](../benchmarks/gravity/blob-surface/isolated/projected/stencil/cross/RESULTS.md)
  found higher minimum closing error on all 256 recorded steps
  with a centered opening. The 32³ stop and absence of a demonstrated
  polar outflow remain on record.

## Verification and branch status

The combined local branch is `codex/cosmic-integration`, with code
and data through `a2c812da6`. The workspace and MPI formatting
checks, workspace Clippy and strict Linux Clippy for both MPI source
examples passed. All 113 workspace test programs compiled with
`cargo test --workspace --locked --offline --no-run`. The macOS
linker warned about the compact unwind table size for a test binary.
The Linux cross-linker ignored a deprecated optimization setting.
The full workspace test suite has not been executed. New numerical
runs and focused tests above ran on REANA.

The [first synthetic controls](../benchmarks/cosmology/magnetic-expansion/growth/motion/RESULTS.md)
retain two failed test assumptions. The [cross-build replay](../benchmarks/cosmology/magnetic-expansion/growth/motion/half/REPLAY.md)
also remains failed on 17 writer-specific checkpoint records. Both
executables reproduced their own complete output and all 2,281
physical rows agreed across builds. The first halo replay compared
all groups with retained groups. Both counts are now checked
separately. A staging helper also reran six existing MHD archive
checks unintentionally. All six verified and none enters the counts.

At 13:13 UTC, [main](https://github.com/arm2arm/openmhd-rs-/commit/3fd9374759a7c6e34bb52ccb0d95e339ff80804e)
had five open issues. Separate proposals cover [thin disc density
repairs](https://github.com/arm2arm/openmhd-rs-/pull/543) and
[gravitational work in the AREPO comparison](https://github.com/arm2arm/openmhd-rs-/pull/544).
Neither proposal enters the results above. The [maintenance
inventory](MAINTENANCE_REVIEW_20261230.md) records work that
still needs preservation or cluster checks.
