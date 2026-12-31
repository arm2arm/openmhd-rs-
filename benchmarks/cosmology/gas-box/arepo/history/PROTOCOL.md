# When do the largest halo measurements separate?

Registered 30 December 2026 UTC at 23cf29e01 before measuring the
intermediate snapshots. Only the archived, unrefined 64³ pair from
[the original comparison](../PROTOCOL.md). Retain 5/7 including both
misses. No new evolution, steering, adjustable tolerance or new verdict.

## Which rows can be followed?

Check the 24caf2695 binary layout, 351aa811 AREPO headers, parameter
file and all 12 scheduled outputs in order. Check actual scale factors
against the schedule, distinct mutual nearest outputs, distance in
log a relative to the nearest adjacent gap and against the maximum
AREPO step 0.005. Do not silently align adjacent snapshots, interpolate
or claim exact simultaneity. Exclude mismatched epochs. Use the same
period 50 comoving Mpc/h, 10¹⁰ solar masses/h, km/s, γ = 5/3 and
temperature conversion and periodic AREPO gas centroid correction as
in compare.py. Verify box, cosmology, units, counts and redshifts,
and compare the saved ICs to every source row through start.py's
conversion, including the dark displacement from the gas sites.
Check ID range and uniqueness in every AREPO file. Sort ICs by type
and ID before comparing. Report shifts and a phase check at each
output using dark CIC on 64³ and the real normalized Fourier cross
product for 0 < |k| < ¼ Nyquist, plus a periodic half-box x translation
as a negative control.

AREPO dark IDs are expected to equal N + 1 + zero-based dark IC row,
N = 64³. In cosmic-box the initial rows are Morton ordered. The
nonstellar loop calls Universe::sort every 64 steps and saves only
mass, position and velocity. Check mass uniqueness, actual epochs
and step numbers. No identification by present-day row or nearest
particle. Test IC correspondence by contrasting each genuine dark ID
with a cyclic one-row offset and, where no intervening sort occurred,
check periodic position agreement by ID. Stop exact two-code tracking
after ordering is lost. No inference of gas ancestry.

## Host history

Anchor at each registered z = 0 halo from judge.halo. Reproduce the
[previous native and common spheres](../APERTURES.md). Keep the
AREPO dark IDs inside or on its final sphere. At every earlier epoch
build periodic dark friends-of-friends groups in each code with the
original link 0.2 of the spacing. The AREPO main candidate is the
group contributing most final member IDs. Break ties by larger group,
then smaller label. Report best and runner-up counts, mass rank,
final member fraction, overlap with the next saved candidate by ID
and both denominators. Also locate the final cohort in the initial
conditions and at each output by its circular mean and periodic radii.
Record the ID set and a digest of every selected group.

Use group circular means for the positions, and resolved groups
of ≥100 particles for cross-code matching. Seek the nearest resolved
OpenMHD group to the main candidate. Record the reverse nearest,
runner-up distance and size, individual bulk peculiar velocities and
separation. Estimate centres from each seed with judge's six shrinking
spheres and 20 iterations at each radius, then apply its outermost
200-critical rule. Final centres and radii always use the original
judge result, checking the seed against it. A resolved spatial
association requires both groups resolved, strictly dominant AREPO
overlap, mutual nearest means, nonempty centring and centre separation
below the smaller R200. Flag missing or ambiguous associations.
Record adjacent overlap separately, including retention of at least
half the smaller group. Spatial associations are conditional analogues.
There is no claim of an exact second merger tree.

## Mass and thermal histories

For every epoch report a fixed 1 and 2 comoving Mpc/h aperture around
the AREPO final cohort's current circular mean and whole-box gas metrics.
For resolved associations also compare each native sphere, the smaller
R200 around each centre, and the same periodic midpoint at 0.5, 1
and 2 times that smaller radius. Use inclusive mass and strict interior
gas for temperature and gas fractions as before. Report dark, gas and
total mass, dense share (density ≥1000 times the current box mean gas
density), dense and other temperatures, mass-weighted total temperature
and per-bin cell counts. Empty temperatures remain missing. Compare
within-bin and weight effects in matched spheres. Separate the native
mass gap into radius, centring and common-sphere differences. Track
the shell from one to two common radii to test redistribution. Quote
AREPO minus OpenMHD with OpenMHD denominators. Report first departures
and returns past 5% mass and 10% temperature as descriptive landmarks
only. No new limits on earlier epochs or fixed-aperture observables.
If temporal support fails, bound the inference to the available
outputs. No inference of individual exchanges between codes from
cumulative mass or from a difference of shell counts.

## Controls and receipts

Run independent synthetic controls for periodic centres and matching
across a seam, ID range and permutations, dominant-group and adjacency
logic, unequal clocks with a missing output, phase shift, aperture
edge inclusion and temperature weighting, and no-halo paths before
scoring. Run each as a separate concurrent REANA workflow, one CPU,
2 GiB and one thread each for BLAS, OpenMP, Rayon and the test runner.
Use only read-only reanalysis for the two native series. Record
hashes, source commits, commands and scope of every identifiable result.
