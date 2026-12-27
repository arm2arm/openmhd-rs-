# Dust crossings from archived projections

This is a retrospective measurement registered before reducing the projected
densities. The [existing RMS results](../../dust-layers/README.md), some
history entries and the [earlier comparison](../README.md) were already
known. The aim is to recover the dust crossing in the convention of
[Riols et al. 2020, Eq. 23](https://arxiv.org/pdf/2003.01167#page=6)
from a **single** full horizontal projection per run. It is not possible
to recover their simultaneous gas fit, time-averaged settling or Eq. 25
dust velocity covariance from these maps.

## Inputs and provenance

Use E, F, D and G in that order. All four have an unmagnetized 20 × 20 × 6
box, β = 10, Ω = 1, initial isothermal speed one, 1% dust relative to gas,
joint self-gravity and reflecting gas walls. The grain stopping time uses
the isothermal sound speed. Distances below use the initial height H₀.
Keep the [original](../../dust-layers/PROTOCOL.md) cell-resolution flags,
including G's upper limit, and all earlier energy and width failures.
These are different conditions from the published β = 20 runs.

* [The figure arrays](../../../../paper/final/data/dust-sides.npz)
  (SHA-256 `8f68f7416c0c04fa1cf7eb53021e0330440b649f798a81ff91bf6e4f052bdffe`)
  store linear density averaged along y **before** colour scaling.
  [The projection builder](../../../../paper/final/figures/make_layers.py)
  reads Ωt = 200 pictures with binary32 cell quantities and deposits
  each cell's dust mass on a 4 × 4 array of offsets in its equivalent
  cube. It wraps x and clips z at the walls. The exact polyhedron
  intersections and original cell snapshots are unavailable.
* Check the figure data, builder, [disc output definitions](../../../../crates/galaxy-sim/examples/disc.rs),
  [layer measurement](../../dust-layers/layers.py), [gas table](../../dust-layers/gas.tsv),
  [observer conventions](../../dust-flux/reduce_flux.py), parent reader and
  [hash inventory](../inputs.sha256) against frozen SHA-256 values before
  reduction. Use the parent reader to check the original histories and
  layer table, including their compressed byte hashes and restart handling.
  Require the complete Ωt = 0 to 200 history of each run at spacing 0.1.
  The final dust surface mass and centroid RMS height come from this same
  final epoch. The map time is assigned by the archived builder and is
  not encoded separately inside the NPZ.
* [The layer table](../../dust-layers/layers.tsv) and the four 60-bin gas
  profiles use 51 pictures at spacing 2 over Ωt = 100 to 200. The gas
  bins store mass, with a different deposition rule based on continuous
  overlaps. Keep these records in their own time window.

## Reduction fixed before measurement

For each finite, nonnegative binary64 array of shape (60, 200) form
ρd[j] by averaging over its 200 x columns. The 60 cells have width
Δz = 0.1 and centres z[j] = (j + ½)Δz − 3. Check Σd = Δz ∑ρd against
the final history to relative error ≤ 10⁻⁶, allowing for binary32
picture conversion of dust density, gas mass and gas density. Report
the profile RMS √(∑ρd z² / ∑ρd), the signed difference from the
history's centroid RMS and the distance of the density peak from zero.
There is no equality check between heights measured with distinct
spatial kernels.

Estimate ρd(0) by the mean at ±Δz/2. From this interpolated value at
zero, move separately in each direction and linearly interpolate the
first downward crossing of exp(−½) ρd(0) between adjacent samples.
Record both positive distances, their arithmetic mean Hd, the signed
difference (positive side minus negative side), the brackets and the
number of downward crossings on each side. Preserve an undefined
crossing as null, including a nonpositive central density or a missing
bracket. Use no symmetry constraint, peak recentering or floor. Report
Hd relative to the **same map's** RMS. Recompute all map quantities
after averaging adjacent pairs of z rows into 30 bins, aligned with
the walls. Report the signed coarse minus native change and preserve
the column mass. This tests measurement sensitivity to binning on
one field and cannot establish physical grid convergence.

Separately, divide the mean gas mass in each bin by 20² Δz. Check the
column against the mean history gas column at the same 51 times to
relative error ≤ 10⁻⁵ and the binned RMS against the tabulated gas RMS
to relative error ≤ 2 × 10⁻⁵, allowing for six-significant-digit tables.
Fit log ρg = a + b z² by ordinary unweighted least squares on all
centres with |z| ≤ 1, following the [observer](../../dust-flux/PROTOCOL.md)
on this even grid. Report Hg = 1/√(−2b), the log residual RMS and the
ratio of fitted to RMS height. Report null for a missing positive
fit sample or nonnegative slope. Repeat with the same conservative
coarsening and report the change in Hg. Never divide the endpoint
dust height by the time-mean gas fit. Leave simultaneous Hd/Hg null.
No measured St, speed or diffusion coefficient is inferred from density.

## Reproduction and controls

Stage `profiles.py` and `test_profiles.py` together for each independent
REANA unittest method in class `Profiles`, one CPU and thread, 1 GiB.
Synthetic controls use only the standard library. Run the archival
reader in the repository with Python 3.9+ and NumPy, from this directory.

```sh
python3 -B test_profiles.py Profiles.test_gaussian_width -v
python3 -B profiles.py > results.json
```

Status 0 means the archived inputs and accounting are consistent.
An invalid archive or accounting discrepancy gives status 2. There is
no new physical gate or revision of any historical decision.
