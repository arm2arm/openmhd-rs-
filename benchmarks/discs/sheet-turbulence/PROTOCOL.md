# Saturated turbulence of a self-gravitating thin disc

Registered on 29 December 2026. Before it, only three pilot runs with 256² cells had been seen, up to Ωt = 48 (last section).
It belongs to the open item "Saturated hydrodynamic gravitoturbulence" of the [roadmap](../../../docs/ROADMAP.md).

## Question

Does the thin disc of this code settle into the steady turbulence of Riols & Latter (2016), section 3.1 ([arXiv:1605.01873](https://arxiv.org/abs/1605.01873))?
There the stress balances the cooling, and the mean Q depends on the cooling time.
The earlier studies here started from a few waves, never ran longer than Ωt = 18 and did not reach a steady state.

## Case

| | Paper | Here |
|---|---|---|
| Box | 40 H₀ x 40 H₀ | the same |
| Units | Ω = 1, Σ₀ = 1, first speed of sound 1, G = 0.2, so Q₀ = 1.6 | the same |
| Viscosity, heat conduction | 1/1000, 0.06 | the same |
| Cells | 2048², checked with 1024² | 256² and 512², or 6 and 13 cells per H₀ |
| Start | "a small amount of energy in all" waves, strong enough to excite turbulence, amplitude not given | random velocities in all waves with up to 16 periods per side, 0.5 rms in each component, the same on every grid |
| Cooling -U/τ | on after the turbulence has formed | on from Ωt = 10 |
| Length | at least 600/Ω | 600/Ω |

The program is `crates/mhd-vector-pot/examples/sheet-turbulence.rs`. It uses the step `step_trace_contact_with_limits`.
This is the scheme of `step_trace_contact_dyadic` from [the trace study](../sheet-onset/trace/RESULTS.md), with the same bits, on a clock of free length.
The radial pressure support of the later studies stays off. It assumes a gas close to rest, and with these motions it emptied a cold cell of its heat within Ωt = 1.
A step that fails is repeated with half the time.

## Runs

| γ | Ωτ | Cells | Seeds |
|---|---:|---|---|
| 2 | 10, 20, 50 | 256², 512² | 1 |
| 5/3 | 20, 50 | 256², 512² | 1 |
| 2 | 20 | 256² | 2, 3 |
| 5/3 | 10 | 256² | 1, for comparison only. The paper finds its first fragments here. |

A run may stop and go on from its checkpoint. That does not change its table.

30 December: the five runs with 512² cells start again from t = 0 with the [faster solver](../../../docs/PARALLEL_HPC.md#thin-disc-on-one-node) of commit 1705bdaec. A checkpoint only opens in the program that wrote it.
The first runs had reached Ωt = 116 to 138 with commit 533b933fe. Only the new ones are judged. Cases, measures and limits stay the same.
The new rows are the same as the old ones until Ωt = 8, apart from the last printed digit of a total. Then the old program repeats steps that exceed the limit of the cleaning of the potential, and the new one does not.
Without a field there is nothing to clean, and since commit b8766e6b6 this limit no longer applies there. From then on the steps have other lengths, and the two runs drift apart as turbulence does.
At 256² the solvers just before and after the speed-up give the same 57 rows up to Ωt = 14. The registered commit differs from them by less than 1e-5 in the mean pressure there, with 4584 steps instead of 2552.

## Measures

[judge.py](judge.py) computes all of them from the table with four rows per 1/Ω, for Ωt = 200 to 600 and for its four quarters.

- W is the sum of the Reynolds, gravitational and viscous stress, averaged over the box.
- α = 2 W / (3 γ P), with W and P averaged over time first. This is Eq. 9 of the paper.
- In a steady state heating by the stress balances cooling: α₀ = 4 / (9 γ (γ - 1) Ωτ).
- Q = ⟨c⟩ Ω / (π G ⟨Σ⟩). This is Eq. 10 of the paper.
- The gap is 1.5 ∫W dt - (heat lost to cooling) - (change of the thermal, kinetic and gravitational energy), over the heat lost.
  The solver conserves the total energy. The gap shows how far the stress in the cells differs from what the faces transport.

## Limits

For each of the ten runs with γ = 2, or with γ = 5/3 and Ωτ of 20 or 50, at seed 1:

| Measure | Limit |
|---|---:|
| Gap, Ωt = 200 to 600 and in each quarter | 10% |
| Change of the stored energy over the heat lost, Ωt = 200 to 600 | 10% |
| α against α₀, Ωt = 200 to 600 | 10% |
| Budgets of mass, momentum and energy per area | 1e-10 |
| Repeated steps | 5% |

For the mean Q over Ωt = 200 to 600. The paper gives rounded values, 2 at Ωτ = 10 and 3 at Ωτ = 50, and says that they hardly depend on γ:

| Measure | Limit |
|---|---:|
| Ωτ = 10, γ = 2, both grids | 1.7 to 2.3 |
| Ωτ = 50, both γ and grids | 2.55 to 3.45 |
| Ωτ = 20, both γ and grids | between the values at 10 and 50 for γ = 2 on the same grid |
| 512² against 256², every case | 10% |

The two extra seeds give the scatter of α and Q. They have no limit. Fragments are not judged: the paper calls them stochastic and dependent on resolution.

## What follows

If every limit holds, the item can be closed with this record. If one fails, the item stays open and no limit changes.
Either way this is no test of the paper's own resolution, of its magnetised runs or of the fragmentation boundary.

## Pilot

With 256² cells and seed 1 on an earlier clock with steps of powers of two:

| γ | Ωτ | Ωt | α | α₀ | Q | Stored energy | Gap |
|---|---:|---|---:|---:|---:|---:|---:|
| 2 | 10 | 20 to 40 | 0.0191 | 0.0222 | 2.02 | -12% | -2.1% |
| 2 | 20 | 20 to 40 | 0.0050 | 0.0111 | 2.48 | -54% | -0.8% |
| 5/3 | 20 | 20 to 40 | 0.0102 | 0.0200 | 2.14 | -47% | -1.4% |

The two slower cases were still losing the heat of the start.
