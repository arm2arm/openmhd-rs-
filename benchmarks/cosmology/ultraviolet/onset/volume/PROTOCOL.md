# Which gas still forms stars at a pressure-matched threshold?

Registered 1 January 2027 for #546. The earlier [onset scan](../README.md)
used all supernova energy in the thermal source. The expanding
50 comoving Mpc/h boxes reserve 25% for winds with mass loading 2.
Recompute the onset with the actual thermal share before comparing
the dense gas. Keep all production settings and checkpoints unchanged.

## Material and crossed comparison

Use the five retained direct primordial endpoints at a = 0.205.
At 64³ use the [zero, public, fine and resume cases](../../evidence/cases.json).
The public and changed-rank resume endpoints have the same gas rows.
At 32³ use [low-direct](../../../cooling-tables/coupled/lower/cases.json).
The separate paired-clock jobs retained aggregate histories only.
Do not reconstruct their gas from summary statistics.

Verify each checkpoint digest and each gas page, ordered gas hash,
mass, thermal inventory, dense mass and count against its archive.
Check wind settings, aperture and background identity. Use proper
SI units, f64, γ = 5/3 and the gas thermal energy after subtracting
bulk kinetic energy. Leave deferred work untouched. Require exact
counts, digests and agreement within 10⁻¹² relative on positive
inventories. Take the union of cells denser than the lowest tested
threshold or carrying any cold mass. Every other cell is ordinary
at fixed volume, starts without clouds and cannot form stars or
increase its density under the smooth source alone.

Cross both zero radiation and the existing synthetic background
at this same epoch with each of the following thresholds.

* Fixed ionized calibration with zero UV at z = 0 as used in the box.
* Recompute the ionized match with the endpoint radiation and CMB.
* Match the network's ordinary 10⁴ K energy at the endpoint.

Use the actual G3 thermal parameters after reserving the wind share.
Use one signed Compton exchange. Require a unique covered atomic
pressure root, a relative pressure mismatch below 10⁻⁹ at both
endpoint matches against their respective targets, and agreement
of all thresholds with an independent Python bisection within 10⁻⁸
relative. Require the fixed threshold to match each checkpoint
within 10⁻¹². Report its actual pressure jumps. Do not select any of
the earlier incomplete thermal-balance branches.

## Smooth response

Use the production Interstellar integrator for 1 Myr at fixed volume
and redshift, starting each trial from the identical measured state.
Use one, four and eight equal calls with internal adaptive steps.
No random draws, kicks, gravity, transport, sinks or further expansion.
Include smooth star formation, immediate return, evaporation, radiation,
metals and thermal supernova energy. Book the unused wind credit
separately. These are local response measurements. They cannot
predict the result of changing the calibration throughout a trajectory.

Require final positive gas and heat. Audit each selected cell's gas
plus locked stellar mass, carbon-independent total metals including
stellar packets and yield, and thermal energy plus stellar cloud
energy, wind credit, net radiation and full supernova input within
10⁻⁹ of opening gas mass or heat. Report initial eligibility, regimes,
cloud mass, gas mass, gross and locked stellar mass and wind credit.
Compare the four- and eight-call total formed mass to 1% relative
to the latter, requiring exact zero when both vanish. Preserve every
failed comparison. Require identical measured responses on the
public and resume states. No scientific sign is required.

Build and test on REANA with four CPUs and 16 GiB. Use one concurrent
job per independent snapshot with one CPU, 4 GiB, a 900 s limit and
one thread per library. Each job evaluates all six treatments together
so they share the exact same input cells. Reduce the five small
reports in a separate job on REANA.
