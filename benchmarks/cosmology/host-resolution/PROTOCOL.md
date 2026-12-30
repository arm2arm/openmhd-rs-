# Host sampling and common selection for item 10

Registered before extracting any new halo population statistics.
Archive-only, no star-formation model, no physical acceptance threshold.
Follow the [item 9 gate audit](../source-transfer/GATES.md). Production C3
and a zoom remain disqualified. Restrict conclusions to sampling.

## Datasets and retained mass

1. Use the unrefined 50 comoving Mpc/h, Ωm = 0.308, Ωb = 0.0482,
   h = 0.678 gas-box snapshots from the [AREPO comparison](../gas-box/arepo/PROTOCOL.md)
   at 32³ and 64³ per species, separately for 24caf2695 Collapsing
   and AREPO 351aa811. Keep all 12 available 64³ outputs and the
   32³ endpoints. Report actual epochs. Never join particle identities
   by row across snapshots. Exclude the withdrawn refinement and Angled
   trials. The 128³ Flow measurement has only a peak profile in this
   archive. No 128³ population will be inferred.
2. Repeat the original periodic DM FoF construction at link = 0.2
   of mean spacing with binary64 positions. Verify z = 0 top ten
   and counts ≥100 against the four published rows and their hashes
   against the aperture archive at 46a15017a. Use A's parent catalogue
   at 34762b2a8 for geometry, retaining all groups with ≥64 particles.
   Leaders are snapshot-local row identifiers only. No mass matching,
   stellar association or comparison of individual hosts.
3. Compare the native cuts of 64 (observer retention) and 100
   (gas-box comparison) against the *same DM mass* selection at each
   resolution. A 32³ particle is eight 64³ particles of the same
   species. Thus the respective common cuts are 64/512 and 100/800.
   Apply integer multiplicities, checking actual equal-mass ratios and
   reporting the native physical masses and any rounding. Use half-open
   intervals. Report missed lower-mass coverage, abundance per volume,
   common counts and mass fractions of retained FoF groups. For 64³
   record the evolution of the counts at all four cuts. No count
   fraction is an estimate of completeness relative to true galaxies.
4. For each retained group sample gas centroids at distance ≤ R90 about
   A's periodic centre. Use compare.py's AREPO shift correction.
   Apertures are independent sampling probes and can overlap. Do not
   add their inventories. Record cell count, effective count
   (Σm)²/Σm², R90 in softenings, R90 divided by the median cube root
   of cell volume and the maximum physical density. Report counts
   strictly above the ionized, zero-UV density threshold taken from
   [the G3 worker](../source-transfer/rows/early1.txt), converting
   every density with a⁻³ and h². Also report whole-box maxima and
   exceedance counts, including gas outside hosts. A density crossing
   alone never implies a cloud or a star. Keep empty apertures and
   their missing spatial and density measurements.
5. Tabulate the 32³, 64³ and 128³ nominal gas, DM, spacing, PM and
   force sampling with the [Flow summaries](../gas-box/README.md).
   Report the measured peak R200/ε and count radial shells with
   nonzero gas centroid mass in the ten bins. Use ε = 0.04 spacing,
   PM width = half spacing. No association across peak measurements.

## Finite volume and collisionless context

Use the [C1 history](../nonlinear-clock/softening/histories/PROTOCOL.md)
three saved epochs and twelve clock/softening choices. Record the ranges
of counts in the registered 128–255 and 256–511 bins. Verify all seven
bin counts for the ε = 0.02 endpoint catalogues against A's retained
group archive. Keep the failed count. In each of the four a = 1
catalogues, assign centres in the 100 Mpc/h cube to eight disjoint
periodic half-open 50 Mpc/h cubes. Repeat with all eight combinations
of origin shifts 0 or 25 Mpc/h on each axis. Show means, ranges and
the number reaching the existing C1 reference population of 20 in each
bin. Every tiling must recover the full counts. These shifted subvolumes
overlap and omit independent long-mode realizations. They are neither
independent surveys nor a variance calibration. C1 particles carry
total matter. Compare to C2 only through explicitly labelled sampling
equivalents, never as paired halo masses.

## Controls

Use the unchanged archive readers for read-only extraction. Save
compact catalogues and raw hashes so the selection and finite-volume
reduction can be repeated independently on REANA. Run isolated REANA
preflight for the Python sources and separate manufactured controls
for boundaries, missing or incomplete selections, invalid mass ratios,
empty apertures, effective counts, density conversion and periodic
tiling. Verify before reducing real data. Use one CPU, one thread per
library and 1 GiB per workflow. Compare the independent reductions with
the archived statistics and preserve any discrepancy.

### Input precision note

Archive inspection after registration reveals that the two nominally
eight-to-one DM masses differ from that ratio in the last binary64
places. Before counting selected groups, also tabulate strict cuts at
the larger of the two rounded physical mass floors at each cut. Use
integer ratios of the stored binary64 masses for ceiling division,
without a tolerance. Keep the nominal integer selection primary.
Differences reflect the injection convention, not a physical threshold
change. Reject non-dyadic side ratios and mass ratios inconsistent
with a uniform grid beyond floating-point summation error.
