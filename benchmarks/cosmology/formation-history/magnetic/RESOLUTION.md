# Coupled field on the 64³ counterpart

Frozen before transfer. Repeat [the 32³ experiment](RADIATION.md)
on the [matching C2 parent](../../cooling-tables/coupled/parents/PROVENANCE.md)
with 64³ gas and 64³ dark rows in the same comoving cube. The parent
SHA-256 is `ad00da80139ff88a8ec16dd4b2630e0c45b5b96e21e17953e176166f99f173f8`.
Keep the carried magnetic model, weak seed, source parameters, dates,
thresholds, wind controls and particle clock. Follow the original 64³
parent's spatial resolution with 128³ PM, 0.03125 Mpc/h softening and
dark anchor 126830. This matches the large-scale phases. The anchor
match is spatial and does not establish common halo membership.

Use 16 ranks with one thread each and 32 GiB per independent REANA
workflow. Before advancing, verify all three transfers at this
resolution and the short coupled control. Require the coarse grid of
gas cells to pass its continuation and the interpolation limits.
Run the same zero-UV, direct synthetic UV and fine H/He cases to
a = 0.205. Retain the same criteria on gas, field, clock, ledger,
interpolation and transfer as for 32³. The rank-switch test is separate
on 32³. Measure thermal, star formation, sink, magnetic and metal
differences with the two mass resolutions. Compare within each mesh
before comparing between meshes. No minimum star count or accretion
is assumed. These two short histories cannot establish physical
convergence or the redshift dependence of galaxy formation.
