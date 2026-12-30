# Stellar mass in periodic dark matter groups

Registered on 30 December 2026 UTC. This is a measurement for the
second C3 item. Keep the existing [rate history](../README.md)
and all scientific decisions.

Read one synchronized rank-owned source checkpoint. Group dark
particles using the [C1 convention](../../../nonlinear-clock/softening/histories/matched-objects/PROTOCOL.md).
The link is 0.2 times the initial mean dark particle spacing
in a periodic cube. Include the boundary, transitively connect
the pairs, name a group by its smallest zero-based dark row and
retain groups of at least 64 dark particles. Label any other minimum
as an explicit selection. This is a catalogue cut, with no claim
that 64 particles resolve star formation.

Attach each stellar particle, gas generator and existing sink
independently to the nearest dark particle within one link, breaking
exact ties by lowest dark row. Use current positions and masses.
Separate objects outside every link from objects whose nearest
particle is in an unresolved group. Baryons cannot connect groups.
Keep groups with zero stellar mass. Report dark, gas, stellar, sink
and total associated masses in solar masses and the allocated
fraction in stars. This is a friends-of-friends inventory. It makes
no spherical overdensity or gravitational binding cut.

## Controls before measuring any checkpoints

Use one REANA job per independent method with one CPU, one thread
and 1 GiB. Exercise a seam, a transitive link, a tie, an unresolved
neighbor, an isolated object, a zero-star halo, the 64-member cut,
and a separate all-pairs reference. Check page integrity, writer
order and invalid input. Stop if a control fails. Keep any earlier
failure with its cause.

Read the six original archives from the [formation-rate study](../results.json).
Authenticate the records, verify all page checksums and compare
the stellar, gas and black hole masses to the independently measured
ledger at the final epoch. Compare halo membership and all masses
between the one and three rank cold starts and between four, eight
and four-to-eight ranks at 32³. Require equal counts and identities,
and relative differences at most 10⁻¹¹ for nonzero masses.
Retain empty results. The two early steps of a cold box and the
artificial dense controls cannot establish a galaxy mass relation.

As a separate dark-only comparison, use a measured collapsed C1
endpoint with an independently archived group count. Require
agreement on the number of retained groups and compare their
membership sizes when available. Run no new evolution.
