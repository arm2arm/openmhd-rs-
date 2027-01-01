# Active radiation with an evolving field at redshift four

Registered before transfer or evolution. Follow the [matched 32³ parent
and source configuration](../../cooling-tables/coupled/VOLUME.md).
Keep the non-radiative parent bytes, units, EOS, moving mesh, eight MPI
ranks, one thread per rank, joint short gravity with η = 0.001 and
depth 8, target 0.1, random seed 17, wind fraction 0.25, loading 2,
and K08 anchor 13041. Start at a = 0.2 with a uniform comoving
1e-14 h G field along +z. Use the same nonzero seed in every run.

1. Require the basic magnetic stellar tests, a working MPICH driver and
   the existing UV and fine grid checks. Transfer the public synthetic UV
   and fine H/He interpolation cases without advancing. Check the original
   owner rows, 1e-8 volume tolerance, field energy and uniformity, source
   and radiation identities, zero initial source ledgers, all page
   digests and no births. Use the existing zero-UV controls as well.
2. Require the short coupled MPICH controls before advancing. Compare
   zero UV, direct H/He with synthetic UV at 0.05 dex, and the same UV
   with the fine H/He grid through a = 0.205. Independently evolve the
   synthetic direct case to the required K08 seed endpoint a = 0.202,
   then resume on four ranks to a = 0.205. No restricted rates.
3. Require finite valid gas, field and particle records, positive pressure
   and field energy, box volume and baryon drift within 1e-9, correct
   clock and source identities, all page checksums and reported
   normalized divergence. Compare the direct and restarted physical
   row hashes exactly and report any differences. Retain the previous
   5% bound on fine versus direct final heat, integrated heating,
   cooling and expected locked mass, with a pair of zeros counted as
   agreement. Report the gas and stellar fractions, black hole mass,
   temperature proxy, metal mass and field changes.

This is a short control for coupling and restart with a weak field.
The parent resolution need not produce stars. The assumed fixed
threshold, synthetic ionizing history, passive metals and lack of
self-shielding limit any interpretation. No C2 or C3 gate changes.
