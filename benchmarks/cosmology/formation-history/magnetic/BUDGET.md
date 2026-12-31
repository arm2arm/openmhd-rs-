# Stellar yields and the effect of resolution

31 December 2026 UTC. This is a follow-up analysis defined after
seeing the 32³ runs and the first 64³ endpoints. Use existing REANA
measurements. It adds no acceptance criterion to the frozen tests.

At each resolution and on eight ranks use zero UV, direct synthetic
UV and the fine H/He grid. At each accepted source time check the
metal inventory against the cumulative yield. The parents contain
no metals. The black hole is seeded only once, and these histories
must have zero accretion for this two-reservoir accounting to apply.
Report the largest absolute residual in M☉, its fraction of total
metals produced, and how the yield divides between gas and stars.
Integrate the gross, returned, expected locked and sampled stellar
mass rate densities independently over time. Compare to the final
mass ledgers and retain the sampled birth epochs. Use 10¹⁰ M☉/h,
h = 0.678, 50 comoving Mpc/h, and 31,557,600 s per year.

Also compare the four illuminated magnetic endpoints to the
[earlier nonmagnetic histories](../../cooling-tables/coupled/README.md).
Require matching parent, runtime arguments except the magnetic seed,
radiation, cooling identity, initial baryon inventory, eligibility
threshold, thermal reader, rank count and final scale factor.
Verify the manifests, digests and thermal receipts. Keep the two
code versions separate. Measure discrepancies in adaptive epochs,
stored heat, temperatures, source rates, metal and sink masses.
Do not infer a magnetic effect from a comparison between builds.

Report signed changes relative to the reference, with absolute
differences when a reference vanishes. Compare the two mass
resolutions directly for the magnetic runs. These are measurements
of sensitivity to discretization, sampling and model choices over
a short interval. They cannot qualify galaxy statistics.
