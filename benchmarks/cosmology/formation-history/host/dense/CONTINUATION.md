# Source continuation in a halo with gas above the threshold

30 December 2026 UTC. The [selection rule](PROTOCOL.md) picked
[redshift four](evidence/z4.json). Its winning group contains 203
dark particles, 116 gas cells and four dense cells, with 12.34121
units of 10¹⁰ solar masses/h of dense gas. Use its preselected
dark row 126830. The comparison at [redshift five](evidence/z5.json)
had no eligible host and [redshift three](evidence/z3.json) had
five. This is a separate parent. Row numbers can change across
the source-free snapshots.

## Frozen choices before source evolution

Use `a-0.2000.bin`, matching the digest, volume and states in the
[registered inventory](inventory.json). Retain the same solver,
units, gas, gravity, wind and source prescription as the
[redshift-one comparison](../PROTOCOL.md). Use one rank-owned
particle catalogue, 8 MPI ranks on 8 CPUs, 24 GiB per case and
one thread per rank. Verify the initial state by comparing every
physical row, volume and empty budget with the same limits.
Preserve any failures and stop escalation on a failed prerequisite.

After that check use three separate concurrent REANA workflows
for the shared clock, particle blocks with η = 0.001 and the same
blocks with η = 0.00025. Maximum depth is eight. Evolve from
a = 0.2 to 0.205. Insert the K08 seed at a = 0.202, keeping the
245 physical kpc/h aperture and 1.2 × 10¹⁰ solar masses/h required
for accretion. Report the seed's group independently. The 0.1
stellar target, seed 17, zero UV, ionized threshold, kinetic
fraction 0.25 and loading 2 remain unchanged.

Require final and integrated baryon mass errors under 10⁻⁹,
positive gas heat, finite records, at least 90% retention of
the original dark members and the seeded sink in that group.
Report peak density, gas above threshold, cooling and total
stellar mass formed, returned, expected and drawn, global SFR
per comoving volume, halo stellar fractions, wind launches,
black hole activity and drift. Compare clock choices including
sampled catalogue changes. A measured rate and a stochastic
birth are separate outcomes. No minimum star count or feedback
is required for a valid measurement. Do not infer convergence
or a population statistic from this selected single resolution.
