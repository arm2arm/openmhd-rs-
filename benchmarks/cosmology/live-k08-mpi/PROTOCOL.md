# Live gas-funded K08 seed with distributed G3 and TreePM

Registered on 30 December 2026 at `68cf64024` before running live cases.
Use the [dense G3 box](../stellar-mpi/PROTOCOL.md), retaining the 16³ gas
cells, 16³ dark particles, binary64 periodic moving Voronoi mesh, γ = 5/3,
zero UV, physical units, shared gravity clock, random key and target mass.
Start at a = 0.01. Use three intervals of Δa = 10⁻⁷. At a = 0.0100001
select the minimum of the live specific TreePM potential in a sphere of
2 physical kpc/h around dark index 4095, before the new stellar births.
Follow the [K08 prescription](../../../docs/galaxy/COSMIC_BLACK_HOLE.md)
for assembly from the gas, capped per donor. No winds, magnetic field,
merging, sorting, refinement or individual particle clocks.

## Independent cases

Use one executable. Submit cases concurrently to separate REANA workflows,
one CPU per MPI rank, 4 GiB per workflow, one Rayon thread per rank and
single-threaded auxiliary libraries.

1. Undivided gas and dark only, through the first endpoint.
2. Undivided G3 without a hole, through three endpoints.
3. Undivided G3 and live K08, through three endpoints.
4. The same live model on divided boxes of one, two and four MPI ranks.
5. Four-rank rejection and repair. Reject a rank-dependent dark anchor.
   Reject a rank-dependent endpoint and a bad metal fraction on one owner,
   first before seeding and then with a live hole. Keep the trial private.
   Repair the bad cell and compare all accepted endpoints to the clean runs.

## Checks fixed in advance

* Require identical ID-tagged record fingerprints across live layouts for
  gas, dark matter, stars, the birth table, current accelerations and the
  black hole. Include the hole mass, metals, position, velocity, activation
  state and force. All ranks must agree on the replicated hole state,
  last and total transfers and sample. The hole occurs once in gravity,
  momentum, kinetic energy and every mass or metal inventory.
* Compare all integrated budgets, sample fields, SFR, energy and momentum
  to the undivided live reference with relative tolerance 10⁻¹¹. Use the
  [G3 binding scale](../stellar-mpi/PROTOCOL.md) for a difference of two
  large binding energies. Require identical zeros.
* Require positive stellar births, positive gas-funded seed mass and metals,
  subsequent hole drift, and a host below the activation threshold. The
  stellar host uses actual particles in the aperture. No active accretion
  or AGN heat is expected or qualified here.
* Require gas plus stellar plus hole mass to agree with the initial total
  to 10⁻¹¹ relative. Include the smooth enrichment in the corresponding
  metals check. At step one compare the gas debit to the hole mass and
  metals using the undivided G3-only inventories as the reference scales.
  Check the first stellar catalogue against G3 alone.
* Against the unsourced first endpoint check each canonical momentum
  component and thermal plus kinetic plus owed energy, including the
  recorded scaled stellar and hole source changes. Use 10⁻¹¹ of the
  corresponding unsourced magnitude. Check the first binding debit against
  the change in released energy using the bounding scaled potentials.

This exercises a selected halo proxy on a synthetic dense lattice. It does
not measure galaxy formation, large-rank performance, BH duty cycles,
feedback convergence or cosmological validation.
