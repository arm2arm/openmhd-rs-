# Synchronized curl and mesh motion on MPI owners

`--owner-close-curl` extends the [separate magnetic inputs](OWNER_CLOSE_INPUTS.md)
on irregular mixed Lloyd timesteps. At synchronization each rank now
builds the quadratic fits needed by its magnetic rows, their gradient
stencils and its assigned flux faces. The physical curl stores face
moments only for the faces touching owned cells. Each rank computes the
cell motion for its own cells and obtains the missing volume and centroid
derivatives from their owners.

The [operator](../../../../../../crates/mhd-vector-pot/src/operators3/shared_face/local.rs)
checks the periodic identities of the rebuilt stencils. The next window
can reuse the accepted keys and the projection with its completed
transpose. The synchronized field and restart data retain their existing
ordering. The full geometry and motion catalogues, periodic stencil
identities and complete face metrics are still needed. The saved face
moments counted below belong to the curl operator alone.

## What crosses a rank boundary

* The [transpose exchange](../../../../../../crates/mhd-vector-pot/src/moving3/projection/columns.rs)
  sends three binary64 coefficients per remote entry and 176 bytes of
  framing and integrity data per nonempty packet.
* Each imported cell motion uses 32 bytes. The motion plan uses a
  separate 32-byte check for each remote rank.
* The [closing check](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/metric/owned.rs)
  joins the transpose packet fingerprint with the ordered cell ordinals
  and the four motion values actually available to the receiver. It also
  covers source, destination, tick, time and the generator trajectory.
  One 32-byte digest per nonempty directed pair must agree before the
  step can commit.
* For the native restart witness, owners use the same subscriptions to
  receive unprojected vector potential rates. These cost 24 bytes per
  imported cell plus a separate plan check and a content digest per
  communicating peer. All three direct exchanges charge eight bytes per
  remote rank for lengths. The rank agreement collectives are outside
  these application counters.

The first integration run failed on the fourth tick. The writer still
tried to apply a full curl to the unprojected rates with only its local
fits. The [corrected route](../../../../../../crates/mhd-vector-pot/src/moving3/stage/routing/writer.rs)
computes the final subtraction on the owners. With C the discrete curl,
the defect is evaluated as (target − (dC/dt) A) − C(raw), preserving the
serial order of subtraction. The writer still collects the rate vectors
and defects in global cell order.

## Validation

The [archived REANA cases](../../../../../../tests/reference/m3_owner_close_curl/36a960b9a0/)
use the [periodic irregular gas model](../../geometry/opening/README.md)
in code units, binary64, γ = 5/3, unit magnetic permeability and no
gravity. The Lloyd correction is capped at 0.1 times the sound speed.
The 4³ runs use 16 ticks of 2⁻²³ and the 8³ runs use 16 ticks of 2⁻²⁷.
The previous and new options share a release binary and physical inputs.
The [audit](close_curl.py) checks all four synchronizations at ticks
4, 8, 12 and 16. The contact graph and decomposition remain fixed within
each window. The previous drift in that window supplies a separate check
on fits, stored moments, motion and transpose counts.

Counts are summed over MPI ranks at one synchronization. Each row
reports the previous path followed by the new path. Sample slots
include periodic images. The totals cover all copied fits, including
those needed for a face assigned to this rank. They do not measure
resident memory.

| Cells | Ranks × workers | Quadratic fits | Fit sample slots | Curl face moments |
| --- | ---: | ---: | ---: | ---: |
| 4³ | 3 × 2 | 192 → 192 | 16,560 → 16,560 | 1,611 → 747 |
| 4³ | 4 × 2 | 256 → 256 | 22,080 → 22,080 | 2,148 → 809 |
| 4³ | 8 × 1 | 512 → 512 | 44,160 → 44,160 | 4,296 → 903 |
| 8³ | 4 × 2 | 2,048 → 1,988 | 165,800 → 161,079 | 16,244 → 5,240 |
| 8³ | 8 × 1 | 4,096 → 3,551 | 331,600 → 288,004 | 32,488 → 5,732 |

At 8³ with eight ranks, retained face moments fell by **82.4%**.
The quadratic fit count fell by 13.3% and fit sample slots by
13.1%. Every rank still needed every vector potential sample at
this size. On 4³ the stencil still required all the quadratic fits.

## Communication and timing

These are application counters for the entire 16-tick run. Each pair
comes from separate REANA workflows using MPICH. Elapsed times are
single observations and include the driver's checkpoint operations.

| Cells | Ranks × workers | Prior received bytes | Owner curl received bytes | Change | Prior s | Owner curl s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4³ | 3 × 2 | 17,137,276 | 17,419,580 | +1.65% | 44.735 | 55.304 |
| 4³ | 4 × 2 | 18,703,324 | 19,047,772 | +1.84% | 50.433 | 8.165 |
| 4³ | 8 × 1 | 47,631,082 | 48,143,594 | +1.08% | 76.073 | 10.518 |
| 8³ | 4 × 2 | 162,161,468 | 169,436,540 | +4.49% | 131.335 | 160.453 |
| 8³ | 8 × 1 | 309,513,068 | 319,185,804 | +3.13% | 145.328 | 171.449 |

On 8³ with eight ranks the extra transfers cost 9,672,736 bytes across the
four closes. The [replay](test_close_curl.py) accounts for each imported
coefficient, motion sample, unprojected rate, length and digest. The
increase was **3.13%** over the whole run. The new path took longer
in 3 of five pairs. These measurements do not establish a speedup.
Keep the path opt-in and measure peak memory and elapsed time on
matched placements before considering a default change.

## Correctness checks and limits

* Both paths matched the serial reference at every tick, including the
  checkpoint digest. The final files were identical. The prior build
  matched after verifying the seals and accounting for build identity.
* A pending checkpoint from two ranks with 32 pending cells resumed
  on four ranks and reproduced all 14 remaining ticks. The three- and
  eight-rank 4³ runs also rejected and retried a window after migration.
* The four-rank fault test changed one finite transpose coefficient,
  one cell-motion entry and one unprojected rate in separate attempts.
  All ranks had to reject each attempt, preserve the rollback state and
  match serial on retry.
* An independent Rust test compares derivatives to the full operator on
  noncontiguous, empty and singleton cuts. The mixed-clock test includes
  a transition back to a common clock.

The checks establish agreement for this transport change. They add no
independent measurement of physical accuracy. The [earlier difference
between MPI installations](STENCIL_OPEN.md#evidence-and-limits) remains
open. M3 also needs distributed geometry, removal of remaining global
stages and repeated inter-node scaling measurements.

## Reproduction

Run the archive checks from the repository root with Python 3.11 or
later. For fresh MPI comparisons, use the [build and run_gas function](STENCIL_OPEN.md#reproduction)
with four ranks and two physical cores per rank. The
[case driver](../../../../../../tests/reference/m3_owner_close_curl/36a960b9a0/curl_case.py.txt)
records each REANA invocation.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_close_curl.py -v
result=$(mktemp -d)
run_closing_curl() {
    output_file=$1
    mesh_side=$2
    shift 2
    run_gas "$output_file" "$mesh_side" --stencil-open --compact-columns \
        --writer-rates --owner-gas-close --owner-close-matrix --owner-close-field \
        --owner-close-inputs "$@"
}
for n in 4 8
do
    side=""
    if test "$n" = 8
    then
        side=8
    fi
    run_closing_curl "$result/prior$n.bin" "$side"
    run_closing_curl "$result/trial$n.bin" "$side" --owner-close-curl
    cmp "$result/prior$n.bin" "$result/trial$n.bin"
done
mpiexec -n 4 "$bin/moving-face-faults" direct owner-close-curl
```
