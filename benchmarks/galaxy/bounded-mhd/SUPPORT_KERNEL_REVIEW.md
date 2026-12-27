# Independent review of fixed O1 support

27 December 2026 UTC. I inspected `0f9d4e404ae05e45cd8a37ac39e7dba2fed4e929`
against its parent [registration](SUPPORT_KERNEL.md) at
`8a6dd1aa91ff2170f866aa3d72a613428d495af7`, [O1](../../../docs/galaxy/BOUNDARY_MHD_SPEC.md#71-exact-selected-rows-support-and-spaces-o1o3)
and the original [fit packet](fit/README.md). Source inspection only.
I ran no builds, tests, preflight or workflows.

**Seven isolated controls may proceed after matching immutable Linux
release preflight. Hold `target_planes_and_corner_basis` for one assertion
fix.** I found no selection or basis formula defect in the kernel for
these inputs. This decision covers only serial collection of real owners,
wall offsets and scalar observation rows on supplied fixed graphs.

## Assertion to fix

[bounded_support.rs lines 189–194](../../../crates/moving-mesh/tests/bounded_support.rs#L189-L194)
allow absolute error 1e−15 for every off-centre basis entry. The
[registration](SUPPORT_KERNEL.md#L47-L49) gives this allowance for
non-dyadic terms. At d = (−1, 2, −1/2), all ten P2 and 17 of the 20 P3
entries are exactly representable. For instance, an intercept of 1 + 2⁻⁵²
would pass the current check. Compare those 27 entries by exact equality.
Keep the registered tolerance only for zero-based P3 indices 10, 16 and
19 (−1/6, 8/6 and −1/48). The expected arrays themselves agree with
[basis.json](fit/basis.json). A test-only correction before preflight
allows one reviewed executable for all eight. If the executable changes
after preflight, bind the corrected test to its own matching preflight.

## Kernel and control identities

[bounded.rs lines 101–174](../../../crates/moving-mesh/src/three_d/bounded.rs#L101-L174)
check the bounded domain, strict interior centroids, finite positive
metrics, unique typed CellIds, valid distinct wall tags and reciprocal
non-self adjacency without duplicates. Patch numbers 0–5 follow the
existing x, y, z lower/upper order. Sorting the target's tags alone
makes opposite pairs adjacent. The diameter check is inclusive at 8h.
Graph completeness, true incidence, volume centroids and measured
diameters remain caller obligations. These synthetic graphs cannot
establish that a tessellation has those properties.

[Lines 176–265](../../../crates/moving-mesh/src/three_d/bounded.rs#L176-L265)
start with the target, traverse unique frontiers without radius pruning,
then scan by CellId. The dyadic predicate compares Σ(p−c)² ≤ (rh)² on
the stored coordinates and binary64 h = cbrt(V), before rounding d.
The cap applies to all surviving owners before any rows are built.
W² = 1/(1+d·d) gives one at the centre. The factorial P2 and graded P3
orders differ already at degree two. P3 requires the scalar field and
three distinct incident axes. The caller chooses one registered attempt
at a time. These controls do not establish when a retry is warranted.

The integration target `moving-mesh --test bounded_support` has exactly
these eight top-level tests. The synthetic namespace is
`bf17000000000001`, with the point index as the low 64-bit counter.

| Exact test | Source check |
| --- | --- |
| `two_rings` | [ring2](fit/support.json), (2,4), owner 11 via 1. |
| `four_rings` | ring4, (4,6), owner 11 via 1,2,3. |
| `six_rings` | ring6, (6,8), owner 11 via 1,2,3,4,5. All three select 0–11, exclude 12 at r² + 1/256 and 13 one ring too deep, then reverse storage and adjacency and compare the entire support. |
| `radius_is_not_a_traversal_cut` | Owner 2 remains reachable through excluded owner 1. Owner 3 has squared distance 16 + 2⁻⁶⁰, strictly outside. |
| `capacity_keeps_the_complete_diagnostic` | The reversed star at i/256 returns all 257 sorted IDs in a capacity error carrying only IDs. Removing owner 256 and its link leaves 256 accepted rows. |
| `target_planes_and_corner_basis` | With h = 1/2, sorted xhi, ylo, zhi offsets are 1, −3, 2. Neighbour planes stay out. W² is 4/25 off centre. The two-wall scalar uses P2. Assertion fix above. |
| `opposites_and_diameter` | Each opposite pair and the shuffled six tags reject. The singleton isolates the diameter guard at 8 and 129/16 with h = 1. |
| `bad_graph_and_domain` | Covers periodic, empty and invalid inputs, bad metrics, coordinates and tags, duplicate or absent IDs, repeated, self and one-sided links. The latter three assert the error variant only, leaving the two diagnostic IDs unchecked. |

Use one REANA workflow per ready name, concurrently, with one CPU, one
thread and 4 GiB each. Require exact selection and a log showing that
the named test actually ran once. Keep workflow status, compiler and
executable digest with the preflight binding. No numerical verdict follows.

| Reviewed input | SHA-256 |
| --- | --- |
| SUPPORT_KERNEL.md | `9a3ef0fabb91a556b2298f45149b5d1ee73a0686087bfa00c8c29f434a9c9468` |
| src/three_d/bounded.rs | `b60238634aa7f1b32b0cce98360b7dfc8837253aef99cf45366dbd854b87a1d9` |
| tests/bounded_support.rs | `334ddb867ae3ca4c7cfb0b008723045869ef76e1ed68b253adeba215d7c0d003` |
| fit/SHA256SUMS | `4b4a48cd01d5ed91272d2bdf36b4d6ba0e5925c0d01897bceeb4fc05737f1400` |

The fit tree is unchanged from `92dfb616`. The two literal files and O1
document match their inventory and freeze pins. The only other Rust
change is the public module declaration in `three_d/mod.rs`.

## Addendum · 27 December 2026 UTC

**The corner hold is lifted for `0539e31fd8e44ac2d15d7d063fc9d77cf46d84c2`.**
All eight isolated O1 controls may proceed on one immutable Linux release
executable after its own successful preflight, one REANA workflow per
exact test name. The kernel, registration, inputs and eight names are
unchanged. [Lines 191–198](../../../crates/moving-mesh/tests/bounded_support.rs#L191-L198)
retain the length check, require exact equality for all 27 dyadic terms
and apply 1e−15 only to scalar P3 indices 10, 16 and 19. The revised test
source SHA-256 is `7be72b581f7e323462288781ad4d2e12515533c3f4ff522e4e49fa18fb555618`.
Source inspection only. No build, preflight or test was run in this review.
