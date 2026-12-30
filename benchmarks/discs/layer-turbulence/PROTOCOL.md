# Turbulence of a self-gravitating disc with layers

Registered on 30 December 2026. Before it, only the pilots of the last section had been seen.
It belongs to the open item "Stratified gravitoturbulence against Riols et al. (2017)" of the [roadmap](../../../docs/ROADMAP.md).

## Question

Does a disc with vertical structure settle into the turbulence of Riols, Latter & Paardekooper (2017), sections 2.4 and 3.1 ([arXiv:1706.06537](https://arxiv.org/abs/1706.06537))?
The [earlier comparison](../riols-comparison/README.md) used old runs with another start, and no limits had been set for it.

## Case

| | Paper | Here |
|---|---|---|
| Box | 20 H₀ x 20 H₀, 3 H₀ to either side | the same |
| Units | Ω = 1, Σ = 1, first speed of sound in the midplane 1 | the same, with G = 1/π, so that the first 2D Toomre number is 1 |
| Vertical domain | PLUTO: the upper half, mirrored at the midplane. RODEO: both halves | both halves |
| Gas | γ = 5/3, no viscosity, no heat conduction | the same |
| Start | polytrope in balance with its own gravity, random velocities and densities that fall with height | the same polytrope, random velocities as exp(-abs(z)), 0.5 rms in the midplane, in waves with up to 16 periods per side |
| Cooling -U/τ | on after the turbulence has formed | on from Ωt = 10 |
| Upper and lower side | outflow with hydrostatic pressure, lost mass comes back near the midplane | walls that reflect, no mass is lost |
| Least density | 1e-4 Σ/H₀ | the same. The mass for thin cells comes from all cells in proportion |
| Least temperature | not given | P/ρ = 0.01, or 1/60 of the midplane at the start |

The program is `crates/mhd-vector-pot/examples/layer-turbulence.rs`. It uses the step `step_trace_contact_with_limits`.
A step that fails is repeated with half the time.

## Runs

All go to Ωt = 600. The measures use Ωt = 200 to 600.

| Ωτ | Cells | Seeds | Compared with |
|---:|---|---|---|
| 20 | 128 x 128 x 64 | 1 | PL20-128 |
| 20 | 64 x 64 x 32 | 2, 3 | PL20-64 |
| 10 | 128 x 128 x 64 | 1 | PL20-512-β10, only by the change from Ωτ = 20 |

The horizontal grids are those of the paper. Its vertical cells are half as high as these.
A run may stop and go on from its checkpoint. That does not change its table.

## Measures

[judge.py](judge.py) computes all of them from the table with four rows per 1/Ω.

- α = 2 W / (3 γ P), Eq. 14 of the paper. W is the Reynolds and gravitational stress and P the pressure, each averaged over the box and time first.
- In a steady state heating balances cooling: α₀ = 4 / (9 γ (γ - 1) Ωτ), Eq. 18.
- Q = ⟨c⟩ Ω / (π G Σ) with the mean speed of sound by mass, Eq. 13.
- The gravity share is the gravitational stress over W.
- The floor is the energy that the least density and temperature add, with that of gravity, over the heat lost to cooling.
- The gap is 1.5 ∫W dt + floor - (heat lost) - (change of the thermal, kinetic and gravitational energy), over the heat lost.

## Limits

| Measure | Limit |
|---|---:|
| Q at Ωτ = 20 with 128² columns, 10% around 1.24 | 1.12 to 1.36 |
| Q at Ωτ = 20 with 64² columns, both seeds, 10% around 1.14 | 1.03 to 1.25 |
| Q at Ωτ = 10 against Ωτ = 20, 128² columns | 15% |
| α against α₀, 128² columns | 10% |
| α against α₀, 64² columns. The paper is 12% off there | 15% |
| Gravity share at Ωτ = 20. The runs of the paper's Table 1 have 0.62 to 0.79 | 0.59 to 0.82 |
| Gap | 10% |
| Change of the stored energy over the heat lost | 10% |
| Floor | 1% |
| Mass moved by the floor, Ωt = 200 to 600 | 2% |
| Budgets of mass, momentum and energy per area | 1e-10 |
| Repeated steps | 5% |

The ratio of kinetic to thermal energy is reported without a limit: the paper finds that it varies over hundreds of orbits.

## What follows

If every limit holds, the part of the roadmap item on gas can be ticked. The dust of Riols et al. (2020) and paper II stay open.
If one fails, the item stays open and no limit changes.
Either way this is no test of the small-scale turbulence that the paper finds with more than 20 cells per H₀, of larger boxes or of fragmentation.

## Pilots

Without the limit on the slopes of thin cells that commit 738f2b2cb added, cells next to the surface lost more mass than they had.
With it, at Ωτ = 20:

| Cells | Seed | Ωt | α/α₀ | Q | Gravity share | Stored | Floor | Gap | Repeated |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 64 x 64 x 32 | 1 | 65 to 265 | 0.83 | 1.19 | 0.62 | -10% | +0.1% | -6.4% | 0% |
| 64 x 64 x 32 | 1 | 165 to 265 | 0.94 | 1.13 | 0.69 | +2.5% | +0.2% | -8.4% | 0% |
| 128 x 128 x 64 | 1 | 20 to 39 | 0.24 | 1.31 | 0.75 | -76% | 0.0% | -0.2% | 0% |

The last one was still losing the heat of the start.

## State on 30 December 2026: the two coarse runs hold

Written at 18:20 UTC. **This is no verdict**, because the runs with 128² columns were not finished.

The two runs with 64 x 64 x 32 cells at Ωτ = 20 reached Ωt = 600 without a repeated step and keep all their limits:

| Seed | α/α₀ | Q | Gravity share | Stored | Floor | Gap |
|---:|---:|---:|---:|---:|---:|---:|
| 2 | 0.893 | 1.14 | 0.65 | -2.3% | 0.2% | -8.3% |
| 3 | 0.930 | 1.09 | 0.75 | -1.1% | 0.0% | -5.9% |

The gap is close to its limit of 10%. Numbers: [64.json](rows/64.json).
