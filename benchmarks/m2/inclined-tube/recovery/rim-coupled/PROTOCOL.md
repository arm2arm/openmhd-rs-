# Does the axial ordering survive gas feedback?

Registered 30 December 2026 UTC at `4db96c698` for issue #9.
Keep the [previous two-window comparison](../rim-history/PROTOCOL.md)
and all previous failed limits. The radii depend on the exact tube
geometry. This is a fixed periodic diagnostic in binary64, with no
change to production methods or acceptance.

## Matched coupled states

Use the full archived pair at tick 11, and recover the actual
auxiliary position recorded by the previous exact prefix. Verify
the input bytes, including gas and both curls. Require the unaltered
Drift control to reproduce the original accepted gas, pressure,
potential, cleaning scalar, magnetic field and all three divergence
rows at every subsequent native step through tick 13. Compare hashes
of the first 16 binary64 entries per cell plus the step number with
the downloaded, verified paired trajectories. Reject any discrepancy
before releasing the two treatments.

For the treatments start with the Local potential, cleaning scalar
and curl from the same frame and **all five conserved quantities
unchanged in every cell**, including total energy. Recover pressure
with that field and report its maximum change at the initial clock.
This moves energy between thermal and magnetic components once,
without adding energy. From that point evolve each state on its own
gas through both native stages. Compare all Local with Local only on
the rim, as defined in the previous protocol. Use the same mask on
both sides of a face, at both stages and through both fine substeps
of a common interval. Recompute the mask at tick 12. Advance through
two N = 16 steps or four N = 32 steps, ending at 13/1024.

## Controls and checks

Use the ordinary stationary Euler and Heun sweeps, screened
corrections and coupled trial closure. Reconstruct the material
traces on each actual conserved row and its corresponding magnetic
field. Require one HLLD flux for all five gas and three induction
components. Check each selected row against its full Local or Drift
counterpart on the same state. At both stages match each integrated
exchange to its selected face rate or Heun average, scatter it with
opposite signs by the two owner IDs, and check the gas and induction
target increments within 1e-11 in cell-average units (induction
divided by field scale). Reject nonpositive density or pressure,
nonfinite states, reconstruction fallback, any CFL or GCL failure,
solver residual above 1e-9, or mean field above 1e-9 of field scale.
Use the original conservation limits at both stages and in a
separate sum of each saved state. Bound normalized mass, each
momentum component and total energy drift by 1e-10 using M,
sqrt(2 M E) and E, respectively.

Compare N = 32 minus N = 16 in mean absolute axial component
over initial RMS field. Report both signed increments and
endpoint signs, and differences from the previous no-feedback
experiment. Report magnetic energy, translation against the
shifted seed, and all three RMS divergence operators (linear
least squares, arithmetic and limited shared-face). Flag any
increase of loss, translation error or divergence compared with
all Local. No new agreement cutoff. Record the costs separately.

## Release order

Compile with the earlier MUSL settings and check formatting and
strict targeted Clippy. First run a small Drift identity against
the ordinary step and a mixed feedback control on REANA. Require
both to pass. Next run the two independent archived Drift controls.
Require both exact identities and all stage checks before the four
treatment jobs. Submit every ready group concurrently, each grid
and rule in a separate workflow. Use one CPU and 3 GiB per small
control and independent final reduction. Use four CPUs, four Rayon
workers and 16 GiB per trajectory, one harness and support thread
and a 900 s command limit. Recover interrupted transfers under
their original workflow IDs. Stop on any failed prerequisite.
