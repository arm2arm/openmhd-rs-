# Work that was only on the development laptop, 25 December 2026

On 25 December every branch and working copy on the laptop was compared with
`main` and with the branches on GitHub. The table shows where the
work of each local-only branch or uncommitted change is kept.

| Local work | Kept in |
| --- | --- |
| Two slide decks | [`docs/slides`](../../slides/), identical files |
| Project requests in several copies of `prompt.md` | [`prompt.md`](../../../prompt.md), with private details removed |
| Fixed 64³ vortex controls, moving gas cloud, collapse of an irregular gas sphere, seven-hour proposal | [Archive of 13 December](../2026-12-13/README.md) |
| Independent review of the C03 driver | [`PHASE0_REVIEW.md`](../../../benchmarks/m2/c03/PHASE0_REVIEW.md) |
| Mixed gas checks between MPI ranks | [`benchmarks/m3/mixed-gas`](../../../benchmarks/m3/mixed-gas/) |
| Rejection of a nonzero induction source on cells without a resolved curl | `crates/mhd-vector-pot/src/moving3/projection.rs` |
| Frame output of the gas blob example | `crates/cosmology/examples/gas-blob.rs` |
| One-off timing workflow for the serial tests | Branch `perf/serial-check-timing` |
| First version of the fused gravity kicks | [`fused-kicks.patch`](fused-kicks.patch), new here |

`fused-kicks.patch` joins neighbouring half kicks of the block time steps into
one kick and adds the option `--block-step-fused` to the `cosmology-box`
example. It applies to commit `a0d9438e513c`. It is an earlier version of the
code on branch `sync/c1-fused-reference` (#114), is not part of the current
solver, and was not run again for this archive.
