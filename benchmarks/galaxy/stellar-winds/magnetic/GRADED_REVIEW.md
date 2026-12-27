# Independent review of the graded atmosphere at frame zero

27 December 2026 UTC. I inspected `06c18cdc2ca4865c65f0d767e693f88b7a8b74a9`
and its diff against `bc87365b4b6a545104b0fce2d33b6f86fc5395a6` with
`git show` and `git diff`. Line numbers refer to the reviewed revision
unless qualified. This is a source review only. I ran no builds, tests,
site generation, mesh construction or workflows.

## Decisions

- **Approve the eight [registered controls](GRADED.md) after matching
  build and toolchain preflight.** I found no blocking defect in the
  sizing, collision search, ordering or legacy assembly for these inputs.
- **Approve the original-disc atmosphere experiment conditionally.**
  After the eight controls and existing spatial, stage-zero identity and
  independent Cartesian support controls pass, the 100,000 unchanged
  gas tuples can be tested at time zero with the graded fill. Use a
  separate, pinned and preflighted diagnostic entry point for the two
  feedback modes. This commit alone has no such entry point.
- **Keep evolution on hold.** Neither success on the small disc nor a
  clean first-support census resolves the earlier disc resolution failure,
  approves a replacement disc or establishes bounded MHD qualification.

## What stays fixed

The only change to existing code is in `src/models.rs` under
`crates/galaxy-sim/`. Lines 479–548 move the shared work into
`assemble_with`. The legacy callback appends translated `around` points
after all disc sites, then the same 14³ fill with key 99, expressions
and draw order. It retains multiple galaxies, the outside-site error,
the closed box, γ = 5/3 and `Motion::Flow`. The new callback drops both
old atmosphere populations and appends real, unweighted generators.

`Galaxy::sample` (lines 242–267) draws halo, bulge and disc stars before
gas. The original gas tuples precede the loose surroundings (lines
383–423). The new independent generator starts only after sampling.
In both assembly paths, bodies receive sequential IDs and one translation
by half the width. The disc prefix receives the same translation, mass,
momentum m v, energy m(u + |v|²/2) and tracers [m Z, 0, 0, 0].
`System::new` assigns gas names after the bodies. Thus the original disc
names start at 1,275,000 and end at 1,374,999. The new total can change
the next free name. Each new ambient cell receives mass 10⁻⁹ V, specific
thermal energy 2.1 × 10⁴, zero momentum and zero tracers in galaxy units.
Changing V changes the ambient mass and can change disc density and
pressure at fixed conserved contents.

For the [fivefold starts](../FIVEFOLD.md), preserve `Galaxy::barred()`,
key 2, no hole, no tilt or merger, 500 kpc width and counts of 750,000
halo, 125,000 bulge, 400,000 disc stars and 100,000 disc gas sites.
Use the multiplier 5 path in `examples/galaxy.rs:64–126`, the same
stellar draw seed, target mass 5e−6 in 10¹⁰ solar masses and softening
0.15/∛5 kpc. Preserve `Stars::with_wind`, its floor and settings.
`examples/wind-disc.rs:150–185` uses no wind for thermal and
`Wind::new(0.25, 2.0)` for kinetic. These drivers and the feedback
physics are unchanged. The assembly function neither verifies those
caller choices nor initializes a magnetic field.

## Search and exclusion

1. **Disc anchors.** `src/models/graded.rs:121–168` checks translated
   coordinates with the finite half-open box predicate before building
   the static tree. `src/search.rs:62–109` returns the nearest squared
   distances sorted by distance and original index. Clearing the vector
   for each query and including self makes index 12 the twelfth other
   site. Its distance is square-rooted before the 0.55 factor and W/16
   cap. A second zero distance rejects coincident translated positions.
   The leaf IDs index the original anchor array alongside the permuted
   points. Each internal minimum is the smaller child minimum.
2. **Two minima.** For a node with box distance d and minimum anchor a,
   each site is at least d away and its cone value is at least a + 0.18 d.
   Lines 170–205 descend whenever either quantity can improve its
   incumbent. The nearest point need not minimize the cone. Skipping
   exact ties is safe because only the values are used. Capping distance
   at 1.15 W/16 cannot conceal a disc conflict since pitch ≤ W/16.
3. **Cubes and walls.** The capped distance is 1-Lipschitz and the pitch
   is 0.18-Lipschitz. For circumradius R the upper distance d + R
   strictly below 1.15 times the lower pitch s − 0.18 R excludes every
   proposal in the cube. This test cannot fire at the distance cap.
   The protection height decreases with radius, so the farthest radial
   corner and greatest |z| suffice to exclude a whole cube. Leaves use
   the same predicate pointwise, then the disc clearance and 0.3 s wall
   margin. Inside 9 kpc at the specified width this protects 160 pc
   either side of the plane for **generators only**.
4. **Other atmosphere sites.** For a conflict at distance D between
   pitches s and t, D < (s + t)/2 and |s − t| ≤ 0.18 D imply
   D < s/0.91 and max(s,t)/min(s,t) < 1.09/0.91 < 1.2.
   Thus the ±1.2 s axis ranges and three bin levels in lines 217–249
   cover every possible conflict, including across leaf boundaries.
   The pitch guard and cap put the stored levels in 4…20. The adjacent
   shifts and signed bin coordinates are within range. The final check
   uses squared Euclidean distance and allows equality. Lookup order
   never depends on hash iteration. Fixed depth-first child order,
   octant XOR order and key `0x6772616465640001` determine the proposals.

## Safeguards and control coverage

In `src/models/graded.rs`, lines 57–151 and 272–339 reject invalid width,
box volume, density, heat, metal fraction, disc thermodynamic inputs and
coordinates. They also reject insufficient sites, inadequate index space,
anchors below W/2²⁰,
more than 8,000,000 visited cubes, an empty atmosphere and the millionth
accepted proposal. The pitch floor also bounds subdivision depth by 20.
The over-budget proposal can enter the temporary index but cannot reach
the returned mesh. Mesh errors propagate. Returned cell volumes, masses
and thermal energies must be finite and positive.

The checks do not validate arbitrary body records, centring or inclination.
The site budget bounds generator count, without certifying mesh memory,
face incidence, near-degenerate geometry, covering radius or O1 capacity.
Validate the actual bodies, finite centroids, primitives and geometry at
frame zero. The initial metal tag is usable here because Z = 0.01 for the
disc. Cross-check it with the prefix before any source or adaptation.

All three library and five integration test names in `GRADED.md:139–148`
match their targets. The library controls compare anchors and both minima
to exhaustive scans, compare bin decisions to all earlier accepted points
and force the site limit. `tests/graded.rs` checks both assembly paths and
volume closure, ignored surroundings and one/two-thread parity, changed
disc spacing against independent all-pairs distances, every small-disc
first support and selected invalid inputs. The support control includes
self, unions both face rings before filtering, omits walls and uses
centroids within 4 Vᵢ^(1/3). The tests do not replay the full legacy
sample or exercise every budget and failure branch.

Require exactly one selected and passing test in each separate REANA
workflow. Submit ready cases concurrently. Use 4 GiB each, one CPU except
two for thread parity, one harness and native library thread and default
Rayon pool size one. Retain the source, artifact and result digests.

## Conditions for the isolated frame-zero pair

1. **Bind the driver.** At the reviewed commit the example still calls
   `assemble` and `src/lib.rs` lacks the magnetic survey. At `4b18e752`,
   `examples/wind-disc/initial.rs:100–123,181–200` intentionally pins the
   old checkpoint hashes, 227,521 gas cells and the old potential payload.
   Preserve those checks for legacy replay. A dedicated diagnostic must
   call `assemble_graded` on centred tuples and use the new geometry and
   IDs for sampling and `magnetic::resolution::support::survey`, including
   its checked gradient dependency. Freeze the integrated source, command,
   resources and binary before this phase. Use separate fresh workflows
   for thermal and kinetic, with time and step count zero throughout.
2. **Verify identity.** Match the legacy replay to the sealed starts.
   Compare ordered body records and the disc site, ID and conserved
   prefix against that replay. Archive the input tuples, new atmosphere,
   ordered geometry, potential and support digests. Require matching
   physical records across modes while retaining each feedback model.
   Whole revised checkpoints will differ from the legacy checkpoints.
3. **Measure every owner.** Record volume closure, wall incidence and
   neighbouring h ratios. Reject any first support above 256, opposite
   walls, failed gradient inversion or proven diameter above 8h. A
   site-to-vertex reach between 4h exclusive and 8h inclusive leaves
   diameter undecided. Resolve it before acceptance. The old survey's
   successful exit alone cannot do this. Preserve the earlier 180 overfull
   atmospheric supports and 437 unresolved diameters per original start
   as reported at `c6fbed19:benchmarks/galaxy/stellar-winds/magnetic/SUPPORT.md`.
4. **Keep the magnetic screen separate.** Use the compact vertical
   potential with R = 9 kpc, H = 0.125 kpc, peak 0.1 μG and zero initial
   cleaning scalar at volume centroids. Check zero analytic atmospheric
   field directly. Squared pressure can underflow for tiny nonzero fields.
   Keep both peak checks within 1%, positive finite gas pressure and
   magnetic pressure below thermal. Retain all fits, vector L1 ≤ 0.1,
   energy ratio in [0.9,1.1], atmospheric leakage below 1% of reference
   energy and both fitted integrated divergence limits of 0.1 (weighted
   neighbour gradient trace and arithmetic shared-face flux). Never
   rescale the field to hide a reconstruction error. The thin-disc failure,
   fit, rank, conditioning, wall, adjoint, adaptation, matched hydro and
   coupled validation work remain open for the redesigned mesh.
