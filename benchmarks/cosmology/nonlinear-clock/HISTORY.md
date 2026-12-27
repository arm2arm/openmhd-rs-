# Halo membership across the matched 64³ histories

## Scope fixed on 26 December 2026 UTC

For [issue 66](https://github.com/arm2arm/openmhd-rs-/issues/66), measure
membership on the six original histories at all three registered epochs.
Use the [matched-box protocol](../../../docs/C1_PERIODIC_DARK_MATTER.md#replay-the-matched-gadget-4-verdicts)
and its five directed comparisons unchanged. Each history starts at
$a=1/64$ in the same periodic 100 comoving Mpc/h cube. All particles have
the same mass. Use the original binary64 positions, rounded only as in the
native snapshot, sorted by common particle ID. Recompute periodic
friends-of-friends with linking length 0.2 initial mean spacings. Require
agreement with the archived group sizes and minimum member IDs.

Keep every group of at least 64 particles for this diagnostic. For each
pair of runs at a fixed epoch, count particles entering and leaving the
retained set and unordered pairs that share a retained group. Compute the
common pair count by summing $n(n-1)/2$ over the nonempty intersections
of the two partitions. This is invariant to group numbering and detects
splits and mergers even if no particle leaves the retained set. A changed
pair is a difference between two simulations at the same time. It does
not measure physical accretion between epochs.

Report alongside the original direct Fourier power and coherence checks.
Keep the original resolution rules and mass-function decision at $a=1$.
There is no new pass threshold for membership. This analysis uses existing
outputs and does not qualify adaptive clocks over a full expansion history.

## Measurements

All 18 catalogues reproduced the original group counts and every retained
size and leader. Each row compares two histories at the same scale factor.
The time comparison uses the 512³ force mesh and steps of 0.01 versus
0.005 in ln a. The mesh comparison changes 256³ to 512³ at a fixed step of 0.01. The matched
comparison uses the finest Rust and GADGET-4 selections. Counts of pairs
below are unordered and refer to groups with at least 64 members.

| a | Comparison | Power bands passed | Common pairs | Added pairs | Lost pairs |
| ---: | --- | ---: | ---: | ---: | ---: |
| 0.353553 | Rust time | 1/4 | 91,792 | 62,821 | 118,205 |
| 0.594604 | Rust time | 0/4 | 1,583,695 | 764,250 | 1,516,310 |
| 1 | Rust time | 0/4 | 6,441,177 | 3,128,625 | 5,569,558 |
| 0.353553 | Rust mesh | 4/4 | 74,741 | 79,368 | 79,872 |
| 0.594604 | Rust mesh | 4/4 | 1,276,492 | 1,033,845 | 1,071,453 |
| 1 | Rust mesh | 4/4 | 5,335,580 | 3,867,512 | 4,234,222 |
| 0.353553 | Matched | 2/4 | 153,187 | 56,810 | 169,929 |
| 0.594604 | Matched | 2/4 | 2,299,381 | 800,624 | 1,582,006 |
| 1 | Matched | 2/4 | 8,969,911 | 3,040,824 | 5,079,382 |

At the last epoch the mesh comparison passes all four power bands but
changes the status of 8,101,734 pairs. The two GADGET-4 internal controls
also pass all power bands and each changes over five million pairs at
that epoch. Pair counts give rich groups quadratic weight. The
[full record](../../../tests/reference/c1_nonlinear_clock/matched-history.json)
also gives particle counts, both internal controls, sparse intersections
and the pins for the original reports. The unresolved mass bins and the
failed power verdict remain in force.

## Replay

From the repository root, run the following command. The reader uses
the original Git objects at `3dc41ea7184cf5d8ea4db7c5df7478bfb4ce20af`
or the [bundled 64³ reports](../../../tests/reference/c1_nonlinear_clock/matched-3dc41ea718.tar.gz).
See the [source comparison](../../../docs/C1_PERIODIC_DARK_MATTER.md#replay-the-matched-gadget-4-verdicts)
for the independent Git and bundle commands.

```sh
python3 -B benchmarks/cosmology/nonlinear-clock/history.py \
  tests/reference/c1_nonlinear_clock/matched-history.json
```

This checks the archive digest, replays the original decisions and
recomputes pair statistics from the intersections using the Python
standard library. It cannot recover individual positions or verify
the intersections independently of the snapshots. To reconstruct them
from the three retained review directories `1`, `2`, `3` under ROOT,
use Python with NumPy, SciPy and h5py and a new output file.

```sh
python3 -B benchmarks/cosmology/nonlinear-clock/history.py fresh.json --from-snapshots ROOT
cmp fresh.json tests/reference/c1_nonlinear_clock/matched-history.json
```

Four [partition controls](test_history.py) passed on REANA using the
reader sources at `4e8adbdc`, before the portable bundle was added.
Each used a single CPU and 1 GiB. See the [run receipts](../../../tests/reference/c1_nonlinear_clock/overlap-tests/fofdec26.json).

## Inventory controls on 27 December 2026 UTC

The original particle reviewer could skip a comparison when an endpoint
was absent and could return success for an empty set of gates. The
[updated reviewer](../review_matched_box.py) checks the selected
protocol, the manifest of pinned files, directed pairs, limits, epoch
index, four power shells and both final halo bins. It preserves the
32³ diagnostic coarse pair and the Rust-only comparison scope.
The earlier epochs still have no halo decision.

All five [inventory controls](../test_review_inventory.py) passed in
separate REANA workflows at one CPU and 1 GiB, including the archived
decisions for both protocols and both scopes. See the [receipts](../../../tests/reference/c1_nonlinear_clock/inventory-tests/provenance.json).
The portable replay retained the original six epoch decisions.
Reconstructing the 64³ membership archive from all 18 native snapshots
again gave the same complete file, byte for byte. The original failures
and the measured power and halo limits are unchanged.
