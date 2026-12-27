# Independent source review of the layered gas sample

27 December 2026 UTC. I reviewed `6d2f1768cd243157ced78d799c99aad5e153eef4`
against parent `06c18cdc2ca4865c65f0d767e693f88b7a8b74a9` using Git
source and registration records only. File references below are relative
to `crates/galaxy-sim/` at the reviewed revision. I ran no builds, tests,
samplers or workflows.

## Decision

**Proceed with the four [registered controls](LAYERED_DISC.md) after
matching build and toolchain preflight. If all four pass, proceed with
the isolated release `whole_sample_preflight`.** I found no source blocker
for these five jobs. The column closure check relies on the sampler's
exact reflection symmetry, as detailed below.

The three exact library names and one integration name match the tests.
Use one REANA workflow per control, ready cases concurrently. Then select
only the explicitly ignored integration test with the registered release
command. Require exactly one selected and passing test in each job, one
CPU, one Rayon and harness thread, serial native libraries and 4 GiB.
Retain full output, source, build, binary and workflow identities.

The only parent-code edit is a private module declaration and public
function export in `src/models.rs:18–21`. No default or driver changes.
The [sample registration](LAYERED_DISC.md#input-and-scope) agrees with
`7cb92fb5:benchmarks/galaxy/stellar-winds/magnetic/LAYERS.md` on 100 ×
100 × 5 pc in the core. The local perturbed peak and vector error have
little margin. This review covers the gas quadrature alone. It authorizes
no graded atmosphere, Voronoi build, magnetic initialization or evolution.

## Independent reference and boundaries

- **Core.** In `src/models/layered.rs:113–133` the half steps are
  positive odd integers divided by 20. Two odd squares sum to 2 modulo
  8, whereas 188² is 0 modulo 8. No centre can lie exactly on the
  9.4 kpc join. Thus the sampler's inclusive radius and the strict
  integer test in `tests/layered.rs:84–106` agree. The reference weight
  exp(−√(i²+j²)/60) omits only common factors removed by normalization.
  Four reflected columns per retained pair together integrate to
  M F(J)/q across the core.
- **Annuli.** The reference solves the decreasing survival function for
  0.005 in physical kpc. The sampler inverts the increasing enclosed
  fraction 0.995 in scale lengths. Summing geometric widths independently
  reproduces the closed-form edges. Differencing survival probabilities
  yields the same positive annular masses. For positive sector counts,
  floor(x + ½) and round(x) have the same tie rule. Half-step angles
  stay strictly inside the first octant. The xy swap and four sign
  choices give exactly N distinct sector centres outside the core.
  The two mass integrals telescope to M = 0.5. The square-to-ring
  transition still needs a geometry check.
- **Height and cut.** Substitution of D = 3 and total disc mass 5.5
  gives h = 2592 exp(r/3)/(5.5 G) before clamping. The reference uses
  atanh(0.995) = ln(399)/2. The sampler looks ahead by half the **next**
  width, including the first 1.25 growth step and cap. The reference
  instead constructs nominal centres, stops at z ≥ T and integrates
  backwards from T. Both assign the final remainder to the last retained
  centre. The core retains all 28 positive midpoints through 137.5 pc.
  The next two are 143.125 and 150.15625 pc, consistent with the four
  fractional-cut examples. An exact tie is excluded by both predicates.
  Small floating differences in the independent constructions must
  still satisfy the exact count and core-level checks.
- **Vertical weights.** The sampler's logistic tail equals
  (1 − tanh(z/h))/2. Its difference divided by Q gives precisely the
  registered positive-bin fraction. Summing to T gives half the column
  on each side. The independent tanh differences, both per-bin mass
  limits and coordinate checks remain in force. The reported
  `extended_mass` integrates the reference column fractions (Q − q)/Q.
  A bin can straddle the original cut. This continuous mass integral
  can differ from the mass assigned to centres beyond the cut.

## Cost bounds before any mesh

I derived a conservative upper bound by hand from the registered formulas.

1. In units of the horizontal pitch, the disjoint squares of the first
   quadrant fit in a quarter circle of radius 94 + √2/2. Hence |S| < 7,100.
   Core T < 0.76 kpc. After the 28 uniform widths, 13 geometric widths
   followed by two capped widths reach
   0.14 + 0.025(1.25¹³ − 1) + 0.2 > 0.76 kpc. At most 43 positive bins
   are needed. At least the inner 28 × 28 quadrant centres lie inside
   4 kpc, where T = 0.14 and each uses only 28.
2. The survival function brackets E between 22 and 22.4 kpc, giving
   0.093 < w₁ < 0.1 kpc. With rₖ/wₖ = 10.5 + (J/w₁ − 10) 1.1⁽¹⁻ᵏ⁾
   and the 28 geometric factors summing to less than 10.3, the sum of
   sector counts is below 8,000 even allowing four extra sectors per
   annulus for rounding.
3. Rings 1–6 have T < 1.1 kpc and at most 21 uniform widths totalling
   at least 0.14. The next 11 widths add more than 0.28 even at the
   minimum step 0.00675, then eight more add at least 8 × 0.093.
   From ring 7 onward the step exceeds 0.04 and the cap exceeds 0.16.
   After at most four uniform and four growth widths, 32 widths of at
   least 0.09 cover more than the upper bound T < 2.7. Thus 40 positive
   bins suffice per annular column. The reference's 128-bin guard is
   comfortably outside both bounds.

The resulting ceiling is
`8 × (7100 × 43 − 28² × 15) + 2 × 8000 × 40 = 2,988,320` disc sites.
`sample` checks the remaining budget before each eightfold addition
and reserves the tuple vector before computing circular speeds. The
223/224 control checks the exact cost of a single reflected group.
The 3,000,000-site limit allows a 192 MB request for 64-byte tuples.
That storage excludes the input, compact plan and test data.
Only the large reservation uses `try_reserve_exact`. Ordinary allocations
such as plan growth can still abort a job on exhaustion. No partial gas
vector is assigned to the caller. The later 999,999-site atmosphere and
8,000,000-cube limits remain separate. The illustrative atmosphere
estimate offers no guarantee that either limit will hold.

## Conservation and evidence limits

`whole_sample_preflight` draws the original [fivefold](../FIVEFOLD.md)
barred sample with key 2 and verifies the component counts. It hashes
all ordered body fields before and after the replacement and compares
metal fraction and loose positions by bits. The old sampler creates
inert `around` coordinates. Neither test path assembles them. The gas
update follows all validation and sampling, and invalid inputs return
without changing any population. Input identity remains the caller's
responsibility. A before/after digest checks preservation within this
run. A later sealed-sample comparison remains necessary.

At each radius the pressure correction is 48r in squared-speed units.
The reference reuses `Galaxy::circular`, so it checks application of the
existing rotation law, including speed, orthogonality and positive spin.
It does not independently validate the gravity model. Adjacent equal-mass
antipodes cancel linear momentum in the specified order. Reflection in z
cancels transverse angular momentum. The compensated totals enforce mass
0.5, metals 0.005 and internal energy 108 with the registered errors.
Old and new kinetic energy and Lz are logged. The replacement sets gas
momentum to zero by symmetry. It does not measure the change from the
old finite sample's momentum or require unchanged total kinetic energy.

**One limitation of the independent check.** `tests/layered.rs:204–230`
accumulates all four xy reflections against 4C. The pinned sampler
computes m once per slab and copies it eight times
(`src/models/layered.rs:190–201`). Each reflected column therefore
has the same mass by construction. The aggregate
check would miss equal and opposite column errors in a future sampler.
For example, in the first inner bin at both signs of z, add 1.5e−12 C
to each mass where x and y have the same sign and subtract it elsewhere
in the group. This preserves antipodes, the group sum and the individual bin
limits while changing each column by 3e−12 C. For independent reuse,
check four separate sums at the unchanged 2e−12 relative limit or assert
equal masses across all eight entries before pooling. This does not
block the reviewed, explicitly symmetric generator.
