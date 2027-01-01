# Which gas contributes the largest relative work changes?

Exploratory follow-up, 1 January 2027. The [aperture comparison](README.md)
already established whole-box peaks of 1.0204% and 0.1697% of opening
cell heat. Use those same records to measure how much gas lies in
the tail. Keep both grids and the full population. Use the same
opening cell indices, fixed centres, scaled units and one-step
definition as in [the aperture protocol](APERTURES.md).

Report the number and opening mass and heat fractions of cells
where the absolute change divided by opening heat reaches 10⁻⁶,
10⁻⁵, 10⁻⁴, 10⁻³ or 10⁻². Report their share of absolute change
and how many are inside the union of the eight 800 physical kpc/h
spheres. Repeat with the denominator changed to final cell heat,
holding the numerator fixed. Use opening positions for both.
Record the peak cell and distance to the nearest selected centre.
These cutoffs describe the distribution. None is an acceptance limit.

Recheck the original work, opening state and profile digests and
all individual aperture counts. Reconstruct closing heat from final
energy minus bulk kinetic energy. Require positive opening and
closing heat. Check the partition of each total across the disjoint
intervals to 10⁻¹² relative. Count cells where heat plus the deferred
balance would be nonpositive, and changes of this sign if only the
posted work changed. This is a diagnostic of the balance stored
before the next step. It cannot predict how the entropy update will
partition the energy after the next fluxes.

Use one REANA job per grid with one CPU, 4 GiB, one thread per
library and a 900 s limit. Reuse the two MPI files. No further
integration is needed.
