# Stars in a divided expanding box

The [registered dense control](PROTOCOL.md) passed on 30 December 2026.
One undivided run and three MPI layouts of the same executable evolved 4096
moving gas cells and 4096 live dark particles. The five record fingerprints
agreed at the initial state and after each of three accepted steps. Prior
stars drifted and received gravity on later steps.

| Scale factor | New stars | Stars in the box | Expected locked SFR (M☉/yr) |
| --- | ---: | ---: | ---: |
| 0.0100001 | 1662 | 1662 | 36.9545624 |
| 0.0100002 | 1662 | 3324 | 36.9538447 |
| 0.0100003 | 1659 | 4983 | 36.9531270 |

The high initial cloud fraction and the small mass per draw deliberately
exercise both outcomes of the random source. These rates describe this
artificial lattice only. The [source model](../../../docs/galaxy/COSMIC_STARS.md)
uses primordial cooling, zero UV, an evolving CMB and immediate thermal
feedback. The box is periodic, nonmagnetic and synchronized on one gravity
clock. This test leaves C3, large-volume validation and MPI scaling open.

## What runs on each rank

Call `enable_divided_stars(config)` on an initial `Universe::divided` box,
then `step(end)` on all ranks. The original source-free path and single-process
`enable_stars` interface retain their defaults.

* At the closing gravity kick, each owner passes just its own cells to
  [the common G3 source](../../../crates/galaxy-sim/src/cosmic/stars.rs).
  The seed, global gas ID and accepted step label the random draw. A failed
  source discards the private trial on every rank before any live change.
* Each rank shares a 15-word summary with the other ranks. A prefix of
  birth counts gives the same global IDs as visiting parents serially.
  Totals add rank subtotals, so their last bits can differ. The duration
  counts once. Expected masses follow local `Gas::own()` order.
* [The transfer](../../../crates/galaxy-sim/src/cosmic/stars/stellar_mpi.rs)
  sends 11 words per newborn to its persistent owner, including its parent,
  mass, metals, heat, position and velocity. Gas IDs precede dark IDs. For
  star n counted from zero, its ID is `gas.count() + particles() + n`.
  Its owner on P ranks is n modulo P, and its local index is floor(n/P).
  Old stars keep their owners. No rank assembles a full catalogue.
* After births, the solver refreshes gas copies and the distributed
  TreePM field with the new masses. It books the scaled binding change once.
  Each rank holds its own dark matter and stars, its gas cells, neighbour
  copies and the private trial. The trial rebuilds the divided mesh.
  The ranks communicate anew for load balancing and gravity.

Use `sources().unwrap().star_count()` for the whole box. `stars()` returns
only local stars. This G3-only comparison predates the [live K08
control](../live-k08-mpi/README.md) and [short dark clocks](../stars-clocks/README.md).
The divided source still excludes kinetic winds, sorting, merging,
splitting, magnetic fields and distributed stellar checkpoint files.
The per-rank summaries need assessment at larger process counts.

## Measured differences

At source `1ee6aab51`, [one](evidence/divided1.txt),
[two](evidence/divided2.txt) and [four](evidence/divided4.txt) MPI ranks
matched [the serial control](evidence/serial.txt). The
[four-rank guard case](evidence/guard4.txt) rejected inconsistent seeds
and step endpoints, then rejected a metal fraction of 0.03 on one owner.
After repair the first accepted endpoint matched the clean run.

| Quantity | Largest relative difference | Compared with |
| --- | ---: | --- |
| Source budgets, including SFR | 2.94 × 10⁻¹⁴ | Serial at each step |
| Energies | 5.33 × 10⁻¹⁴ | Serial at each step |
| Gas plus stellar mass | 5.25 × 10⁻¹⁴ | Initial total |
| Metals | 5.42 × 10⁻¹⁴ | Initial plus smooth yield |
| Momentum components | 6.30 × 10⁻¹⁴ | First step [without sources](evidence/plain.txt) |
| Thermal energy | 4.12 × 10⁻¹⁴ | First step plus scaled transfers |
| Kinetic energy | 5.25 × 10⁻¹⁴ | First step without sources |

All limits are 10⁻¹¹. The [comparison](compare.py) applies the registered
binding normalization. Each MPI rank hashes its owned rows with SHA-256,
including the global ID. The ranks add the four 64-bit words separately
with wrapping arithmetic. The five fingerprints cover gas and expectations,
dark matter, full stellar records, birth identities and current forces.
They compare the bits of individual rows independently of local ordering.
The comparison retains compact diagnostics instead of particle snapshots.

## Reproduction

[The receipts](evidence/receipts.json) identify the source, inputs, image,
resource requests, commands, workflow runs and output SHA-256 hashes.
They also record the ten single-process source regressions and an independent
prefix and duration test at `a1b7e78e1`. REANA initially failed to create
those jobs. All ran after confirming the names were unused and retrying.

Build [the MPI example](../../../apps/openmhd-mpi/examples/cosmic-stars-mpi.rs)
for the REANA image. The measured Linux x86-64 build used rustc 1.101.0,
Zig 0.14.1 targeting glibc 2.28, and MPICH 5.0.3. Release LTO was off and
codegen units were 16. The MPI wheel was
`mpich-5.0.3-py3-none-manylinux_2_28_x86_64.whl`, SHA-256
`6d92a4fc3783b23b661edb0237da274bf7818287c81cde6a24184113d6278b1c`.
The runtime archive contains `bin/mpiexec`, `bin/hydra_pmi_proxy`,
`lib/libmpi.so.12` and `lib/mpich/` from the wheel's data tree.

```sh
CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16 \
  cargo build --locked --release --manifest-path apps/openmhd-mpi/Cargo.toml \
    --target x86_64-unknown-linux-gnu --example cosmic-stars-mpi
```

For each case, stage the binary as `solver`, [case.py](case.py) and the
runtime as `mpi.tar`. Give each case its own concurrent REANA workflow with
4 GiB, one CPU requested per rank and one Rayon, OMP, BLAS and MKL thread
per rank. Use `timeout 900 python3 -B case.py RANKS MODE`. Use one rank
for `plain` and `serial`, 1, 2 and 4 for `divided`, and 4 for `guard`.
The wrapper checks distinct MPI process IDs within the job. The container
reported one available processor even for the multi-process runs, so these
measurements support layout equivalence only.

## Empty owners and replay

At `d4bbc89dc` a [second set of eight workflows](evidence/rerun/receipts.json)
repeated all six controls and added `emptyref` on one process and `empty` on
four. Every original endpoint record repeated exactly. One interrupted
MPICH upload was completed in the original two-rank workflow before start.

In the 4³ gas-only case, three ranks began with no matter. A rank with
an empty work vector must use the same TreePM work mode as its peers.
The code now agrees on the mode when dark particles are fewer than ranks.
After one step all four ranks owned stars. The
[undivided](evidence/rerun/emptyref.txt) and
[distributed](evidence/rerun/empty4.txt) runs reached 34, 66 and 93 stars.
All row fingerprints, source budgets and energies matched. The largest
relative mass and metal residuals were 7.69 × 10⁻¹⁶ and 1.13 × 10⁻¹⁵.

Verify the 25 archived outputs and repeat the comparisons with Python 3.10
or later from the repository root.

```sh
d=benchmarks/cosmology/stellar-mpi
python3 -B "$d/compare.py" "$d/evidence"
```
