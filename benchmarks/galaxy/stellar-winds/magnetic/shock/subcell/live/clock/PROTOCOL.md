# Does refining the gas clock remove the quiet-mesh pressure error?

Freeze the [live outcomes](../README.md) at `5d9f7b3a1`. Retain all
previous comparisons and limits. Restrict this diagnostic to the
quiet meshes with the observed pressure deterioration. No production
changes, new acceptance limits, magnetic operators or long runs.

## Cases

Run all three seeds (104729, 130363, 155921), the native flux and
both tracked fluxes (Area, Margin). Use the same gas-only N = 96
initial restarts, units, labels, gravity and [moving box](../../../planar/PROTOCOL.md).
After recording the common input digest, set the gas Courant factor
and nominal steps per outer interval together, as (0.3, 4), (0.15, 8)
and (0.075, 16). Thus the nominal outer interval per unit gas pace
stays fixed. Let the usual clock choose actual steps. Record actual
gas counts and steps, outer counts and endpoint times. Compare at the
first accepted gas step with s t / h ≥ 2 without a forced time
boundary. Require exact replay of all original gas history and
restart records at the first level. Check the same geometry, ledger,
positive states, zero retries and 10⁻¹⁰ conservation limits at all
levels. Keep the separately reported swept-volume residual.

Compare each tracked run to native on its own tile and clock using
the [same two entropy conditions](../PROTOCOL.md). Retain the old
failures. Report fractional pressure and density errors, both signed
means and mean absolute errors, and changes with clock refinement
on each tile. Show any increases between consecutive levels. No
monotonicity or extrapolated convergence claim from three levels.
All results refer to the unmodified solver or test-only fluxes.

## Separate exact reference contributions

For the central 128 labels evaluate the exact reference solution on
each endpoint cell at **both** endpoint times. This extra measurement
does not enter any gas update. Use the same orientation, analytical
shock and polygon moments as the [gas ledger](../../../planar/REPRODUCE.md).
For geometry i and time j in {0, 1}, let Qᵢⱼ be its exact conserved
integrals and Fᵢⱼ its net inward Euler flux with **stationary** faces.
Let Gᵢᵢ be the remainder of the corresponding instantaneous ALE flux
from the actual face velocities. With d the accepted timestep, split
the previous integration remainder into

    A = d/4 Σᵢⱼ Fᵢⱼ − [(Q₀₁ − Q₀₀) + (Q₁₁ − Q₁₀)]/2
    B = d/4 (F₀₀ + F₁₁ − F₀₁ − F₁₀)
    C = d/2 (G₀₀ + G₁₁) − [(Q₁₀ − Q₀₀) + (Q₁₁ − Q₀₁)]/2

A is the trapezoid error averaged over two frozen endpoint cells.
B measures the interaction of shape and time in Euler flux.
C compares the moving-face flux with the change in cell integrals
at fixed times. This symmetric decomposition avoids fitting a path
between meshes. It does not isolate a unique cause of the mesh error.

Apply the same linear kinetic-energy increment using the two
diagonal reference velocities to all three terms. Require A+B+C
to recover the old integration remainder within 10⁻¹⁰ per cell in
h³ units for all five conserved quantities and both energy terms.
As before, divide each mass and thermal contribution by the exact
final mass and thermal energy for that cell. Record signed and
absolute means of the accumulated terms by method, tile and level.

## Execution

Keep the twelve live controls. Add one independent read-only
observer check at each clock setting comparing the same outer step
with and without the extra diagnostic. Verify all fifteen REANA
controls before submitting all 27 profiles. Each case has a
separate workflow, four CPUs, 4 GiB, four Rayon workers and one
thread each for Rust tests, BLAS and OpenMP. Submit ready cases
concurrently. Stop on failed preflight and preserve failed cases.
