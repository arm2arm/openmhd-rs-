# From the local layer test to a matched pair

The approved comparison keeps the two original 5× collisionless
populations, the thermal and kinetic feedback prescriptions, and the same
compact toroidal seed. Its peak is 0.1 μG at about 6.84 kpc, with
R = 9 kpc and H = 125 pc. The original 500 Myr hydrodynamic pair remains
archived. Replacing the gas changes the initial value problem, even if its
total mass stays fixed.

## Order of the tests

1. Use the [local patch screen](LAYERS.md) to choose spacing. Among the
   four choices that passed all three arrangements, 100 × 100 × 5 pc has
   the largest cell volume. The 20:1 ratio means a test of departure from
   alignment is essential. The local bounds allow only ±0.5 pc random
   displacement in this case.
2. Hold each original disc cell fixed and change only the
   [atmosphere](GRADED.md). Compare geometric failures against
   [the all-owner census](SUPPORT.md). Keep a failed curl on the old
   disc as a failed curl. This experiment separates two causes.
3. Before allocating a full Voronoi mesh, test the revised column sample
   independently. Require the exact ordered stellar, bulge and halo
   sample. Compare gas mass, metals, angular momentum, momentum, heat
   and kinetic energy. State where extending the outer tails changes
   the original truncation. Preserve the target field in physical units.
   Keep the atmospheric site and search budgets. A budget rejection
   requires a new registered geometry investigation.
4. Only then inspect a complete replacement mesh in both modes. Keep
   every owner in the [support](SUPPORT.md) and [field](RESOLUTION.md)
   checks. Require the same bodies, gas sample, atmosphere, IDs, sampled
   potential and ordered neighbour counts in both. Report the two
   diagnostic divergence operators separately. Resolve ambiguous
   diameter bounds and require all bounded fit and adjoint checks.
5. The original mass target is 50,000 solar masses. The current isolated
   driver uses four gas substeps and considers adaptation on the first
   gravity step. In a separate frame-zero diagnostic, report how many
   disc and atmosphere cells, and how much field energy, could be affected.
   Under [the existing rule](../../../../crates/galaxy-sim/src/system.rs)
   a possible merge requires mass below 25,000 solar masses, volume below
   20,000 kpc³ and volume below four times the smallest face neighbour.
   A possible split requires mass above 100,000 solar masses or volume
   above ten times the smallest neighbour. These counts precede conflict
   resolution. They cannot establish survival of the layers. Inspect the
   actual mesh and field after sorting, motion and each adaptation before
   trusting a moving solution. Do not silently disable mesh motion or
   change the stellar mass target.

## Controls and interpretation

After the redesigned start and the applicable hydrodynamic prerequisites
pass, run the matched unmagnetized thermal and kinetic controls on that
same gas sample. Freeze the same softening, integration, mesh adaptation,
source prescriptions and random keys for each subsequent comparison.
Keep the [bounded MHD prerequisites](../../../../docs/galaxy/BOUNDARY_MHD_SPEC.md#11-concrete-prospective-reana-fixtures-and-gates)
including the moving-field, boost, boundary, gravity, stellar source,
conservation and restart checks. No long magnetic runs while a required
gate fails. The revised magnetic and unmagnetized pair for each feedback
model isolates the field effect. Comparing either to the old hydro run
also changes the gas discretization.
