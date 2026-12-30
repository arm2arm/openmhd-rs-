# Matched interpolation control in the redshift-four parent

30 December 2026 UTC. This is a separate, bounded part of #547.
First require the [source checks](PROTOCOL.md), five public UV unit
methods and a clean Linux MPI build. Use the same input, synthetic UV
D = 0.05, winds, K08 seed, particle blocks, 8 ranks, solver profile and
8 CPU / 24 GiB resources as the [UV volume](../../ultraviolet/PROTOCOL.md).
Run a zero-duration transfer through each generated grid before advancing.
Require the same initial physical rows, volumes to 10⁻⁸, the correct UV
and grid digests and an empty ledger. A failed transfer stops advancement.

## Comparison

Run three independent workflows with identical starting phase and seed.
The first solves primordial H/He directly, the others use the coarse
and fine `ThermalHistory::z4_control` grids. Both gridded controls
use the [same public generator and table contract](../MODEL.md) on
six redshift nodes from 3.875 through 4 at spacing 0.025. Logarithmic
density grids span 10⁻³⁴ to 10⁻¹⁶ kg/m³ at 8 and 16 intervals per decade.
Temperature spans 0.01 to 10¹⁰ K at 24 and 48 intervals per decade.
The grids are logarithmically spaced, interpolation weights are linear
in physical coordinates. Include redshifted CMB once. The existing
ionized threshold stays fixed for matched eligibility. All runs transport
metals but the benchmark uses primordial rates at Z = 0. The independent
hot carbon check exercises a composition-dependent source.
None of these calculations models metal lines or shielding.

For every run require a = 0.205, finite states, positive thermal energies,
volume closure and final and integrated baryon errors below 10⁻⁹. Compare
thermal energy, gross integrated heating and cooling and expected locked
stellar mass to the direct solution. Require < 5% relative error for
each fine value, with smaller errors than coarse or < 0.1% already.
Report any failures. Report actual stellar draws separately, along with
BH growth, gas above the threshold, density and thermal energy per mass
quantiles, gas metals and star formation per volume. There is no
minimum BH mass growth or sampled star count.

This changes the table resolution only. A single fluid resolution,
short continuation, passive metals and an inactivated sink cannot
qualify the physical enriched galaxy-formation history.

## Matched lower resolution

Before the 32³ transfer, register the [archived counterpart and its
two independent checks](parents/PROVENANCE.md). The 32³ initial sites
coarsen the same 128³ phases. Use identical public UV, source parameters,
a = 0.2 to 0.205 and grids. The driver scales the TreePM mesh to 64 and
the comoving softening to 62.5 kpc/h. Use dark row 13041, the nearest
periodic position to the high-resolution seed anchor, 0.10273 comoving
Mpc/h away. Halo identity across the two volumes is unknown.

Repeat both transfers before the three low-resolution cases. Retain the
same accuracy limits as the 64³ experiment. If the direct calculation
forms no stars, record the absolute integral of the expected locked mass
instead of dividing by zero. Require exactly zero on both grids in that
case. Do not prescribe an SFR or an accretion trend across resolutions.
A difference between two short continuations measures resolution sensitivity
and cannot establish convergence.
