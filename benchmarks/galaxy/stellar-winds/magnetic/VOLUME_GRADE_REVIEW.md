# Independent review of the volume-based atmosphere proposal

27 December 2026 UTC. I reviewed the [registration](VOLUME_GRADE.md)
at `b5f0fc86bef85f2253af5f9fbeb654a8bba2d39f` and the implementation
at `5b9ea66a438376ff798557aeed084dec11b75f41` against the first budget
test at `06aba4ff6bd5059b89ddc00c56ce7d5720ac9701`. Source and archived
records only. I ran no builds, tests, site generation or workflows.
Source paths below are relative to `crates/galaxy-sim/`.

**Proceed with the six isolated controls after immutable preflight.
If all six pass, proceed with the volume-spacing site budget alone.**
I found no blocker for these jobs. Keep the reported first trial at
999,999 retained atmospheric sites as an incomplete, failed construction
with no mesh. The new registration changes a spacing rule for a separate
experiment. It leaves all rejection limits in force. Full geometry and
evolution remain on hold.

## Input and scope

The only change outside test code extracts the body of `fill` into
private `fill_with` (`src/models/graded.rs:326–351`). The normal
`assemble_graded` still uses the original sizing. The alternative is
reachable only through the test module at lines 20–21. The two ignored
tests select distinct branches. Neither calls assembly, builds Voronoi
cells, assigns atmosphere mass, samples the field or advances time.

`src/models/graded/readiness.rs:24–69` repeats the barred sample with
key 2, 750,000 halo, 125,000 bulge, 400,000 disc stars and 100,000
initial gas tuples. The [layered replacement](LAYERED_DISC.md) is
unchanged from the measured source `28fb1e2e`, including its 3,000,000
disc limit and metal check. Supply the following SHA-256 pins directly
from the [whole-sample record](layered/sample.json).

| Variable | Expected value |
|---|---|
| `OPENMHD_LAYERED_BODIES` | `8d52ab3d96039b1982f536bf87d4eeedcc348fdbbc6b13b0c7c10cf336251867` |
| `OPENMHD_LAYERED_GAS` | `5e9a8dcef111a2ec266bf0e64b4317a837472c71d153d11844f4cf50377efdfd` |

Both encodings match `tests/layered.rs`. The first covers ordered body
ID, kind, mass, position, velocity, metals and birth time. The second
covers centred position, velocity, mass and specific internal energy in
order. The box sites add 250 kpc once per coordinate as in `assemble_with`.
Both pins and exactly 2,181,464 disc sites must match before sizing.
The low-mass count uses half the original 50,000 solar mass target.
It measures only one merge condition. No feedback, gravity, stellar
target, compact seed or gas thermodynamic prescription changes here.

## Search and guards

- `Sizing::new` checks the translated box coordinates and requests
  thirteen points including self. The second zero distance rejects
  coincidence. Index 12 gives the twelfth other neighbour. The original
  pitch below W/2²⁰ still fails **before** the floor. All callers here
  supply at least thirteen sites and fit the tree's u32 indices.
- `volume_envelope` (lines 89–97) uses the registered binary64 product
  in order and its cube root, about 36.84 pc. Since this is below
  W/16 = 31.25 kpc, applying the cap both before and after the maximum
  gives the registered result. The floor acts on each anchor before
  adding the distance term. This is a nominal prism length. Actual
  cell volumes remain unknown.
- `index(0)` recomputes every subtree minimum using original site IDs
  paired with the tree's permuted points. With box distance d and
  subtree minimum a, d and a + 0.18 d bound the two queries from below.
  `visit` still descends if either minimum can improve. The nearest
  site need not supply the winning cone. The distance cap of 1.15 W/16
  cannot hide a strict clearance violation.
- The capped lower envelope stays 0.18-Lipschitz. For cube radius R,
  the capped distance at the centre plus R below 1.15 times the lower
  pitch bound s − 0.18 R still excludes the cube. For conflicting pitches s,t
  at distance D, D < (s+t)/2 and |s−t| ≤ 0.18 D imply D < s/0.91 and
  a pitch ratio below 1.09/0.91 < 1.2. The same three bin levels and
  ±1.2 s search suffice. Protected layer, 1.15 s disc and 0.3 s wall
  margins, strict comparisons, depth-first order and random key
  `0x6772616465640001` are unchanged. Different leaf visits can
  change which proposals receive the later draws.
- Visited cubes include skipped cubes. The 8,000,001st visit fails.
  A millionth clear atmospheric point can enter the temporary bin index
  but fails before append. The fixed disc prefix makes the retained
  count unambiguous. Neither error can return a successful digest.
  Empty output also fails. Success requires finite in-box coordinates
  and hashes only the appended xyz triples in insertion order as
  little-endian binary64. The maximum combined count is 3,181,463.

## Execution boundary

Freeze the reviewed source, lock file, toolchain and release library
test binary. Verify its digest, linked libraries and exact test inventory
on REANA. The earlier layered preflight covers a different executable.
Submit the six controls concurrently in separate workflows. Give each
one CPU, 4 GiB and one thread each for the harness, Rayon and native
libraries. Require exactly one selected
and passing test per workflow. Names below follow `models::graded::`.

| Control | Evidence |
|---|---|
| `tests::envelope_matches_an_exhaustive_search` | Original unequal anchors and both minima against direct scans |
| `tests::boundary_between_bin_sizes_does_not_hide_conflicts` | Bin decisions against all earlier accepted sites |
| `tests::exhausting_the_site_budget_is_an_error` | Shared fill rejects overflow at a small limit |
| `readiness::thin_column_envelope` | Four 25-site columns, floor value, refreshed minima and 97 exhaustive nearest-distance comparisons |
| `readiness::sparse_envelope_unchanged` | All 27 anchors saturate at the old cap and both index arrays agree |
| `readiness::floor_cannot_hide_invalid_raw_pitch` | Tiny original pitch and coincident pair reject with distinct errors |

Even at a column endpoint the nominal twelfth distance is only 60 pc,
giving 33 pc before the floor. The nearest-distance reference therefore
determines the entire shifted envelope on these probes. The controls
do not directly exercise a mixed raised/unraised boundary or force cube
exhaustion. The unchanged traversal and bounds above cover those cases
by inspection.

Then select only the ignored `models::graded::readiness::volume_atmosphere_budget`
with exact matching, output visible, the same binary and thread limits,
8 GiB and 1,800 s. Keep the receipt, pins, counts, outcome and any
successful atmosphere digest. A limit, timeout, missing evidence or
failed assertion cannot qualify a partial sample.

## Conditions for later geometry

Success permits preparation only. Review and preflight a dedicated
frame-zero driver and assess memory and time for the full mesh first.
The old `examples/wind-disc/graded.rs` checks 100,000 original tuples,
prepends metallicity to its disc hash and uses the old sizing. Preserve
that replay. Bind the new centred digests and ordered atmosphere before
mesh allocation. Verify translated bodies against the sealed starts,
disc conserved contents, IDs and matched sites, gas, potential and
support records in separate thermal and kinetic workflows.

Keep the closed 500 kpc box, γ = 5/3, flow motion, ambient mass
10⁻⁹ V, specific energy 2.1 × 10⁴, zero momentum and tracers. Changed
volumes can change ambient mass and disc pressure. Recheck positive
finite primitives, phase budgets, wall and transition faces, neighbouring
h ratios and relative volume closure ≤ 10⁻⁹. Apply the [all-owner
survey](SUPPORT.md) including zero-field cells and self, both complete
face rings before the 4h centroid cut, h = V^(1/3). Reject any count
above 256, opposite walls, failed gradient inversion or diameter above
8h. Resolve undecided diameters. Keep rank, conditioning, bounded wall
fits and adjoint checks separate.

Retain the [field limits](RESOLUTION.md) on both meshes with R = 9 kpc,
H = 125 pc, zero initial cleaning scalar and peak 0.1 μG. Check analytic
atmospheric field directly at volume centroids. Generator clearance
alone cannot establish this. Require both peaks within 1%, no failed fits,
vector L1 ≤ 0.1, energy ratio in [0.9, 1.1], leakage below 1% of reference
energy, magnetic pressure below thermal everywhere and fitted integrated
divergence ≤ 0.1 separately for the weighted gradient trace and shared
arithmetic face flux. Keep the earlier failed screens on record.
[Adaptation, motion, matched hydro and coupled gates](REDESIGN.md)
remain independent prerequisites.
