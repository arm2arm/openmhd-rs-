# Stellar births and black-hole heat across an MPI restart

**All seven command-line jobs passed on 30 December 2026.** A two-rank
checkpoint continued on three ranks with the same final gas, dark matter
and 8,192 stellar records as the uninterrupted three-rank run. Each
[decoded table](results.json) has the same SHA-256 digest in global ID
order. Birth histories and all black-hole rows also agreed exactly after
combining the writer files. The full checkpoint bytes differ. Floating-point
reductions in the source histories changed by at most 2.50 × 10⁻¹⁴ relative,
within the [registered](PROTOCOL.md) 10⁻¹¹ limit.

| Case and archive | Ranks | Final a | Stars | Outcome |
| --- | ---: | ---: | ---: | --- |
| [direct3](evidence/direct3.xz) | 3 | 0.010101 | 8,192 | Seed and heat without stopping |
| [seed2](evidence/seed2.xz) | 2 | 0.0101 | 4,096 | Seed assembled from gas, host above threshold |
| [resume3](evidence/resume3.xz) | 3 | 0.010101 | 8,192 | Restored seed2, accreted and heated |
| clock3 | 3 | — | — | Refused changed dark clock with files unchanged |
| [gas2](evidence/gas2.xz) | 2 | 0.0100001 | 64 | Thermal G3 with one empty gas owner |
| [gas1](evidence/gas1.xz) | 1 | 0.0100002 | 128 | Restored gas2 and retained both birth histories |
| wind2 | 2 | — | — | Refused winds before creating a directory |

The `wind2` refusal describes the revision tested here. A later
[distributed wind comparison](../wind-mpi/README.md) exercises the
paired kicks and their own version of the checkpoint.

The active fixture used 4,096 moving cells and 4,096 dark particles in
a periodic 50 comoving Mpc/h cube. At a = 0.0101 the aperture contained
6.23955 units of stellar mass against the 1.2 threshold. Each mass unit
is 10¹⁰ M☉/h. The seed took 0.002 units of gas. The second step accreted
1,159.463 M☉/h and delivered 52.10367 units of heat, each unit equal to
10¹⁰ M☉/h × (km/s)². This matches 0.005 ΔM c². Across the five successful
evolutions the largest relative baryon and enrichment errors were
5.28 × 10⁻¹⁴ and 6.05 × 10⁻¹⁴ respectively.

These are deliberately dense clouds with a tiny stellar target. The rate
and the number of draws describe the fixture. They cannot establish a
cosmic star-formation history. The dark clock used its coarsest bin in
this example. The separate [substep experiment](../source-restart/README.md)
covers half and quarter intervals, the restored forces and subsequent motion.

## Reproduce the comparison

Run from the repository root with Python 3.10 or later.

```sh
d=benchmarks/cosmology/source-driver-mpi
python3 -B "$d/compare.py" | cmp - "$d/results.json"
```

The [reader](checkpoint.py) checks the header, all 190 data pages in
the five files, endpoints, stellar identities and physical rows. The
[audit](audit.py) checks [receipts](evidence/receipts.json), commands,
the bytes supplied to each resumption, history totals, gas inventories,
stellar mass and metals, SFR and black-hole heat. Each xz file contains
base64 values keyed by the original filenames in a JSON object.

To reproduce the REANA cases use source `25cc67c73`, including the
[launcher](case.py), with the driver built at `4ae487bfd`. Use
`cargo build --locked --release --target x86_64-unknown-linux-gnu --manifest-path apps/openmhd-mpi/Cargo.toml --example cosmic-box-mpi`
with MPICH 5.0.3, LTO off and 16 codegen units. Stage the binary as
`solver` and MPICH as `mpi.tar` with `bin/` and `lib/`. In a separate
job per case run `python3 -B case.py NAME`. Supply the parent's `next.xz`
unchanged as `previous.xz` for resume3, clock3 and gas1. Request one CPU
per rank and 8 GiB per job and set all thread counts to one. The containers
reported one processor. These jobs measure correctness only. The
[driver instructions](../../../docs/galaxy/COSMIC_MPI.md) include a
two-command example.
