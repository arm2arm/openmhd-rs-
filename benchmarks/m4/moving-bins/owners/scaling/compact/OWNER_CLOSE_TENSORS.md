# Face covariance at synchronization

On the 8³ irregular gas mesh with eight ranks, the number of face
covariance tensors held across all ranks at synchronization fell from
32,488 to 7,663. The four closing ticks received
11.75% fewer application bytes. Over all 16 ticks the
reduction was 1.60%. All five paired runs matched the
serial calculation at every tick.

## Implementation and scope

The opt-in `--owner-close-tensors` option extends
[owner curl](OWNER_CLOSE_CURL.md). Mixed ticks already route
[face covariances](FLUX_MOMENTS.md) to their consumers. The
[closing step](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps.rs)
now selects the same producer partition before clipping an irregular
mixed Lloyd endpoint. Each incident owner has the measured tensor.
When a third rank evaluates the Riemann flux, the left owner sends it
the tensor and checks a receipt covering the exact packet. The decision
uses the current cell cut and the ordered assignment of flux jobs.
All ranks agree on the route before exchanging records.

The next mixed window evaluates velocity-dependent rates on this same
geometry before moving the histories to any new owners. For a common
Heun step the [opening](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/opening.rs)
reconstructs the complete geometry once from the accepted sites and
the already selected velocity. The cell order, magnetic field bits and
common clock must agree. Uniform-volume Fourier candidates retain the
full fallback. The serial path, defaults and native format are unchanged.

The collective field diagnostic still returns the complete field and
surface geometry. A caller requesting an unrelated face covariance
gets a geometry error. This differs from the earlier owner curl path,
which kept every covariance in the geometry after restricting the
operator's own copies.

## Measurements

[REANA records](../../../../../../tests/reference/m3_owner_close_tensors/ddccbb3f8a/)
use one release binary for both paths and each serial control. The
periodic unit cube uses binary64 ideal MHD in code units, γ = 5/3,
unit magnetic permeability, no gravity and Lloyd correction capped at
0.1 times the sound speed. The 4³ and 8³ runs use 16 ticks of 2⁻²³
and 2⁻²⁷ respectively. Each configuration lists MPI ranks × Rayon
workers per rank. Counts sum over ranks at each of ticks 4, 8, 12 and
16. The incident and third-party counts together give the new inventory.

| Cells | Layout | Prior copies | Incident | Third-party | New copies | Reduction |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4³ | 3 × 2 | 1,611 | 747 | 66 | 813 | 49.5% |
| 4³ | 4 × 2 | 2,148 | 809 | 87 | 896 | 58.3% |
| 4³ | 8 × 1 | 4,296 | 903 | 215 | 1,118 | 74.0% |
| 8³ | 4 × 2 | 16,244 | 5,240 | 907 | 6,147 | 62.2% |
| 8³ | 8 × 1 | 32,488 | 5,732 | 1,931 | 7,663 | 76.4% |

On 8³ and eight ranks, publication receipts per close fell from
3,963,267 to 2,570,344 bytes. Direct delivery, length words
and receipts added 112,243 bytes per close. The net saving of
5,122,720 bytes across the four closes agrees with the
difference between total application receive counters. The
[accounting check](close_tensors.py) verifies the incidence, ownership,
tensor symmetry encoding, previous drift subscriptions, packet counts
and byte changes against every rank history. Agreement collectives and
MPI transport overhead are outside the counters.

| Cells | Layout | Prior bytes | New bytes | Reduction | Elapsed s | Peak MiB per rank |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4³ | 3 × 2 | 17,419,580 | 17,225,788 | 1.11% | 43.775 → 45.157 | 49.03 → 48.38 |
| 4³ | 4 × 2 | 19,047,772 | 18,754,540 | 1.54% | 23.055 → 73.443 | 47.59 → 45.18 |
| 4³ | 8 × 1 | 48,143,594 | 47,464,554 | 1.41% | 292.460 → 295.858 | 44.41 → 44.93 |
| 8³ | 4 × 2 | 169,436,540 | 167,258,156 | 1.29% | 117.612 → 305.587 | 121.68 → 120.09 |
| 8³ | 8 × 1 | 319,185,804 | 314,063,084 | 1.60% | 343.141 → 122.199 | 114.97 → 117.10 |

Elapsed time includes the driver and checkpoints. Peak memory is the
maximum reported process high-water mark over ranks, converted from KiB.
Each option ran once in a separate REANA workflow with MPICH. These
observations cannot establish a speedup or a change in peak memory.

## Correctness and reproduction

* Serial and MPI traces matched including the pending checkpoint digests.
  Every completed native file was byte-identical to the matching serial
  file. A two-rank checkpoint with 32 pending cells resumed on four
  ranks for all 14 remaining ticks. The three- and eight-rank 4³
  comparisons rejected and retried a migrated window.
* The four-rank fault run removed a tensor packet and separately changed
  one mantissa bit in a resealed packet. Every rank had to reject each
  step and recover its previous parent. The clean retry and subsequent
  transition to a common clock matched serial.
* The [independent replay](test_close_tensors.py) compares the control
  with the earlier build, verifies the nested seals and distinguishes
  build identities from the numerical and restart state.

Run `python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_close_tensors.py -v`
from the repository root. For fresh comparisons use the [owner curl
instructions](OWNER_CLOSE_CURL.md#reproduction), keep
`--owner-close-curl` on both MPI runs and add `--owner-close-tensors`
only to the trial. Pass `direct owner-close-tensors` to the four-rank
fault driver. The [case script](../../../../../../tests/reference/m3_owner_close_tensors/ddccbb3f8a/tensor_case.py.txt)
records the command lines and thread settings.

M3 remains open. Every rank still receives the cell catalogue, face
areas and centroids. The synchronized restart writer still assembles
global records. Matched inter-node scaling and the M2 physical accuracy
checks remain separate requirements.
