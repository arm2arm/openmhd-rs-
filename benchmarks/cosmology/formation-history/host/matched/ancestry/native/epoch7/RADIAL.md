# Gas profiles around matched dark matter

Registered on 1 January 2027 after the [link comparison](APERTURE.md).
The gas fraction attached to the same eight lower-cut pairs is higher
in OpenMHD even at twice the dark link. The physical search radius
in that analysis decreases as resolution increases. Here we hold
physical radius fixed and remove the attachment rule entirely.

Take exactly the eight lower-cut pairs that passed all four membership
comparisons. Verify each endpoint, both group maps at each resolution,
and the ID matches. Use the dark IDs common to the two codes within
each match and resolution. Compute their centre of mass independently
in each box, unwrapping around their smallest ID. Reject a set spanning
half a box in any direction. Also repeat centring on the full dark
group in each code and measure periodic centre shifts. Do not equate
file rows across codes.

* Use inclusive spheres with radii 50, 100, 200, 400 and 800 physical
  kpc/h converted at each snapshot's own scale factor. Count all dark
  particles and gas cells inside, irrespective of group membership.
  Spheres can overlap. Use cell centres for the primary comparison and
  gas sites for a sensitivity check. Keep whole-cell weights. Record
  sparse and empty spheres, including results with zero gas.
* Measure cumulative and disjoint shell masses, gas fraction divided
  by Ωb/Ωm, mean thermal energy per gas mass in physical (km/s)² and
  native signed energy debt separately. No temperature model or extra
  heating. Verify shell sums to 10⁻¹² relative to total absolute
  contributions, including any signed terms. Require exact agreement
  of the selected indices between direct periodic distances and an
  independent periodic kd-tree. Test wrapping, the radius convention,
  boundary equality, partial membership, empty samples and shell sums
  before measuring.
* Report per radius and resolution the median and range of signed
  OpenMHD minus AREPO fractions, counts of paired and positive
  differences, and separate gas and dark mass ratios where defined.
  Compare thermal energies only in occupied spheres. Show the common
  high-cut pair separately. Retain all cases and report sensitivity
  to both centre and cell position. Do not use any measured radius
  to redefine the catalogue or an acceptance limit.

Use one REANA job for controls, one per completed snapshot concurrently,
then one comparison and plot. One CPU, one thread and 4 GiB per job,
900 s each. The single epoch includes the measured clock mismatch.
These are fixed-radius diagnostics, without a spherical overdensity
selection or any new trajectory.

## Reference reader correction on 1 January 2027

Both OpenMHD profiles and the controls finished with source `ca93b9c44`.
The original [reference jobs](evidence/rejected.json) failed the
reader's strict positive-heat assumption before measuring the spheres.
[32³](evidence/audit-ref-32.json) and [64³](evidence/audit-ref-64.json)
audits found 28 and 56 exact zeros in the HDF5 internal energy,
respectively. Both files have positive masses and no negative stored
energies. Subtracting kinetic energy after reconstructing the total
created 9 and 10 negative values. The maximum absolute error in
specific energy is below 1.75 × 10⁻¹⁰ (km/s)².

For these same reference snapshots use mass times the directly stored
specific internal energy. Bind the state checksum and exact count
of zeros to the audit. Reject any negative or nonfinite value, keep
every cell, and apply no floor. Preserve the original native
positive-heat rule and results. Add controls for these cases before
retrying only the two reference extractions. No physical acceptance
criterion or radial selection changes.
