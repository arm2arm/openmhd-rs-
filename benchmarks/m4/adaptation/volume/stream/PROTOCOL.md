# A fixed batch budget for gas volume integration

This [C2](../../../../../docs/ROADMAP.md#c2--gas-and-magnetic-fields-in-an-expanding-box)
control changes the storage schedule of the [volume CIC force](../PLAN.md).
The [retained-site comparison](../remap/sampling/RESULTS.md) found
a large error after a split even when many initial sites were used.
Here the gas weights are recomputed from the current clipped cell,
with no persistent donor sites. The question is whether a bounded
batch can reproduce a solve that stores all of its current gas weights.

## Same force operator

Use a periodic unit cube, G = 1 and scale factor 1 in binary64.
No expansion, interlacing, window compensation or short-range forces.
For gas integrate each tensor product of cloud-in-cell hats over the
current periodic Voronoi cell with uniform density. Combine periodic
images of one node. For dark matter retain point CIC. Use the same
zero-mean spectral force, deposit order and transpose gather on both
paths. Compare within a single locked Linux binary.

* **cached** integrates all gas cells before the force and stores the
  sparse rows through the three component gathers. Bound the total
  unwrapped box count by 16,000,000 nodes.
* **stream** builds rows in contiguous owner batches. Limit the sum
  of unwrapped node-box sizes in a batch to 4,096. A row larger than
  that is an error. Rebuild them for each inverse transform, giving
  four integration passes including deposit. Point stencils can be
  regenerated from their positions. No previous cell survives an edit.

Record total and peak batch box sizes and occupied gas entries per
pass, number of batches, and largest streamed row bound. Report
the kernel's whole-process resident high-water mark including geometry,
FFT, integration scratch, output and allocator overhead. The entry
bound excludes these other allocations and the dark matter points.
It is not a bound on total memory. Time each force call including
assignment and gathering, excluding the digest and input geometry.
Use one measurement per case. No performance threshold or extrapolation.

## Trajectories and larger static sets

Use [the existing mixed-clock fixture](../../../../../crates/mhd-vector-pot/examples/adaptive_mesh/fixture.rs)
for the four gravity intervals of length 2⁻²⁰. The gas begins with
64 Lloyd-regularized cells at γ = 5/3 and the original magnetic
perturbation. Retain all 64 live particles. For mixed cases, split,
merge, split and merge again before the successive intervals at PM
sides 4, 8 and 16. At PM side 8 repeat without edits in fixed-count
mode, still moving the gas. Drive both kicks with the selected force,
without computing the other method in the same process.

For static runs use N = 8, 16 and 32 with PM side 2N. Use the
validated periodic Cartesian product with coordinates
x + 0.13 sin(2πx)/N for x = (i+1/2)/N on each axis. Set each
gas mass to cell volume times 1 + 0.18 sin(2πX) with X the cell
centroid's first coordinate. Use N³ dark matter particles, each of
mass 4/N³, with per-axis positions y − 0.04 sin(2πy) for
y = (i+1/4)/N. These larger cases measure fixed-geometry force
storage only. The product generator does not validate irregular
large-mesh motion.

## Gates and execution

At each force evaluation require complete finite output, identical
SHA-256 of all ordered acceleration components and matching node
and entry totals in both methods. Require absolute net force per
component ≤ 10⁻¹⁰. For each live interval require the same gas
and particle checkpoint digest, positive gas pressure, and maximum
geometric conservation, projection and summed absolute kick-work
residuals ≤ 10⁻¹⁰. Retain all original limitations on energy changes
at edits. Neither equality nor net force checks establish physical
accuracy independently of the earlier volume comparison.

Use 4 CPUs, 4 Rayon threads and 6 GiB per Rust job on REANA. Keep
OpenMP and BLAS single-threaded. Build the [example](../../../../../crates/cosmology/examples/adaptive_gravity/stream.rs)
and cosmology library tests in locked release mode with LTO off and
16 codegen units after formatting and strict Clippy. Run separately
with `--exact --nocapture` all four [streaming tests](../../../../../crates/cosmology/src/mesh/volume/tests/stream.rs)
and the ten direct [volume controls](../../../../../crates/cosmology/src/mesh/volume/tests.rs).
Repeat the 16 [periodic box controls](../../../../../crates/cosmology/tests/periodic_box.rs)
to check the shared transform. Require all four [reader tests](test_stream.py)
in separate single-threaded REANA workflows with 1 CPU and 1 GiB.
After preflight, run the seven cases and two methods in 14 independent
concurrent jobs, with CASE equal to mixed, fixed or product and N
the corresponding PM side or product side above.

    timeout 900 ./solver stream-volume CASE N METHOD 4

Record each run as CASE-N-METHOD.txt with the [receipts](rows/provenance.json).
From this directory run `python3 -B inspect_stream.py rows`. Stop
on any discrepancy and retain failures.
