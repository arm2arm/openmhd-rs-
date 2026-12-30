# Item 9 dependency audit, 30 December 2026 UTC

The [roadmap](../../../docs/ROADMAP.md#c3--galaxy-formation-in-large-scale-structure)
requires a validated C2 solver and passing source and isolated galaxy
tests. The [galaxy plan](../../../docs/GALAXY_MERGER_PLAN.md#dependency-order-and-acceptance)
distinguishes the nonmagnetic galaxy path from the magnetic stages.
Completion of an investigation is separate from the scientific verdict.
A and B below refer to local sibling commits and can be inspected with
`git show <commit>:<path>` without switching worktrees.

## C1 and C2 block the volume

* **A, C1 fails.** At `84baaa9aa`, see
  `benchmarks/cosmology/nonlinear-clock/softening/histories/overlap/RESULTS.md`.
  With ε = 0.02 comoving Mpc/h, 144/144 power comparisons pass and
  23/24 halo comparisons pass. At a = 1 the 256–511 FoF bin changes
  from 35 to 42 with the local clock. Seven exceeds √42 = 6.48074.
  Five groups were close to the bin edge and two join substantial
  pieces. At `3781b9690` the sibling `overlap/cohorts/RESULTS.md`
  gives group bulk displacement 0.02287 versus 0.03295 comoving Mpc/h
  for the other 68 groups. Internal velocity RMS is 742.8 versus
  662.8 km/s. Selection followed the failure. No consistent bulk
  excess supports a group-specific fix.
* **B, C2 gas fails.** At `46a15017a`, see
  `benchmarks/cosmology/gas-box/shock/planes/RESULTS.md`. The
  softened sheet closes its work accounts across 1,536 accepted
  steps, but every frame fails the joint shock test. In the separate
  fixed-mass cold case at 1.20 the front distance error is +47.82%
  against 30% at 64 layers. Three-dimensional positivity, entropy and
  corrective impulse failures stand. The nonmagnetic 64³ AREPO
  comparison passes 5/7. The largest halo differs by 7.74% in mass
  against 5% and 12.94% in temperature against 10%. A shared centre
  and radius leave a 13.11% temperature gap.
* **D, C2 magnetic remains open.** At `7561a7211` the
  [moving 27+27 energy defect](../volume-expansion/magnetic/power/RESULTS.md)
  is +1.30394e−10 in integrated box units with a guide, 76.73%
  from gas self-gravity. Doubling gas sampling along x changes it
  to −7.49209e−11 while halving the time step changes each by less
  than 0.03%. The denser particle test with long forces alone cannot
  clear full TreePM work. The [induction and restart checks](../volume-expansion/magnetic/RESULTS.md)
  have limited geometry. The [joint prerequisites](../volume-expansion/magnetic/power/HANDOFF.md)
  include force and energy refinement, general gauge cleaning,
  independent divergence measures, shock and rank controls, a
  zero-field bridge and a matched magnetic AREPO comparison.

## Which sources have evidence

* **G3 passes the [one-zone registration and amendment](../../g3/one-zone/README.md).**
  Local mass, heat and tracer errors meet 1e−10. The largest finest
  error is 7.2e−4 against 1e−3 and minimum order 0.996 against 0.9.
  In 256 cells all three sampled means are within 1.9 standard errors.
  The ionized z = 0 threshold is 0.130 H nuclei/cm³ versus 0.662
  neutral. ST1 uses ionized as in the galaxy experiments. These checks
  do not prove that the sampled threshold search finds every root.
* **Scoped G4 evidence without a field.** The [one-galaxy runs](../../galaxy/merger-3d/README.md)
  at `1e2d0168` meet their one-Gyr limits. Old-star half-mass radius
  changes by 4.9% and 4.6% against 20%, height by 44% and 8.5%
  against 50%. New stars total 3.44 and 3.76 billion solar masses,
  a 9% spread. The standard height later changes by up to 80% at
  2.5 Gyr outside that window. This leaves convergence open. A
  magnetic isolated galaxy still needs validated gas and gauge
  boundaries, domain and ambient controls, density, rotation and
  dispersion stability, SF history, time step, softening and resolution
  studies with coupled sources. An isolated transfer at fixed volume
  establishes none of these.
* **Earlier expanding controls.** [COSMIC_STARS](../../../docs/galaxy/COSMIC_STARS.md)
  records ten passing REANA source cases at `9b90566a` with a
  single-process nonmagnetic gas solver and zero UV. [K08](../k08/README.md)
  records 25/25 short checks, including winds, stellar birth, one
  [central hole](../../../docs/galaxy/COSMIC_BLACK_HOLE.md) and
  restart on dense 4³ gas with a deliberately large 245 physical kpc/h
  aperture. They demonstrate transfers on manufactured states.
  Resolved galaxy formation, distributed kicks and AGN feedback in
  resolved haloes have no pass here.

## What must precede item 10

Resolve C1 and C2 under their frozen criteria. Obtain isolated magnetic
galaxy evidence and transfer G3 to **that validated** moving magnetized
solver. Show on accepted steps that physical time and unit conversions,
phase and tracer advection, thermal and magnetic energy, gravity refresh,
actual star activation, retries and restart agree across clocks, ranks
and resolution. Register any UV, wind and BH channels separately. Then
freeze host resolution and selection, matched epochs, volume and mass
resolution, random-seed scatter and convergence limits. Provide the
population observer with persistent IDs, member and aperture definitions,
actual versus expected formation histories and disjoint gas, star,
ejected and accreted inventories. Only eligible runs can support a
cosmic SFR density, stellar versus halo mass or baryon-budget verdict.
Parent–zoom correspondence and coarse contamination need a later test.
No ST1/ST2 row can be used as population evidence.
