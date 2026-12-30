# Results from the five parallel simulation studies

30 December 2026 UTC · [Development update](DEVELOPMENT_UPDATE_20261230.md) · [Roadmap](ROADMAP.md)

The [subsequent study](SIMULATION_FOLLOWUP_20261230.md) covers a separate
set of simulations including the coupled magnetic shock and halo starts.

**All 170 REANA workflows finished.** The status check at 13:40–13:42 UTC
covered the workflow IDs in the five sets of run records. The count
includes controls, restarts and archive comparisons. A finished workflow
can still yield a negative scientific result, as happened for Figure 15.

| Study | Finished | Main finding | Remaining limit |
| --- | ---: | --- | --- |
| [Expanding magnetic wave](../benchmarks/cosmology/magnetic-expansion/growth/motion/volume/RESULTS.md) | 91 | All 40 histories passed. All 936 restart pairs matched. | Rectangular cells with transverse symmetry and synchronized steps. |
| [MPI source model](../benchmarks/cosmology/wind-mpi/owners/checkpoint/README.md) | 12 | All four physical records matched, including a restart from four to eight ranks. | One shared-memory group in every run. |
| [Adaptive dark matter clocks](../benchmarks/cosmology/nonlinear-clock/softening/histories/tree-crossings/RESULTS.md) | 26 | The delay improved position and momentum in 19 of 19 selected pairs at θ = 0.30. | The tree took longer than the direct short force. |
| [Figure 15 pressure rule](../benchmarks/m2/inclined-tube/recovery/pressure-contrast/README.md) | 19 | The fine-grid axial ratio stayed ahead for one extra tick. | It fell behind at tick 13. All three divergence estimates worsened. |
| [Shock transfer](../benchmarks/galaxy/stellar-winds/magnetic/shock/subcell/live/clock/timing/motion/feedback/two/integrated/README.md) | 22 | The two split methods reduced integrated boundary mass error by 96.3% and 96.8%. | Gas only, one resolution. The magnetic convergence question remains open. |

## Expanding gas and dark matter

The gas responds to weaker gravitational softening in the predicted
direction on both grids. The new calculation integrates gravity over
the gas volume throughout the evolution. The comparison below uses
the same initial perturbation, magnetic field and 64 time steps.

![Change in the growth factor when softening is halved](../benchmarks/cosmology/magnetic-expansion/growth/motion/volume/comparison.svg)

At 16³ and ε = 1/32, on the moving grid, replacing centroid gravity
reduced gas growth error from 0.392% to 0.255%. Dark matter error rose
from 0.0063% to 0.0240%. All 16 paired changes in each species moved
closer to the two-fluid prediction. Absolute errors improved in 24 of
32 cases for gas and eight for dark matter. The largest uncorrected
energy defect had magnitude 1.16 × 10⁻¹² in code units.

## Distributed source evolution and adaptive clocks

The manufactured MPI problem included gas, dark matter, 65,536 stars,
winds, a black hole and four active particle-clock levels at 32³.
Batching checkpoint writes reduced the cumulative time for three saves
from 1.288 to 0.266 seconds on four ranks and from 2.138 to 0.422 seconds
on eight. Each timing comes from a single run. Multi-node scaling and
a resolved cosmological host remain open.

The separate 64³ collisionless run covered two particle-mesh intervals.
The fully opened tree matched direct velocities to a relative RMS
difference of 2.32 × 10⁻¹⁵. Three restarts matched exactly. At θ = 0.30,
delaying the return to coarser steps reduced whole-box momentum RMS error
by 0.495%. The delayed tree took 53.84 s against 34.65 s for the delayed
direct calculation. The longer [halo comparison](../benchmarks/cosmology/nonlinear-clock/softening/histories/RESULTS.md)
still passes 23 of 24 counts. The remaining bin contains 35 versus 42 haloes.

## What failed or remains inconclusive?

In the short Figure 15 test the pressure criterion reduced energy loss
and translation error against the local rule. The fine-minus-coarse
axial ratio changed from +0.308 to −3.883 millionths between ticks 12
and 13. RMS divergence increased for the linear least-squares trace,
arithmetic face sum and limited linear face sum. Agreement with the
published figure remains unproven.

In the gas shock, the quantity that improved was the mass transferred
over the accepted step. Instantaneous flux discrepancies grew. Four
of twelve cell comparisons per quantity worsened in the short recovery
window. A magnetized resolution ladder is still needed.

## Verification and scope

The initial slab reader rejected records containing both a step index
and a plane index. Two extra REANA controls verified the reader fix
before the same stored outputs were processed. All 2,281 physical
rows matched on the centroid replay across builds. The 17 writer-specific
checkpoint fingerprints differed. No threshold or production default changed.

Formatting, workspace Clippy and strict Linux Clippy for the two MPI
examples passed at integrated source `7354c8015`. All 113 workspace
test programs compiled with `--no-run`. The full suite was not executed.
The macOS linker warned about a large unwind table in a test binary.
The Linux cross-linker ignored a deprecated optimization setting.
The physical tests and controls ran on REANA.

The magnetic wave, adaptive dark matter calculation and MPI source
model are separate experiments. A resolved cosmological galaxy with
all these features operating together remains a roadmap objective.
