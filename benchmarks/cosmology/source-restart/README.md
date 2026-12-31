# Restarting stars, gas and a live black hole on a new MPI layout

Both divided boxes resumed twice on different process counts. **All
particle, birth, gas, volume and force fingerprints matched uninterrupted
evolution** at every restored and advanced boundary. The active black hole
also repeated its orbit, activation, sample and transfers exactly.

All 15 [registered workflows](PROTOCOL.md) passed on REANA on 30 December
2026. Each stage ran in a separate invocation, using only the previous
job's checkpoint for simulation state. The [receipts](evidence/receipts.json)
record the file digest at both ends of each transfer. All four files
passed an independent check of 170 data blocks in total.

* **Active K08, 4 → 3 → 2 MPI ranks.** The 50 Mpc/h box reached a =
  0.010102 with 1,672 stars. A gas-funded seed became active before the
  first write. The next two intervals accreted 1,287.006 M☉/h and delivered
  57.83516 units of heat, each unit equal to 10¹⁰ M☉/h times (km/s)².
  Both restored intervals placed 3,072 dark particles on half steps and
  1,024 on quarter steps. Gas, stars and the sink used the outer clock.
* **Thermal G3, 1 → 4 → 1 MPI ranks.** The 1 Mpc/h box reached a =
  0.0100003 with 4,983 stars using ordinary synchronized steps. The
  size-one writer and reader both used the divided solver.

The [active clock](../active-k08-clocks/README.md), [live seed](../live-k08-mpi/README.md)
and [thermal stellar](../stellar-mpi/README.md) modes also repeated their
previous four-rank physical records. The [measured maxima](results.json)
below include both the restored states and the steps that followed.

| Largest relative difference | Active K08 | Thermal G3 |
| --- | ---: | ---: |
| G3 transfers this step versus uninterrupted | 6.81 × 10⁻¹⁵ | 2.94 × 10⁻¹⁴ |
| Cumulative G3 transfers versus uninterrupted | 0 | 2.94 × 10⁻¹⁴ |
| Energy terms versus uninterrupted | 1.71 × 10⁻¹⁴ | 5.32 × 10⁻¹⁴ |
| Baryon mass versus initial | 2.22 × 10⁻¹⁴ | 5.24 × 10⁻¹⁴ |
| Metals versus initial plus yield | 7.75 × 10⁻¹⁴ | 5.41 × 10⁻¹⁴ |
| Momentum components versus initial | 1.37 × 10⁻¹³ | 2.91 × 10⁻¹³ |

The registered limit was 10⁻¹¹. Changing the number of ranks changes the
order of some floating-point sums. Both source models' cumulative transfers
agreed with the sums of their accepted steps.

## The four saved boundaries

These are the complete, losslessly compressed files produced by the MPI
writers. The sizes are the uncompressed byte counts. The files contain
all 4,096 gas cells and 4,096 dark particles in each case.

| Physics | Scale factor | Writer → reader ranks | Stars | Checkpoint | Checksummed blocks |
| --- | ---: | ---: | ---: | ---: | ---: |
| Active K08 | 0.010100 | 4 → 3 | 1,646 | [875,808 bytes](evidence/mixed-start4.bin.xz) | 40 |
| Active K08 | 0.010101 | 3 → 2 | 1,660 | [877,472 bytes](evidence/mixed-middle3.bin.xz) | 43 |
| Thermal G3 | 0.0100001 | 1 → 4 | 1,662 | [877,568 bytes](evidence/thermal-start1.bin.xz) | 39 |
| Thermal G3 | 0.0100002 | 4 → 1 | 3,324 | [1,064,000 bytes](evidence/thermal-middle4.bin.xz) | 48 |

In four separate three-rank reader tests, every rank rejected the
changed stellar draw key, the wrong dark clock on all ranks, a wrong
maximum clock depth on just one rank, and a one-bit change at byte
offset 656,856 in the first mixed file. Each group then opened the
intact file in the same MPI session and recovered the first boundary.

These short nonmagnetic tests use synthetic gas and a selected central
aperture. They retain the [seed selection sensitivity](../active-k08-clocks/README.md#the-effect-of-the-clock).
They cover synchronized boundaries only. Incomplete block intervals,
wind credits, process loss, filesystem failure and long-term cosmological
accuracy remain outside this benchmark. All ranks of each job shared
one container, which reported one available processor. No multi-node
scaling or speed claim follows.

## Reproduction

Run `python3 -B benchmarks/cosmology/source-restart/compare.py` from the
repository root to inspect the archive. [The comparison](compare.py)
checks each receipt and the input sent to every downstream job.
[The independent reader](checkpoint.py) decodes the files without the
Rust loader. It checks the header, G3 and K08 budgets, block digests,
catalogue positions, ID assignment, birth metadata and mesh volumes.
Gravity is recomputed by the simulation after each read. Compare the
resulting force fingerprint to the uninterrupted one.

For a new campaign, use the [stellar build procedure](../stellar-mpi/README.md#reproduction)
at `d8cf38b7d` with the [MPI example](../../../apps/openmhd-mpi/examples/cosmic-stars-mpi.rs)
and [restart actions](../../../apps/openmhd-mpi/examples/cosmic_stars/restart.rs).
Stage the resulting executable as `solver`, the MPICH runtime as
`mpi.tar` and [the wrapper](case.py) in a fresh directory per independent
REANA workflow. Use one CPU and one Rayon thread per rank, single-threaded
auxiliary libraries, and 8 GiB per workflow. Run
`timeout 900 python3 -B case.py CASE`, replacing `CASE` with a name below.
The final digit is the MPI process count, including one for a size-one
divided box.

| Case | Required checkpoint |
| --- | --- |
| `active4`, `stellar4`, `live4` | None. These rerun the previous example modes. |
| `mixed-reference4`, `thermal-reference4` | None. Advance through all three intervals. |
| `mixed-start4`, `thermal-start1` | None. Advance to the first boundary and write. |
| `mixed-middle3`, `thermal-middle4` | The corresponding first file. Advance to the second boundary and write. |
| `mixed-finish2`, `thermal-finish1` | The corresponding second file. Advance to the final boundary. |
| `mixed-key3`, `mixed-clock3`, `mixed-rank3`, `mixed-corrupt3` | The first mixed file. Reject the bad input, then open the intact file. |

Start ready jobs concurrently. Download `next.bin` from each writer,
verify its size and SHA-256 against its FILES line, and upload those exact
bytes as `previous.bin` to each dependent job. Keep both names within the
shared directory visible to all ranks in that job. To replay from the
archived files, decompress the appropriate `.bin.xz` first.
