# Parent halo matches and coarse-particle accounting

**29 December 2026 UTC · [C3 item 10](../../../docs/ROADMAP.md#c3--galaxy-formation-in-large-scale-structure) · diagnostic only.**
The registered median parent halo, 39454, has a unique reciprocal
match on all three comparison clocks. It retains 88.15% to 93.06%
of its FoF mass. The two deliberately selected merger cases show why
even a high retained fraction can be misleading. A secondary group
can send 96% of its mass to a larger object that ranks another group
first.

These are uniform-resolution collisionless C1 archives and synthetic
mass-transfer controls. **No zoom evolved and no physical contamination
fraction was measured.** The [C1 failure](../nonlinear-clock/softening/histories/overlap/RESULTS.md)
stands. This work closes no roadmap item.

[Registration](PROTOCOL.md) · [Reader](parent_halo.py) ·
[Target measurements](targets.tsv) · [Catalogue, rankings and initial IDs](report.json.gz)
· [Reproduction](REPLAY.md) · [SHA-256 inventory](SHA256SUMS).

## Measured parent and matches

The [four histories](../nonlinear-clock/softening/histories/PROTOCOL.md)
use the same 64³ dark matter particles and a 512³ force mesh in a
periodic 100 comoving Mpc/h cube. Softening is 0.02 comoving Mpc/h.
Each particle has mass 3.2601292851 × 10¹¹ solar masses/h. At a = 1,
periodic friends-of-friends (FoF) with link length 0.2 initial mean
spacings (0.3125 Mpc/h) gives 294, 292, 299 and 296 groups of at least
64 particles on coarse, fine, local and joint respectively.

The 18th of the 35 coarse groups of 256–511 members by ascending size
then leader ID is **39454**. Its 346 members have mass
1.12800 × 10¹⁴ solar masses/h. Their mass centre is
(23.63099, 68.98258, 41.47577) comoving Mpc/h.
R90 is 1.01450 comoving Mpc/h. Every matched leader is also 39454.
The match used shared mass, independent of leader equality.

| Compared clock | Members | Shared IDs | Parent mass kept | Matched mass from parent | Lost mass | Gained mass | Centre offset |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fine | 345 | 316 | 91.33% | 91.59% | 978.04 | 945.44 | 0.06332 |
| local | 370 | 322 | 93.06% | 87.03% | 782.43 | 1564.86 | 0.13923 |
| joint | 333 | 305 | 88.15% | 91.59% | 1336.65 | 912.84 | 0.05393 |

Lost and gained mass are in 10¹⁰ solar masses/h, offsets in comoving
Mpc/h. For local, the net change of +24 particles hides 24 lost and
48 gained. The next largest overlaps for fine, local and joint are
four, two and nine IDs, respectively.

### Enclosed material and its origin

Spheres use the same absolute radii on each clock and each object's
own centre. Entries give **particle count / mass** in the same mass
unit. All particles in the sphere count regardless of FoF labels.

| Clock | 0.50725 Mpc/h | 1.01450 Mpc/h | 2.02900 Mpc/h |
| --- | ---: | ---: | ---: |
| coarse | 116 / 3781.75 | 319 / 10399.81 | 461 / 15029.20 |
| fine | 151 / 4922.80 | 318 / 10367.21 | 457 / 14898.79 |
| local | 151 / 4922.80 | 325 / 10595.42 | 459 / 14963.99 |
| joint | 139 / 4531.58 | 318 / 10367.21 | 458 / 14931.39 |

Tracing the 346 parent members to a = 1/64 gives a periodic
axis-aligned envelope of 4,342.84 (Mpc/h)³. The 461 particles within
twice R90 span 18.5094 × 20.0495 × 21.6047 Mpc/h, starting at
(12.6659, 56.4182, 32.9550), for 8,017.59 (Mpc/h)³. There is no
seam crossing for this example. In contrast, the initial x interval
for the 234 members of coarse 742 starts at 89.08655 and wraps
to 4.48145 over 15.39490 Mpc/h. Its full envelope is
2,630.97 (Mpc/h)³. These volumes bound sparse sets of initial points.
They include unselected material and do not determine a safe
refinement region or buffer.

### Ambiguous associations

| Direction | Unique reciprocal pairs | Left unpaired | Right unpaired | Split signatures | Merger signatures |
| --- | ---: | ---: | ---: | ---: | ---: |
| coarse → fine | 281 | 13 | 11 | 0 | 2 |
| coarse → local | 283 | 11 | 16 | 3 | 3 |
| coarse → joint | 286 | 8 | 10 | 1 | 0 |
| local → joint | 288 | 11 | 8 | 3 | 1 |

All retained leaders, best choices, second overlaps, reciprocal flags
and majority signatures agree with the original ID ledger. No top tie
arose on these four comparisons. Nonreciprocal alternatives remain
important. On coarse → local, 742 and 234278 send 190/234 and 79/82
IDs to 741, while 5580 and 1549 send 165/182 and 84/99 to 1550.
Only the first contributor in each pair wins the reverse ranking.
On local → joint, 741 sends 187 IDs to 741 and 90 to 5096.
Local 1550 sends 168 to 1679 and 88 to 1550. These signatures describe
connectivity differences at the same epoch. They do not establish an
evolutionary merger tree.

## Reusable interface

Run `python3 parent_halo.py PARENT CHILD INITIAL MAP --box L --cutoff 64 --targets ID ...`.
The four positional arguments are ASCII CSV files with exact headers.
See [the worked example](REPLAY.md) to export real labelled inputs.
The standalone reader uses only Python's standard library. The C1
adapter separately rebuilds FoF with the original SciPy code.

| File | Header | Meaning |
| --- | --- | --- |
| PARENT, CHILD | `id,mass,x,y,z,group,level` | Complete final particle tables at one common epoch |
| INITIAL | `id,mass,x,y,z` | Same parent IDs and masses with initial positions |
| MAP | `parent,child,mass` | Positive transferred mass per distinct pair of IDs |

* Supply finite positive masses and coordinates in [0,L) in compatible
  units. Particle IDs and group labels are unsigned 64-bit integers.
  Group labels are local to each file. Give each isolated particle
  a distinct label. A shared background label creates a spurious
  group. The caller supplies group assignments appropriate to the
  particle resolutions. The reader does not infer a mixed-resolution
  halo finder. The target ID is the smallest particle ID of a retained
  parent group.
* The map can split a parent among several children and combine
  several parents into one particle. Each row and column of this
  sparse matrix must sum to the corresponding particle mass within
  relative 10⁻¹². Missing mass cannot silently become lost material.
  This requires a complete common mass budget. Cutouts with missing
  material, particle creation and unaccounted species changes are
  unsupported.
* Both directions rank every overlapping group including sub-cutoff
  candidates by transferred mass then leader ID. Each candidate
  reports shared mass, fractions in both objects, lost source mass
  and gained target mass. Ties within relative 10⁻¹² are flagged.
  The second mass is zero when there is no runner-up. A unique
  reciprocal choice requires retained groups and a single top choice
  in both directions. Target detail always follows the deterministic
  first choice even if flagged. Two retained counterpart groups each
  drawing strictly more than half of their mass from one source
  indicate a split. Reverse the roles for a merger.
* The centre is the mass-weighted mean after cutting each axis at
  the largest empty periodic gap. A width at least L/2 sets the wide
  flag. R90 uses the distances of FoF members and their masses.
  This radius has no overdensity or binding-energy criterion.
  The three inclusive apertures use 0.5, 1 and 2 times the parent's
  R90. The resulting FoF and spherical masses generally differ.
* Use explicit `fine` and `coarse` particle levels for a classified
  catalogue. Each FoF group and each sphere reports coarse count,
  mass and their fractions of the corresponding totals. Empty
  apertures have undefined fractions. For a wholly `uniform` input
  the coarse record is null. A clock named coarse carries no
  information about mass resolution.
* For both FoF and the outer aperture the trace lists initial parent
  IDs with their selected masses. A mixed child's mass is assigned
  to its parents by the supplied map. The trace uses initial **parent**
  coordinates. It cannot resolve substructure within an initial parent
  element. The implementation is an in-memory reference, with a full
  particle scan per selected aperture centre.

## Validation and remaining work

The REANA [compile preflight](controls/parentbuild01.json) passed
before [ten independent synthetic controls](controls/parenttests01.json)
ran and passed on one CPU and 1 GiB each. In the contamination control,
one coarse particle enters at exactly twice the parent R90. Its count
fraction is 1/3 and mass fraction is 6/10, while the FoF group contains
no coarse particles. Another test splits a mass of four into three
and one. Its best counterpart shares three and gains two from a second
parent. Separate tests check equal maxima, rejected incomplete maps,
periodic tracing and the standalone interface.

The real controls use `om26-sah27f-eps020-{coarse,fine,local,joint}.1`
with [the original build and trajectory receipts](../nonlinear-clock/softening/histories/full/provenance.json).
Release build 612791 from `1d7e6b3b4644b535b36dd5622f53b03e8a318333`
has solver SHA-256 `58a99bfebb103e970ad027705fd43fb08f2125a7c108b4aa394e99b9d18335d9`.
Two extractions reproduced identical report bytes, uncompressed SHA-256
`1823a19d72853a97506fd4afc4f1c36b962f5249dc9ebe20d8c184a8edb12cbf`.
The standalone local → joint CSV run recovered both catalogues,
rankings and selected traces exactly.

A real zoom still needs a validated parent volume, an independently
chosen target, refined initial conditions with documented ancestry,
a buffer study, a justified multi-resolution halo definition and
a registered comparison of target recovery and coarse contamination
after evolution. The illustrative mass bin here does not establish
resolution for galaxy formation. No C2 or C3 physics was added.
