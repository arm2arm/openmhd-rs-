# Observing an expanding periodic cube

[observers.py](observers.py) uses the standard library and
[the parent catalogue's periodic distance](../parent-halo/parent_halo.py).
Keep the sibling directory, then run on archived inputs.

```sh
python3.12 -B observers.py /path/to/manifest.json > measured.json
```

All paths are relative to the manifest. Use an array of independent runs
with unique names. An example **layout**, with illustrative metadata, is

```json
{"runs": [{
  "run": "box-a", "side": 64, "box": 50, "units": "1e10 Msun/h, comoving Mpc/h",
  "start_a": 0.015625, "h": 0.678, "holes": true, "winds": true,
  "initial_baryons": null, "segments": ["start", "resumed"],
  "snapshots": [
    {"a": 0.5, "step": 800, "halos": "fof-800.json", "particles": "live-800.json"},
    {"a": 1.0, "step": 1900, "halos": "fof-1900.json", "particles": "live-1900.json"}
  ]
}]}
```

`side` labels the initial linear resolution per species. Use distinct runs
even for different random seeds at one resolution. Supply either or both
of `segments` and `snapshots`. The output binds the manifest and files by
SHA-256 and keeps separate arrays for source steps and snapshots. No
interpolation, pooling of repeated volumes or weighing by number of
steps. Compare only common epochs and proper-time windows with equivalent
initial conditions, tracer mass cuts and physics. The 64-particle floor
alone selects different masses at different resolutions.

## Native histories and baryons

Use the [G3](../../../docs/galaxy/COSMIC_STARS.md) driver files, including
the optional [K08](../../../docs/galaxy/COSMIC_BLACK_HOLE.md) and wind
tables. Each segment directory holds tab-separated tables with headers.
The required fields are in `FIELDS`. Full driver headers are supported.
One append-only output directory is one segment. When combining successive
exports, start at accepted step one with zero cumulative source counters.
Only exact parsed repeat records across segments are coalesced. Gaps,
divergent overlaps, duplicate births within a part, missing steps in a
supplied birth census, decreasing cumulative transfers and inconsistent
durations are errors. If an appended retry repeats steps within one file,
split the original blocks and include their headers before reduction.
No name or hash in a native TSV proves that two exports belong together.
Verify seed, units, start epoch, configuration and final checkpoint
independently. A missing final tail cannot be detected from a prefix alone.

* `sources.tsv` supplies step, scale factor, proper seconds and budgets.
  Use `dt_s`, never Δa, the gravity clock or wall seconds. For a mass
  increment Δm in code units the density is
  `Δm × (10^10/h) × 31557600 / dt_s / (box/h)^3` in
  solar masses per proper year per comoving Mpc³. Apply this to
  `formed` (smooth gross before instantaneous recycling), `returned`
  (smooth recycling), `expected` (smooth locked) and `drawn` (actual
  long-lived particle births). The last two use per-step increments,
  checked against cumulative counters. Check the first minus the second
  against expected and the native expected SFR before volume division.
  The mean uses final cumulative values and total elapsed proper seconds.
  Individual births have no independent measured gross pre-return mass.
* For this zero-initial-star model with no later stellar mass loss,
  cumulative drawn mass equals retained mass. If `births.tsv` is available,
  verify totals, counts, epochs and unique IDs. Its position is at birth.
  No current stellar positions are inferred from it. Without it
  `verified_births` is false. Changing the stellar evolution model would
  require a live inventory and a separate mass-loss and return ledger.
* `holes.tsv` supplies the live mass, seed and gas accretion amounts and
  aperture stars. Heat and swallowed internal energy do not remove baryon
  mass. Seed and accretion are already in the BH. `winds.tsv` supplies
  cumulative events and launched kg, converted by
  `1 Msun = (1.3271244 × 10^20)/(6.67430 × 10^-11) kg`. An event counts
  kicked matter again even if previously launched. Gas still contains it.
  `exported_wind_msun` is unknown because there is no flux surface.
* All source output masses use solar masses. The signed residual is
  gas + retained stars + hole − independently supplied initial baryons,
  converted from code units. Use the actual initial mass, never a fitted
  final mass. Components include their metals. Cold clouds remain gas.
  Do not add expected transfers, metals, kicks or aperture stars. Model
  loss through the box boundary and BH rest-mass loss are zero by design.
  A nonzero residual is an accounting discrepancy, not an observed loss.
  Missing initial mass leaves the residual null. With a missing enabled
  hole record the entire baryon sum is unknown. A missing enabled wind
  record affects kick diagnostics only. Disabled modes contribute zero.

## Coeval halo and carrier arrays

Use one JSON object per input. Both must have the same `meta` object with
exactly `run, side, box, units, a, step` as in the manifest and its epoch.

* The halo file adds `halos`, the retained array returned by
  `Catalogue.catalogue()` in the [parent tool](../parent-halo/parent_halo.py).
  Each row needs integer `leader`, `retained: true`, `centre` as three
  coordinates, `r90` and `fof` with integer `count` and `mass`.
  Use DM FoF with linking length 0.2 times mean DM spacing and at least
  64 members. Construct it from the *same run* using the supplied
  parent convention. The centre is the mass centroid in each axis's
  shortest covering periodic interval. R90 is the first radius containing
  90% of the DM group's mass. The horizontal mass is all DM in that FoF
  group, excluding baryons. This is neither M200 nor mass inside R90.
* The particle file adds `particles`, an object with optional
  `stars`, `gas`, `holes` arrays. Each live carrier needs a globally unique
  `id` string of 32 hexadecimal digits, a positive `mass`, and `xyz`
  in [0, box) on all three axes. Preserve the native EntityId including
  leading zeros. Native G3 birth and parent namespaces must be zero.
  For an unlabelled single hole supply a documented distinct persistent
  namespace. Use gas centroids. Supply every current carrier once per
  present component, including field material. Omission or null means
  missing. An empty array asserts known zero. There is no separate wind
  particle family. With histories, component totals are checked against
  the common source epoch when available, and stellar IDs and masses
  against the birth list when supplied. Metadata matching cannot verify
  the provenance of a falsely relabelled catalogue.
* Pairs and field inventory use the original code units. Inside means
  minimum-image distance ≤ R90. Count a point in overlapping apertures
  once, at minimum distance/R90 then lowest leader. Report overlap counts,
  unassigned mass and complete component totals. Each field plus the sum
  assigned must reproduce its component. Include haloes with no assigned
  stars. These are exclusive geometrical associations and can include
  satellites. No binding, galaxy finder, selection correction or density
  profile is inferred. A current-position exporter is required for future
  production snapshots. This reader does not parse binary restart files.
