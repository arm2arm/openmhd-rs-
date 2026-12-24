# Moving-mesh timesteps and magnetic face assignments

[Controls and stops](PLAN.md) · [Parallel results](../../../docs/M3_PARALLEL_RESULTS.md) · [Earlier timing experiment](../../../docs/paper/AI_NATIVE_METHODS_DRAFT.md#53-separating-magnetic-reconstruction-from-the-neighbour-search)

Two operations recur on an irregular Lloyd mesh. A new window needs a stable timestep for every cell. Each drift also needs an assignment of Riemann problems to ranks. We measured the incoming timestep packets and the number of face assignments available for reuse. All comparisons use MPICH on REANA. They do not measure scaling across nodes.

## When may an owner skip sending its clock limits?

The opt-in `--cap-clock` switch requires `--stencil-open`. Place it after any `--tight-path` or `--path-halo` switch and before `--restart-reader` in the [MPI example](../../../apps/openmhd-mpi/examples/moving-owners-mpi.rs).

Each rank already has every user ceiling and the attempted width W. An owner compares 7/8 of its newly staged CFL limit with min(ceiling, W) for each local cell. A tighter limit anywhere selects the original exchange everywhere. Invalid inputs on any owner stop the attempt. Otherwise the clipped ceilings reproduce the scheduler inputs exactly, including equality. The [clock decision](../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/opening/sparse.rs) runs again on each reopening and each retry. The [dyadic neighbour limiter](../../../crates/mhd-parallel/src/time_bins.rs) is unchanged.

A successful vote needs agreement on the parent and width and one sum of two signed 64-bit words. Each rank avoids one packet from every other rank. Each packet has a 64-byte envelope, a 40-byte length-prefixed key, an 8-byte rank and one 8-byte value per cell on the sender. The limiter now reads face endpoints without materializing another projection of every metric.

## How long is a face assignment valid?

With `--owner-slopes`, a restricted drift first computes flux producers for the [face moment exchange](../../../crates/mhd-vector-pot/src/moving3/local_steps/metric.rs). Each rank passes its sorted list of assigned indices to the [magnetic stencil](../../../crates/mhd-vector-pot/src/moving3/local_steps/metric/owned.rs) on the same geometry. This removes a second Peano–Hilbert ordering and assignment. The stencil visits incident and assigned faces. The moment exchange still constructs the global ordering once. Every required face flux and magnetic fit is still evaluated.

The one-use list is tied to geometry epoch, curve, rank and rank count. A change to any of them invalidates the list. It is not checkpointed. A new drift computes new assignments. Each window reopening still computes the partition afresh.

## What the runs measure

Each revision used 11 distinct workflows. The periodic unit cube contains an ideal gas with γ = 5/3 and unit permeability in code units. The [fixture](../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs) initializes a shear and a uniform magnetic field (0.125, −0.0625, 0.25). It uses binary64, one Lloyd iteration with a sound-speed fraction of 0.1 and mixed dyadic clocks. A two-rank checkpoint at tick 2 contains 32 pending cells at 4³ and 128 at 8³. The last rank reads the checkpoint on continuation. Both clock settings resume all 14 remaining ticks with the same trajectory halo and owner-limited reconstruction.

The first table sums incoming clock packets across all ranks over the three reopenings at ticks 5, 9 and 13. Recorded MiB sums the broader application receive counters over each entire continuation. These counters exclude MPI protocol overhead and do not account for all collectives. Zero in the clock column means that no limit packets were received. The second table counts face assignments reused across 14 drift stages, once per global face per drift. The last table gives maxima over all 16 serial ticks. Every continuation must match the corresponding diagnostics exactly.

<!-- replay: python3 verify_clock.py -->

| Cells | MPI × workers | Baseline clock bytes | Voted clock bytes | Recorded MiB, baseline | Recorded MiB, vote |
| --- | --- | ---: | ---: | ---: | ---: |
| 4³ | 4 × 2 | 8,640 | 0 | 18.0847 | 18.0756 |
| 8³ | 4 × 2 | 40,896 | 0 | 159.3646 | 159.3247 |
| 8³ | 8 × 1 | 104,832 | 0 | 297.5513 | 297.4473 |

| Cells | MPI × workers | Reused face assignments over 14 ticks | Most on one rank per tick |
| --- | --- | ---: | ---: |
| 4³ | 4 × 2 | 7,518 | 135 |
| 8³ | 4 × 2 | 56,854 | 1,016 |
| 8³ | 8 × 1 | 56,854 | 508 |

| Cells | Max. geometric conservation error | Max. absolute budget residual | Max. projection residual |
| --- | ---: | ---: | ---: |
| 4³ | 2.5611e-15 | 4.4409e-16 | 8.2078e-12 |
| 8³ | 5.1844e-15 | 2.0094e-15 | 7.5984e-12 |

All twelve continuations matched their same-build serial final bytes and per-tick histories. The cross-build check compares physical diagnostics and decoded checkpoints, retaining binary-specific metadata. Positive pressure and density, geometric conservation error ≤ 10⁻¹², absolute budget residual ≤ 10⁻¹⁰ and projection residual ≤ 10⁻⁹ are required. The projection residual measures the linear solve. No independent magnetic-divergence convergence result follows from it.

### Failure and recovery

The [MPI fault example](../../../apps/openmhd-mpi/examples/moving-face-faults.rs) changes only the last rank’s contribution at the clock collective. A malformed vote must reject the attempt on all ranks and preserve the accepted checkpoint. On retry a single tighter vote forces the original packets on every rank. The actual CFL values stay unchanged. The next two windows must again certify the ceilings. The two- and four-rank controls compare each of 16 checkpoints against serial. They exercise the collective response to a veto, while the Rust unit tests cover the arithmetic threshold, a changed retry width, malformed inputs and an empty owner.

## Reproduce the evidence

Run from the root with Python 3.11 or newer. The archive replay needs no MPI runtime.

```sh
python3 -B benchmarks/m3/clock-caps/verify_clock.py
python3 -B benchmarks/m3/clock-caps/test_clock.py -v
```

| Revision | Inputs and outputs |
| --- | --- |
| [Clock check](https://github.com/arm2arm/openmhd-rs-/commit/ad6bcc2e102c8fa9d91705d5cc9a869eb81598ff) | [Case runner](../../../tests/reference/m3_clock_caps/ad6bcc2e10/case.py.txt) and [native checkpoint archive](../../../tests/reference/m3_clock_caps/ad6bcc2e10/mpich.zip) |
| [Clock and face assignments](https://github.com/arm2arm/openmhd-rs-/commit/6f3bf854ec8c5282303bb418a36f4fc0e0091f71) | [Case runner](../../../tests/reference/m3_clock_caps/6f3bf854ec/case.py.txt) and [native checkpoint archive](../../../tests/reference/m3_clock_caps/6f3bf854ec/mpich.zip) |
| [Additional fault driver](https://github.com/arm2arm/openmhd-rs-/commit/f1e86be95be5dab118fb8a121f61b64b3fdb9a6c) | [Runner](../../../tests/reference/m3_clock_caps/f1e86be95b/fault.py.txt) and [two recovery records](../../../tests/reference/m3_clock_caps/f1e86be95b/faults.json) |

The two archives include the serial reference, two-rank prefix, rank traces, solver and runner hashes, and the original owner-slope rollback control. The immutable inputs are checked against the [previous trajectory comparison](../trajectory-halo/README.md). Only the MPI fault example changed in the Rust source for the additional recovery controls.

### Remaining work

The accepted geometry, full face catalogue, generator velocity map, ceiling array and global parts of synchronized stepping still limit scaling. This experiment measures work and application data movement. A speed claim requires repeated timings with controlled run order. M3 also requires the integrated multi-node comparison on Slurm.
