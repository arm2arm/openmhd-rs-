# Gas and magnetic evolution from the opening cell state

Register before the first measurements on 15 December 2026 UTC.
Use the [W40 direct calculation](DIRECT.md) and its six signed 8³
histories. Keep the same ideal-MHD units, γ = 5/3, uniform guide,
periodic moving geometry, time increments, surface reconstruction
and absolute bounds on A, φ, B and the screened residual. In each
accepted interval use only opening gas integrals, A, φ, opening
auxiliary origin and the two independently parsed meshes. Read the
native predictor for comparison only after computing both states.
The old state and origin reset at each interval as before. This
checks one-step consistency, including intervals with a changed set
of neighbours. It cannot measure accumulated phase or solution error.

1. Rebuild the HLLD gas fluxes in global Cartesian components using
   the same pressure blend and straddling-signal checks as the
   [induction audit](FLUX.md). Apply the moving-face transformation
   to momentum and total energy. Verify an oblique uniform flow in
   two frames, an isolated contact, exchange antisymmetry, a nonzero
   rotational jump and a pure HLL comparison.
2. Solve the weighted incidence problem for the volume defect with
   a zero-mean potential constraint. Retain the old faces for Euler
   and half the area and swept volume on each stage for Heun. Parallel
   image edges contribute separately. Apply each resulting correction
   with the two old gas densities or all four old and predicted gas
   densities at the two sites. Require positive volumes, density and
   pressure, relative volume closure ≤ 1e−12 and absolute periodic
   exchange imbalance ≤ 2e−12 in each of the five channels.
3. Compute the provisional gas integrals before evaluating the
   magnetic predictor and second stage. Use these predicted gas and
   field values to form the second flux and the corrected gas state.
   Require maximum per-component absolute errors ≤ 5e−14 on the gas
   integrals at both stages, as in the
   [physical ledger](../../../../docs/galaxy/M2C_PHYSICAL_FACE_LEDGER.md).
   Record the maximum gas differences if the geometric correction
   is omitted or if HLL replaces the blend for that stage's exchanges.
   Hold its supplied traces fixed for these controls. Count failures
   to discriminate separately at each stage using the gas threshold.

Run deterministic tests, including malformed inputs and volume
changes, before one pair of stages from each frame. Release the six
complete histories only after all first pairs pass. Use one CPU,
4 GiB and single-threaded BLAS per job on nnewl2. Stop each history
at the first discrepancy. Retain the earlier conditional calculation
and any failed attempts. No production solver or default changes.
