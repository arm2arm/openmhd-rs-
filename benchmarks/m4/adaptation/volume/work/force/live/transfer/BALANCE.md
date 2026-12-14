# Periodic entropy and uniform gas controls

14 December 2026 UTC · [Parent plan](PLAN.md) · [Frozen transfers](../../../../../../../../tests/reference/m4_face_work/d72920bcbf/checks.json)

The transfer audit at `27602d9f` finds a larger local decrease in
P/ρ^γ with the shared face potential. Gas crosses a cell's boundary.
To remove this ambiguity at the scale of the periodic box, repeat the
following measurements for all twelve archived trajectories, without
rerunning the solver or feeding changes back.

* Compute the mass-weighted mean of log(P/ρ^γ) at every opening and
  closing kick using the same fixed reference pressure and density,
  both one in code units. This is the resolved ideal-gas specific
  entropy divided by cᵥ up to a constant. Check mass, positive gas
  states, continuity and telescoping of changes. In a separate copy
  of each closing state recompute pressure after applying the
  shared face potential. Verify the difference in mean entropy
  against the independent sum of mass times log(1 + ΔP/P) divided
  by total mass. Compare signed changes over the entire interval and
  count negative intervals below −1e-10. A negative signed change
  above this magnitude rules out a claim of preserved resolved entropy
  in this test. Positive values alone cannot establish accuracy.
* For gas and particle potentials separately, account for the part of
  the mass flux given by simply sweeping a uniform background with
  density equal to the box mean. Check that depositing the volumes
  fills all 512 force nodes equally. The contribution from transport
  of that background must cancel its changing volume weights.
  Reconstruct the residual with the remaining mass flux and weight
  change. This algebraic split tests the volume integration and sweep.
  The remaining flux can include both gas motion and numerical diffusion.

Use the existing absolute 1e-10 tolerance for the identities. Include
a damaged volume and pressure control. Record all discrepancies, even
if the candidate increases the error. A sum of independent endpoint
changes is only a diagnostic of the proposed energy source.
