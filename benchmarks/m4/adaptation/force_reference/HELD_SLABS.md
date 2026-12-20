# Held gravity kicks on distributed PM slabs

20 December 2026 UTC · [Force tests](../../../cosmology/treepm/SLABS.md) · [Gravity schedule](INTERLACE.md)

## Protocol before the MPI comparisons

Keep the existing volume weights, particle rules, binary64 periodic
unit box, ideal MHD gas, fixed scale factor and three dyadic levels.
Compare only where the long force and the held force history reside.
Use the serial schedule to select disjoint source masks on every
rank. Both species still serve as targets even when their own source
mass is zero in a particular mask. Return the final weighted fields
to the existing common gas and particle integrator once per boundary.
The accepted geometry, weights and energy checks remain replicated.

1. Run the existing small PM suite with `--held`. Require the 5³
   and 8³ interlaced gas and particle kicks to reproduce every serial
   component bit for bit at all five boundaries. Check the sequence of
   13 masked solves, including an idle rank and two local workers.
2. On multiple ranks, change one rank's bins and a particle mass in
   separate trials. Corrupt the second solve of the middle boundary
   after two previous kicks. Reject each error on all ranks and reuse
   the same history on retry. No rank may store more than two slow
   force vectors per local target.
3. After the small suite passes, run the adaptive `live8-pair3`
   benchmark with mixed and fine gravity clocks, once with serial
   forces and once with two ranks using `owner-density-slabs-`.
   Compare the first block including its mesh edit and particle
   update. Require exact trace and native checkpoint bytes for the
   same executable, law and clock. Record the two communication
   counters separately for solving the field and gathering the kick.
4. Resume the mixed block-one boundary on four ranks, advance to
   block four and compare with uninterrupted serial evolution. Check
   that a changed sampling law is rejected at restart. Keep the
   original limits for positivity, momentum, mechanical work, GCL,
   magnetic projection and all three divergence diagnostics.

These controls measure correctness and storage. The full adaptive
trajectory, particle-mesh energy distribution, physical convergence
and scaling remain separate gates.

## Results on 20 December 2026

All four layouts reproduced the serial gas and particle fields on
both grids. Each completed thirteen masked solves in five samples.
The largest number of stored slow vectors on any rank was 22, 8, 6
and 4 at 1, 3, 4 and 9 ranks, respectively. Three ranks used two
workers apiece. The other runs used one worker each. Each multi-rank
trial rejected all three clock, mass and interior exchange faults
on each grid. Retrying the same tick reproduced every serial bit.

In the adaptive problem the mixed and uniform schedules each matched
their own serial trace and checkpoint after the first merge. The
mixed run continued through three merges and a split, leaving 62 gas
cells and 64 live particles. Its direct four-rank run and restart from
two ranks reproduced all four serial blocks and the final native bytes.
A one-grid restart attempt rejected the two-grid checkpoint before
writing an output. The same numerical traces also matched the original
[interlaced records](INTERLACE.md), including the work and field errors.

| Slurm job | Schedule and interval | Ranks | Elapsed s | RSS KiB | Slow vectors | Solve bytes | Gather bytes | Pending transfers |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 7191 | Mixed 0–1 | serial | 70.675 | 31,784 | — | — | — | — |
| 7192 | Mixed 0–1 | 2 | 73.477 | 180,496 | 128 | 870,984 | 16,960 | 8 |
| 7193 | Fine 0–1 | serial | 70.695 | 31,788 | — | — | — | — |
| 7194 | Fine 0–1 | 2 | 73.386 | 180,572 | 0 | 334,920 | 16,960 | 8 |
| 7200 | Mixed 0–4 | serial | 265.976 | 31,920 | — | — | — | — |
| 7201 | Mixed 0–4 | 4 | 274.214 | 183,824 | 64 | 6,970,504 | 222,720 | 88 |
| 7202 | Mixed 1–4 | 4 | 204.621 | 183,100 | 64 | 5,228,584 | 166,680 | 68 |

The intervals use block boundaries. Every distributed
adaptive case used two nodes with one worker per rank. Time includes
process startup. Time, peak resident memory and persistent slow
vectors are maxima over ranks. Bytes are sums of the application
receive counters across all ranks during the masked solves and final
weighted gathers. They exclude consensus reductions and unrelated
fluid communication. The held vectors are local, while the input
catalogues, transported weights, energy calculation and final kick
remain replicated. The uniform clock needs five solves per block.
The mixed clock needs thirteen on this small fixture. The timings
show no speedup.

The mixed path preserved positive pressure (minimum 0.997810).
The maximum absolute mechanical work residual was 5.23e−16 and the
largest geometric conservation defect was 2.36e−15. The final joint
mass and momentum defect was 4.34e−18. Cell least-squares, face-mean
and limited-face divergence readings peaked at 0.01215, 0.01629 and
0.01985. All three still exceed 1e−10. These are short fixed-scale
PM runs with cutoff 3, a grid of 8³, 64 initial gas cells, 64
particles, G = 1 and γ = 5/3. No short-range force or expansion is
included. Physical qualification remains open.

## Reproduction

Rust 1.85.1, Open MPI 5.0.10, binary64 and the locked MPI manifest
at `adc73aac3a368d991405c570d723be7d22f595fb` produced these results.
Slurm 7174 checked the library at `395eaba5c0` (1,150 tests passed,
10 release-scale tests ignored), and 7183 checked the MPI build
(37 tests passed). Both passed formatting and strict release Clippy.
Jobs 7187–7190 ran the small matrix. Jobs 7195 and 7203 checked
native traces and checkpoint bytes before archive review 7209.

The [archive](../../../../tests/reference/m4_adaptation/adc73aac3a/held.zip)
contains raw numerical output, resource records, rank logs, build
hashes and the seven native endpoints. The verifier also reads the
previous 16-block archive, recomputes its mass decisions, matches each
tested prefix, decodes the new checkpoints and audits the gas ledger.

```sh
d=benchmarks/m4/adaptation/force_reference
python3 -B "$d/test_held_archive.py" -v
python3 -B "$d/test_held_archive.py" --report
```

For native reproduction run each command in its own suitable allocation.
Use a fresh output directory and the same executable throughout. Set
`OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS` and `MKL_NUM_THREADS` to one.
Pin ranks to distinct cores. Set `RAYON_NUM_THREADS` to the workers per
rank. Run the small matrix before the adaptive cases.

```sh
cargo build --release --locked --manifest-path apps/openmhd-mpi/Cargo.toml \
    --example pm-slabs --example adaptive-mpi
p=apps/openmhd-mpi/target/release/examples
exe="$p/adaptive-mpi"
out=$(mktemp -d)
# Also use one, four and nine ranks with one worker each.
mpiexec -n 3 "$p/pm-slabs" 2 --held
# Repeat both commands with fine in place of mixed and fresh destinations.
"$exe" serial new owner-density-live8-pair3-mixed-one "$out/serial-one"
mpiexec -n 2 "$exe" 1 new owner-density-slabs-live8-pair3-mixed-one "$out/prefix"
cmp "$out/serial-one" "$out/prefix"
"$exe" serial new owner-density-live8-pair3-mixed-four "$out/serial"
mpiexec -n 4 "$exe" 1 new owner-density-slabs-live8-pair3-mixed-four "$out/direct"
mpiexec -n 4 "$exe" 1 "$out/prefix" owner-density-slabs-live8-pair3-mixed-four "$out/restored"
cmp "$out/serial" "$out/direct"
cmp "$out/serial" "$out/restored"
```

To reproduce the rejected restart, use the same prefix with
`serial` and `owner-density-live8-single3-mixed-four`. Require the
wrong-assignment error and an absent destination. Independently built
executables carry their own fingerprints in native checkpoint bytes.

## Full sixteen-block check

The mixed schedule continued to block 16 on the same executable.
A two-rank checkpoint at block 1 seeded an eight-rank continuation
on two nodes. Independent review 7291 matched all density and fit rows
to the earlier interlaced schedule and compared the native files
byte for byte. All three endpoints have 72 cells after 3 merges, 11
splits and 2 unchanged blocks. The last mass edit occurred at index
13. The final joint defect is 5.20e−18.

| Slurm job | Blocks run | Seconds | Peak rank KiB | Peak held rows | Pending transfers |
| --- | --- | ---: | ---: | ---: | ---: |
| 7246 serial | 1–16 | 1159.73 | 34,192 | 0 | 0 |
| 7247 four ranks | 1–16 | 1182.04 | 188,004 | 68 | 516 |
| 7248 two → eight ranks | 2–16 | 1114.38 | 192,140 | 34 | 928 |

Gravity exchanges received 30,934,592 and 49,516,808 bytes, respectively,
plus 917,880 and 2,372,160 bytes for kick assembly. The restart
time excludes block 1. Cell least-squares, arithmetic-face and
limited-face divergence peaks rose to 0.01433, 0.02185 and 0.02124.
The 1e−10 tests still fail. This comparison checks the distributed
schedule and restart at fixed scale factor. It does not qualify collapse.

[Recorded ranks and native states](../../../../tests/reference/m4_adaptation/adc73aac3a/mixed16.zip)
can be verified with the same environment and earlier two-rank prefix.
Run each evolution on its own allocation after the four-block checks.

```sh
"$exe" serial new owner-density-live8-pair3-mixed-end "$out/serial16"
mpiexec -n 4 "$exe" 1 new owner-density-slabs-live8-pair3-mixed-end "$out/direct16"
mpiexec -n 8 "$exe" 1 "$out/prefix" owner-density-slabs-live8-pair3-mixed-end "$out/resumed16"
cmp "$out/serial16" "$out/direct16"
cmp "$out/serial16" "$out/resumed16"
python3 -B "$d/test_held_trajectory.py" -v
python3 -B "$d/test_held_trajectory.py" --report
```
