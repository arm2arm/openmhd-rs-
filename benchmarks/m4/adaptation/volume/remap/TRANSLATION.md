# Sensitivity to motion relative to the PM correction

13 December 2026 UTC · follow-up to the [active controls](PLAN.md).

Use all four post-edit states on each mixed-clock path, before its
next kick. These archived states isolate displacement from the motion
of a changing density field. Move the entire distribution by exactly
one force-grid spacing in each positive coordinate direction in turn.
On the periodic grid this is an integer permutation. It introduces
no new sampling phases. Apply this permutation to the dark matter and
to each volume or retained-site row. Compare accelerations and energy
with their values before the displacement. RMS differences use equal
weight per axis and snapshot, and a mean square three-vector norm per
gas cell or particle within each snapshot. Record the largest absolute
potential difference.

1. For the uncorrected volume and the transported retained sites,
   require a maximum component and potential error of 1e−10 or less.
2. Repeat with the factors translated together with the gas, to test
   the same spatial symmetry for the complete corrected state.
3. Translate both species while keeping the fitted factors stationary
   as they would be between edits. Measure errors without a pass limit.
   Repeat with no edits at 8³ and require the first limit there.

This is a displacement diagnostic on existing states. It omits the
intervening fluxes, kicks and time integration. A full moving-frame
test and a physical transport law for any persistent correction are
still required before adoption.
