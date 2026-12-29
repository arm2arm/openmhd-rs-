# Which momentum flux changes the spin of the magnetic cloud?

Registered 27 December 2026 UTC for [issue 15](https://github.com/arm2arm/openmhd-rs-/issues/15).
The [existing isolated cloud](../RESULTS.md) gains specific angular
momentum in the central cube. Its fractional gain is smaller with
the vertical guide. The initial Maxwell torque estimate alone cannot
attribute this difference to magnetic braking. Resolve the actual
hydrodynamic and magnetic exchanges of the accepted steps.

## Cases and release order

Reuse the [same initial data, units and force](../PROTOCOL.md) with
kinetic work on both kicks. The face-work rule failed the
[entropy check](../entropy/RESULTS.md). Preserve its failures and
the kinetic rule's error in gas plus potential energy. There is no
change of solver or work prescription. Keep binary64, γ = 5/3,
G = 1, cubic spline ε = 1/16, isolated self-gravity of all centroid
masses, periodic gas on fixed unit-cube Voronoi cells, no cooling
or floor. The two spins and the field choices Bz = 1/8 and zero
are paired. The central volume is [3/8,5/8)³. The initial density,
pressure and rotation differ from high-contrast star formation.
This control cannot measure escape from an isolated gas cloud.

Run on REANA with one CPU and one thread per case including BLAS,
OpenMP, Rayon and the Rust test runner. Use one workflow per
independent test or history and release peers together. Compile
the locked offline release with LTO off and 16 codegen units.
Require strict Clippy and the Riemann, face observer, gas driver
and independent reader controls before any new history.

1. With 32 steps repeat all eight kinetic histories at 8³ and 16³.
   Require exact SHA-256 identity for the old solver stdout,
   surface and work records against the corresponding
   [prior rows](../rows/provenance.json). Record any discrepancy
   and hold the next release until the history is understood.
2. With the same executable repeat all eight cases in 64 steps.
   The endpoint stays t = 1/8. Retain the errors under clock and
   grid doubling with no assumed sign or convergence order.

Use one GiB per Python control, two per Rust control and six per
history. Each native run and each subsequent reader have 1,800 s.
Preserve the native files on REANA, their hashes and the reductions.
Retain incomplete runs and failures.

    ./solver --torque SEED SPIN N STEPS --surface record.faces \
        --work work.txt --momentum torque.txt > solver.txt

## Signed momentum and torque

Work in the laboratory frame with each normal pointing from the
canonical low ID to the high ID in its recorded periodic image.
Use the actual reconstructed states in the Riemann flux at both
Heun stages. Decompose each area-weighted momentum rate into

* mass flux times the resolved velocity,
* gas normal stress,
* magnetic pressure |B|² n/2,
* tension −Bn B,
* the HLL momentum jump term when present.

Use the selected HLLD star or double-star field before any independent
electric-field completion. Recover gas pressure in a star region from
the total normal pressure less magnetic pressure. For HLL, use the
same left and right signal weights for the first four terms and
the same jump coefficient for the fifth. Blend all five with the
actual HLLD pressure weight. Track branch counts and weight ranges
for both stages. A jump term of zero does not imply zero numerical
dissipation. These are parts of the discrete flux, not unique
continuum Maxwell and Reynolds averages.

Let F be one component rate multiplied by Δt/2 and r the face
midpoint relative to the box centre. The contribution at a core
boundary is (r × sF)z, with s = −1 for the low and +1 for the high
neighbour inside the volume. Separate polar (z-normal) and side
walls. For **every** incident face add the contribution
[(rᵢ−r) × sᵢF]z for each core neighbour, including on internal faces.
The cube is interior. Periodic seams never contribute. Retain both
stages and their sum. The two gravity kicks contribute separately
from the surface and lever-arm changes.

## Checks and reporting

Require all applicable [previous source, momentum, magnetic and
positivity checks](../PROTOCOL.md). Check every face key and stage,
including those outside the central cube. Require components to be
finite and each reconstructed momentum rate to agree within
10⁻¹² absolute in code units. Check normal pressure direction and
exactly zero magnetic components without the guide. Require all
three surface, lever-arm and total spin budgets to reproduce the
original z integrals within 10⁻¹⁰ in units of |M₁ j₀|. Reconcile
the mass contribution and the signed changes with both senses and
seeds. No target sign or allowed impact of the field is assumed.

Use the [previous signed normalization](../../specific.py), j = Lz/M.
Divide each integrated z torque by M₁j₀ and include −(M₁−M₀)/M₁.
Report j₁/j₀ − 1 and subtract the zero-field value from the guide
value separately per term. Report absolute errors in the angular
sum and the original gas plus isolated potential energy error.
Keep the starting field-based estimate separate from the measured
stage rates. Do not equate any single term with the net change of
specific spin.
