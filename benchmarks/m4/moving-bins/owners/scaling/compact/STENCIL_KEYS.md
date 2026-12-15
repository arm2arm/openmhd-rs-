# Stencil identities for a moving window

The opening fit supplied two different things to a moving window.
It evaluated the initial field, then specified which periodic
samples to retain during motion. The
[restricted fit](../../../../../../crates/mhd-vector-pot/src/operators3/shared_face/local.rs)
now uses an ordered table of sample identities for the second
task. It still fits new coefficients to the current geometry.
Both the real owner and its periodic image matter. The regression
changes just the image to ensure that the operator refuses a
different sample with the same owner.

The [opening window](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/window.rs)
shares this table between moving stages. With local rollback
the opening coefficients can drop after the first drift.
Stationary integration keeps its full operator.

Formatting, strict Clippy, 1,010 workspace tests and three MPI
tests passed on REANA. Ten separate release cases were excluded.
All 17 comparisons agreed in physical history, rank work and
application bytes. Checkpoints matched the serial file within
each build. With resident rollback a separate reference keeps the
parent alive. Storing both representations raised peak memory
by 0.96% and 1.30% in single 16³ trials on four and eight ranks.

## Two-node measurements

Both builds use [owner-local rollback](OWNER_ROLLBACK.md) for MPI,
the [same 16³ periodic switching wave](OWNER_LLOYD.md#matched-trajectories)
and the same output schedule. The preceding [change](OPENING_SUPPORT.md)
is the control. The test counts below cover the vector-potential
crate in release mode on nnewl2.

| Solver | Source revision | Tests passed |
| --- | --- | ---: |
| Control | `9c38322f369ac3f73cc1a536cb5ff03ce8d4d0b6` | 213 |
| Trial | `180852569b5b90ea1985ffe2b8202e05152147c9` | 213 |

The [driver](mean_scaling.py) at
`30605ceeb52dfdfdf6d25f0187e3b36db3f9306a`
ran both serial references in job 4991. Jobs 4993 and 4994
each ran three pairs in alternating order with the same CPU
placement within pairs. All twelve MPI runs reproduced their
own serial histories, including four divergence diagnostics,
and their complete native checkpoint. Across builds, the
[read-only comparison](compare_checkpoints.py) verified executable
identities and file seals before comparing the other 688,594 bytes.
All agreed. Work, received bytes and rollback counts matched for
this wave.

Each entry below is a median of three runs. Wall time includes
Slurm launch. Rank time and peak process memory use the maximum
over ranks in each run. Application receive totals sum the ranks.

| Ranks × workers | Mode | Wall time (s) | Slowest rank (s) | Largest peak (KiB) | Received bytes |
| --- | --- | ---: | ---: | ---: | ---: |
| 4 × 2 | control | 28.964 | 22.093 | 457,928 | 2,121,866,288 |
| 4 × 2 | trial | 28.552 | 21.743 | 435,116 | 2,121,866,288 |
| 8 × 1 | control | 35.551 | 28.403 | 367,396 | 3,341,951,040 |
| 8 × 1 | trial | 34.665 | 27.592 | 340,108 | 3,341,951,040 |

Within each pair the change is 100 × (trial / control − 1).

| Ranks × workers | Wall time | Slowest rank | Largest peak |
| --- | ---: | ---: | ---: |
| 4 × 2 | -2.741%, +1.180%, -1.220% | -3.319%, +1.739%, -1.390% | -5.306%, -4.982%, -4.816% |
| 8 × 1 | -2.494%, -2.508%, -2.408% | -2.799%, -2.856%, -2.583% | -7.196%, -7.736%, -7.172% |

Across the six matched pairs, peak process memory fell in every
pair. The drop in median peak was 4.98% at four ranks and 7.43%
at eight. Median wall time fell 1.42% and 2.49%. One four-rank
pair took longer and all three eight-rank pairs were faster. The
timings describe these builds and placements at fixed problem size.
The opening support, table of identities, complete accepted mesh
and synchronized state are still replicated.

## Reproduction

Build the two source revisions independently using the
[same toolchain](OWNER_LLOYD.md#reproduction). Stage the control
as `before` and `before_revision`, the trial as `driver` and
`revision`, and the helpers from the driver revision alongside
the toolchain record. Use `16 --window-inputs` for the serial
pair and append the serial output directory for each MPI
allocation. Keep each restart with its original executable.

The [Slurm archive](../../../../../../tests/reference/m3_stencil_keys/180852569b/slurm.json.gz)
contains build and script digests, placements, work, histories,
timings, peak memory and native file hashes. The
[REANA evidence](../../../../../../tests/reference/m3_stencil_keys/180852569b/README.md)
also covers resident rollback, rejection and a pending restart
from two ranks to four. Replay the checks with Python 3.12 from
the repository root.

```bash
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_stencil_keys.py -v
```
