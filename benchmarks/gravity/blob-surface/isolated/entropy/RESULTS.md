# Changing who receives the face work cannot remove most entropy losses

All 256 [archived steps](../RESULTS.md) lost entropy under the
equal split. On **220 steps**, even the upper bound on the best
possible split is negative. The remaining 36 have a feasible split
with positive total entropy change for the full step. Those are the
last nine steps of each 16³ history. The same conclusion holds for
both spin signs, with and without the guide field.

| Grid | Field | Steps across both spins | Negative for every split | Positive split found | Unresolved |
| --- | --- | ---: | ---: | ---: | ---: |
| 8³ | Guide | 64 | 64 | 0 | 0 |
| 8³ | Zero | 64 | 64 | 0 | 0 |
| 16³ | Guide | 64 | 46 | 18 | 0 |
| 16³ | Zero | 64 | 46 | 18 | 0 |

## Scope of the bound

Each comparison starts again at the actual recorded state. Keep the
mass transfers, momenta, magnetic fields and signed gravitational
work per face fixed. Allow any fraction between zero and one of a
face's work to go to either neighbour, subject to positive thermal
energy. The [concavity bound](PROTOCOL.md) covers every such allocation.
Four sweeps of pairwise redistribution produced feasible alternatives.
They were evaluated on the frozen states only.

The closing gravity kick alone lost integrated entropy for **every**
allowed split on all 256 steps. Its largest upper bound was below
−2.81 × 10⁻⁵. Total thermal energy from the kick was negative on
every step, so at least one cell had to lose entropy across the kick.
The rest of the full step supplied enough entropy on the last nine
steps at 16³ for the full-step and closing-kick decisions to differ.
Combining these separate hypothetical choices would change later
states and fluxes. No alternative trajectory was evolved.

The largest negative full-step upper bound was below −2.45 × 10⁻⁵.
The smallest positive full-step lower bound exceeded 9.74 × 10⁻⁶.
The widest bracket was below 1.94 × 10⁻⁷. The 10⁻¹⁰ roundoff guard
left no undecided steps. The largest absolute difference between
the signed face sum and the loss of potential energy was below
5.32 × 10⁻¹². Further work needs to examine the mass or momentum
transfer, gravity coupling or time integration. Tuning only the
fraction given to the two neighbours cannot repair all these steps.

## Reproduction

The [six synthetic controls](controls/provenance.json) passed on
REANA. We recovered all 24 original native streams by workflow name,
checked their digests and reduced 1,769,472 shared-face records.
The [full report](results.json) includes the old thermal history,
signed heat and entropy changes, five feasible points per step
(including the original equal split), tangent bounds, gaps and
step decisions.

Run `python3 -B bounds.py` here for the portable check. It verifies
the receipts, step arithmetic, brackets, cumulative changes and
decision counts. Recomputing the gradients and feasible transfers
requires the original three files per workflow. Download
`record.faces`, `solver.txt` and `work.txt` from the eight workflow
names under `cases` in the report to NATIVE/CASE. Run
`python3 -B bounds.py NATIVE` to repeat the native calculation.
