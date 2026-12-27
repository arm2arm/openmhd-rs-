# A separate atmosphere construction test for the layered disc

Registered 27 December 2026 after the first layered atmosphere failed.
The [original rule](GRADED.md) remains unchanged and that trial is stopped.
The [disc quadrature](LAYERED_DISC.md) is held fixed. Neither hydro control
nor either magnetic run is released.

## Question and single candidate

Can the ambient sizing rule respect the nominal volume per disc site,
when the 12 nearest neighbours can all lie on the same vertical line?
In an interior column the 12th neighbour is only 30 pc away, so the
original rule can request a pitch of 16.5 pc. A 100 × 100 × 5 pc prism
has a volume-equivalent length of about 36.84 pc. This number comes from
the independently selected local spacing, without fitting the atmospheric
site count. It is not the measured h of a Voronoi cell.

Use the same unaltered two input digests from the whole-sample preflight.
Change only the initial length at a disc generator to

```text
a_i = min(W/16, max(0.55 d_12,i, (0.100 × 0.100 × 0.005)^(1/3) kpc)).
```

Evaluate the product in the displayed order and use binary64 cbrt.
Apply the floor only for this candidate in the 500 kpc box. Continue to
reject tiny or coincident original pitches before applying it. Retain the
0.18 slope, exclusion rules, deterministic stream, order, open intervals,
protected layer, 8,000,000 cubes and 999,999 atmospheric sites. Raising
some initial lengths preserves the 0.18 Lipschitz bound on their lower
envelope. It can change every subsequent proposal by changing the tree
traversal. A coarser atmosphere might enlarge two-ring supports or leak
field. No owner may be omitted and the 256-owner cap is unchanged.

## Independent cases

Freeze a new executable and verify its test inventory on REANA.
Use separate workflows for each control, one CPU, one Rayon and native
thread, 4 GiB. Keep the three original graded library controls. Add
one check against an exhaustive shifted envelope on thin columns,
one check for the unchanged sparse limit and one for rejection of unsafe
raw pitches. Require each control to pass. Use the same input assertions
as the [first budget test](REDESIGN.md) and a separate one-CPU workflow
with 8 GiB and 1,800 s timeout for the full site proposal. Require the
same disc digest and count, before consuming any atmospheric points.
Record the accepted atmosphere digest on success. Stop on either budget
failure with no mesh allocation or change to the cap.

Success permits only preparation for a full geometry diagnostic after
source review, resource assessment and fresh preflight. It cannot
establish whether the cells retain resolution during motion. The existing
mass-based adaptation check, wall operators, all field measurements,
matched controls and coupled gates are separate.

## Site result

The [independent review](VOLUME_GRADE_REVIEW.md) covers the test-only
candidate at `5b9ea66a`. The [workflow records](layered/volume-budget.json)
include the [immutable preflight](layered/volume-pilot.sh), each of the
six controls and the [site proposal](layered/volume-cost.sh). The
review found the mixed pitch transition and cube exhaustion covered
only by source inspection. The earlier failed construction remains
[on record](REDESIGN.md).

<!-- replay: python3 volume_report.py -->

All six atmosphere controls passed.
The volume-based rule produced 403,775 atmospheric sites and 2,585,239 total gas sites.
The ordered atmospheric coordinates have SHA-256 `183fd8efadcd860228713e217ee22bdb84e451bb5f3a642e15fb327bc993d6b3`.

Both sampled input digests matched the [whole-disc check](LAYERED_DISC.md).
The recorded site generation time for the test was 27.92 seconds.
The number of gas sites below half the original mass target is unchanged.
This permits preparation of a separate frame-zero diagnostic, with the
site hashes checked before allocating any cells. No tessellation, mass
assignment to the atmosphere or magnetic step took place in this job.
