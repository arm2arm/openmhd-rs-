# Which side reverses the central flux before the front passes?

Freeze the [six gas-only exchanges](../exchange/README.md) at
`4ba82baf8` and repeat the same six short trajectories. Require
identical input and output restarts and all archived step, boundary
and mass records. Keep all [gas controls](../exchange/PROTOCOL.md),
10⁻¹⁰ residual limits, earlier failures and production defaults.

For each old and new boundary face separate those still upstream,
crossed by a front, and entirely downstream. Classify as cut if
both incident and shocked portions exceed 10⁻¹² of the total face
area. Integrate every nonempty patch even if smaller. Positive mass
enters the original 128 central labels. Keep time, geometry, limited
extrapolation, HLLC and the original face frame fixed. Compare

* the live states,
* replacing just the inner or just the outer reconstructed state by
  the exact planar state on each patch,
* replacing both as a control,
* replacing only density, normal velocity or pressure on one side,
  with all other quantities fixed.

Sum the patch contributions on each face before taking magnitudes.
Keep the exact integrated instantaneous flux as target. Replacing both
states at the single native face frame still permits an error when the
normal face speed varies across a cut polygon. Separately require that
using the exact average frame speed on each patch with both states exact
reproduces the target within 10⁻¹⁰ in h² units. Report signed pressure,
density and inward normal velocity discrepancies weighted by area and
half-step duration.

Use whole steps beginning at 0.30 ≤ s t/h < 0.55 as the main window,
retain the earlier 0.30–0.65 comparison, and show [0,0.30) and
[0.55,0.65) separately. A dominant class must supply over half the
sum of absolute native face errors and the same net sign as the full
main window on every tile of both meshes. Flag a state or single
component within a class only if it reduces both the absolute signed
sum and the sum of absolute face errors by at least 20% on all six
tiles. Also show pooled face results and report any failure or penalty
in the wider window. Skip empty classes. These interventions use the
known answer and identify sensitivity only. They are ineligible for
adoption or claims about a changed trajectory.

Run concurrent independent REANA controls for the gas jump, geometry,
normal Riemann solver, observer restart and one-side substitutions
before submitting six individual workflows together. Request four CPUs
and 4 GiB each, with four Rayon workers and one thread each for BLAS,
OpenMP and the test harness.
