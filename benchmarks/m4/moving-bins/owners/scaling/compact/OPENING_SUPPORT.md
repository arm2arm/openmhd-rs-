# Release the opening operators after the first drift

A [mixed window](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/window.rs)
needs its initial geometry, mesh velocities, original magnetic samples
and smooth cutoff for later checks. It can release the other operators
from the opening epoch once the current metric moves on. The test
keeps weak references to check both lifetimes. A stationary step still
borrows its original epoch. With resident rollback a separate parent
can keep the full epoch alive.

On REANA, formatting, strict Clippy, 1,010 workspace tests and three
MPI tests passed. Ten separate release cases were excluded. All 17
comparisons agreed in physics, work and application traffic. The
single-run memory reduction at 16³ was larger with local rollback
than with resident rollback. The 4³ eight-rank rejection case used
0.87% more memory.

## Two-node measurements

Both builds use [owner-local rollback](OWNER_ROLLBACK.md) for MPI,
the [same 16³ periodic switching wave](OWNER_LLOYD.md#matched-trajectories)
and a checkpoint at every tick. The preceding [change](WINDOW_INPUTS.md)
is the control. The test counts below cover the vector-potential
crate in release mode on nnewl2.

| Solver | Source revision | Tests passed |
| --- | --- | ---: |
| Control | `d2b75a42fda2212d26b8c1c60a55fcd11b1e7376` | 213 |
| Trial | `9c38322f369ac3f73cc1a536cb5ff03ce8d4d0b6` | 213 |

The [driver](mean_scaling.py) at
`1b8f9e31ec6e17a07d82d2ae18d804d35becd117`
ran both serial references in job 4978. Jobs 4989 and 4990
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
| 4 × 2 | control | 28.659 | 21.682 | 522,232 | 2,121,866,288 |
| 4 × 2 | trial | 29.109 | 22.092 | 458,072 | 2,121,866,288 |
| 8 × 1 | control | 35.027 | 28.003 | 420,440 | 3,341,951,040 |
| 8 × 1 | trial | 36.150 | 28.937 | 367,284 | 3,341,951,040 |

Within each pair the change is 100 × (trial / control − 1).

| Ranks × workers | Wall time | Slowest rank | Largest peak |
| --- | ---: | ---: | ---: |
| 4 × 2 | +1.574%, +1.228%, +1.573% | +1.894%, +1.449%, +1.734% | -11.918%, -12.337%, -12.286% |
| 8 × 1 | +3.172%, +3.306%, +3.125% | +3.311%, +3.511%, +3.321% | -12.521%, -12.511%, -12.799% |

The median peak fell 12.29% on four ranks and 12.64% on eight.
Wall time rose 1.57% and 3.21% respectively. All six pairs took
longer, including when measured by slowest rank. This change
reduces storage for the tested local rollback configuration.
The measurements do not identify the cause of the timing change.

The complete accepted mesh, opening stencil fits and synchronized
state still scale with global cell count. This comparison alone
cannot establish strong or weak scaling.

## Reproduction

Build the two source revisions independently using the
[same toolchain](OWNER_LLOYD.md#reproduction). Stage the control
as `before` and `before_revision`, the trial as `driver` and
`revision`, and the helpers from the driver revision alongside
the toolchain record. Use `16 --window-inputs` for the serial
pair and append the serial output directory for each MPI
allocation. Keep each restart with its original executable.

The [Slurm archive](../../../../../../tests/reference/m3_opening_support/9c38322f36/slurm.json.gz)
contains build and script digests, placements, work, histories,
timings, peak memory and native file hashes. The
[REANA evidence](../../../../../../tests/reference/m3_opening_support/9c38322f36/README.md)
also covers resident rollback, rejection and a pending restart
from two ranks to four. Replay the checks with Python 3.12 from
the repository root.

```bash
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_opening_support.py -v
```
