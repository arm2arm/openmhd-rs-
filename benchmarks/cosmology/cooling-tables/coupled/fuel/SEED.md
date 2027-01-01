# Does the half-cell cap delay K08 activation?

Follow-up to the [uniform lattice prediction](KERNEL.md), 1 January
2027. Exercise only the actual divided gas and K08 source at a = 0.252.
Use the same periodic 4 comoving Mpc/h cube, staggered gas lattice,
γ = 5/3, h = 0.678, carbon tracer 0.015 and total gas mass
85.24035304493192. Set the uniform gas to rest with scaled thermal
energy per mass 60000 (km/s)². This prescribed state tests removal
of gas by the source independently of gravity and thermal evolution.
Use the original central position, a stellar aperture of mass 1.2,
the 40-neighbour gas kernel and 1 Myr source calls at fixed epoch.
No stellar mass forms. This experiment has no evolving dark matter,
radiation, gas motion or expansion. Count source calls, not elapsed
cosmic time.

Start with separate 16³ jobs on one and three MPI ranks. Require
each first transfer to match the analytic minimum of the seed mass
and the half-cell capacity. Require the initial and next kernel
density ratio and both radii to match the independent lattice
calculation within 10⁻¹⁰ relative. Require identical histories across
ranks. If both pass, repeat at 32³ and 64³, on one and three ranks
each. At 64³ require a partial first transfer and delayed activation.
For every job stop after the first active transfer, with a bound of
64 calls. Record failure to complete within this bound. Require no
accretion or heat before activation, positive rates and growth on
the first active transfer, positive final gas masses and heat,
and closure of mass, carbon and scaled energy including the hole
to 10⁻⁹ of opening values. No minimum active rate is fitted.

Use one REANA workflow per case with four CPUs, 8 GiB, one worker
per process and library, and 900 s. Build separately on four CPUs
and 16 GiB. Keep the 32³ and 64³ projections separate from the
original expanding runs.
