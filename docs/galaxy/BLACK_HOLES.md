# Black holes: growth, mergers and feedback

The [expanding-box implementation](COSMIC_BLACK_HOLE.md) adds one central
hole to the zero-UV stellar source, with gas-funded assembly and a host
stellar-mass trigger. It covers part of BH6. The [distributed source
experiment](COSMIC_MPI.md) follows one orbit across changes in rank
count. Automatic halo seeding, multiple cosmological sinks and their
mergers remain open. The plan and isolated galaxy model below retain
their own conventions.

Plan of 25 December 2026. The owner asked for black holes with feedback and Bondi–Hoyle accretion after two papers:

- **K08**: Khalatyan et al. (2008), [arXiv:0712.3289](https://arxiv.org/abs/0712.3289), section 2.3. This is the model to implement.
- **C09**: Cattaneo et al. (2009), [arXiv:0907.1608](https://arxiv.org/abs/0907.1608). A review. It describes two regimes of
  feedback but gives no algorithm.

K08 follows Springel, Di Matteo & Hernquist (2005), **SDH05**, [arXiv:astro-ph/0411108](https://arxiv.org/abs/astro-ph/0411108). The rules
that K08 leaves out come from there. For the second regime of C09 the plan uses Sijacki et al. (2007), **S07**,
[arXiv:0705.2238](https://arxiv.org/abs/0705.2238). All four were read in full text for the equations below.

## The model

| Part | Equation | Source |
| --- | --- | --- |
| Accretion | Ṁ = 4π α G² M² ρ / (c² + v²)^(3/2), with α = 300 | K08 without v; SDH05 (30) with v |
| Limit | ε Ṁ c_light² ≤ L_Edd, so Ṁ ≤ 4π G M m_p / (ε σ_T c_light), with ε = 0.1 | K08; SDH05 (31) |
| Heat | Ė = β ε Ṁ c_light², with β = 0.05 | K08; SDH05 (34) |
| Where ρ, c and v come from | 40 nearest cells, weighted with the SPH kernel | K08 (40 ± 1 neighbours) |
| Where mass comes from and heat goes | the same cells with the same weights | K08 |
| Momentum | the hole takes the momentum of the gas it swallows | K08 |
| Two holes merge | when each lies within the kernel of the other and their relative speed is below that of sound | SDH05, section 5 |
| Seed | placed at the bottom of the potential, at rest, much heavier than a gas cell | K08 |

K08 prints the speed of sound as `sqrt(p/γρ)`. The isolated model uses
`sqrt(γp/ρ)`. The expanding box follows the printed K08 expression.

### Differences from the papers

- **Swallowing is smooth.** K08 swallows whole gas particles at random with the probability p = w Ṁ Δt / ρ. A cell of a mesh cannot
  vanish without leaving a hole. Each cell therefore gives the part p of its mass. This is exactly the mean of the
  random rule. The second, "internal" mass of SDH05 is then not needed.
- **The kernel is normalised.** The weights of the 40 cells are divided by their sum over the volumes, so that uniform gas has exactly its own density.
- **One softening length.** K08 gives the hole a shorter one than gas and stars. The gravity solver here has one for all matter.
- **No fast early growth in isolated runs.** K08 grows the seed quickly to 2 × 10⁷ M☉/h and then freezes it until the galaxy has 1.2 × 10¹⁰ M☉/h of stars. The model
  galaxies start with 4.2 × 10¹⁰ M☉ of stars, so the seed starts at its full mass and is active at once. The rule matters in cosmological boxes (BH6).
- **The hole gains all the mass it swallows**, as in K08. The mass that leaves as radiation (10%) is not subtracted.

## Milestones

State on 25 December 2026: BH0 to BH3 are done. The bubble test of BH2 fails on 32³ cells and passes on 64³ cells. BH4 has started:
[three pairs of barred galaxies](../../benchmarks/galaxy/bar/README.md) are complete, and the merger with holes is open.
The numbers are in the [results](../../benchmarks/galaxy/black-holes/README.md).

| Stage | Content | Closes when |
| --- | --- | --- |
| BH0 | Equations, differences and limits | this page and the [protocol](../../benchmarks/galaxy/black-holes/PROTOCOL.md) are registered |
| BH1 | Bondi–Hoyle accretion with the Eddington limit | growth matches both exact solutions; mass, momentum and metals are conserved |
| BH2 | Quasar feedback: heat into the kernel | the energy budget closes; a steady source drives a bubble that grows as t^(3/5) |
| BH3 | Mergers of holes, restart files, any number of threads | the merging rule and identical restarts are tested |
| BH4 | One galaxy with a hole, then the merger, both against the runs without one | the registered limits hold for the single galaxy; the merger is reported |
| BH5 | Maintenance mode: hot bubbles below 1% of the Eddington rate (S07) | bubble energy and size are tested; needs a galaxy with a hot halo |
| BH6 | Holes in cosmological boxes: seeds in new halos, the freeze of K08, accretion with cooling | needs star formation in the boxes and gas on several nodes |

BH1 to BH3 share one module and are built together. BH4 runs on the cluster while BH5 is built.

**Parallel execution.** The kernel sums of all holes run in parallel threads. The changes are then applied in the order of the holes, so the result
does not depend on the number of threads. The galaxy program uses one node. Several nodes are part of BH6.

## What this model can't show

The Bondi radius of a hole of 10⁷ M☉ is tens of parsecs, below the softening of 150 pc. The factor α = 300 stands for the
dense gas that is not resolved. K08 chose it because the final mass of the hole was reasonable, and it is not a prediction.
K08 also notes that heat spread over a larger part of the galaxy limits the growth.
