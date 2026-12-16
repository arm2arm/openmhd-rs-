# Distributed projection at synchronized Lloyd steps

The opt-in `--owner-close-matrix` path builds on [synchronized gas delivery](OWNER_GAS_CLOSE.md).
It keeps one copy of each forward and transpose coefficient across the MPI
ranks at a mixed-step close. Each copy belongs to the rank that owns its
output row. This removes repeated matrix storage. The full physical curl,
geometry catalogue, vector potential, cleaning scalar and magnetic field
are still present on each rank. Only the writer assembles the complete
flux and magnetic rate vectors. M3 remains open.

## Method and evidence

The [fixture](../../../../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs)
uses a periodic unit cube, code units, binary64, an ideal gas with
γ = 5/3, initial density and pressure 1, a sinusoidal velocity and
a uniform magnetic field (0.125, −0.0625, 0.25). The vector potential
and cleaning scalar start at zero. The generators have deterministic
displacements of up to 0.108 cell widths along each axis. They move with
the fluid and one Lloyd correction capped at 0.1 times the sound speed.
Cells initially left of the midpoint have half the timestep cap of the
others. Each trajectory has four synchronization windows of four ticks.
Tick durations are 2⁻²³ at 4³ and 2⁻²⁷ at 8³. The MPI example uses
Peano–Hilbert ownership and one Rayon team per rank.

At each close, [assembly](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps.rs)
uses the complete curl stencil to accumulate forward rows and adjoint
entries in the original order. Linear fits cover the owner's cells and
the endpoints of its assigned fluxes. The separate cell-average face
fits are inactive on this fixture. The diagonal check exchanges one
peak per rank, verifies the ordered peaks on all ranks and applies
the original global conditioning bound. Empty rank cuts and mismatched
ownership have separate Rust tests.

The [retained coefficients](../../../../../../crates/mhd-vector-pot/src/moving3/projection/retained.rs)
share immutable storage with the next opening. A diagnostic SHA-256
fingerprint covers the ordered indices, binary64 coefficients including
structural zeros, diagonal and any mesh scales. Compare it with the same
cut of the dense reference. The opening at ticks 5, 9 and 13 must reuse
the saved rows and columns without another column transfer.

## Measured storage and communication

[REANA evidence](../../../../../../tests/reference/m3_owner_close_matrix/394f95f3ce)
uses the same MPICH executable for serial, dense and restricted runs.
The table counts forward entries across all ranks at the first close.
The transpose has the same total. Linear fits are counts before and
after restriction. The last column is the additional receive count
**per rank over all 16 ticks**.

| Mesh | Ranks × workers | Forward entries before | After | Fewer | Linear fits | Extra bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4³ | 3 × 2 | 12,288 | 4,096 | 66.7% | 192 → 169 | 264 |
| 4³ | 4 × 2 | 16,384 | 4,096 | 75.0% | 256 → 206 | 396 |
| 4³ | 8 × 1 | 32,768 | 4,096 | 87.5% | 512 → 291 | 924 |
| 8³ | 4 × 2 | 483,208 | 120,802 | 75.0% | 2,048 → 1,147 | 396 |
| 8³ | 8 × 1 | 966,416 | 120,802 | 87.5% | 4,096 → 1,528 | 924 |

For each of the four closes the receive counter adds one message size
(8 bytes), framing (17 bytes) and one peak (8 bytes) per remote rank.
It excludes MPI protocol overhead and the separate agreement collectives.
These are coefficient counts and application counters. They do not
measure peak process memory or establish a runtime speedup.

All five pairs matched the corresponding serial physical history and
final checkpoint. Each rank matched the dense coefficient fingerprint
at all four closes. The two-rank 4³ checkpoint after tick two held
32 pending cells. Resuming on four ranks reproduced the uninterrupted
file. In the three- and eight-rank rollback probes, respectively 11
and 20 pending cells migrated before rejection. The fault driver
altered one finite peak on one receiver. All four ranks rejected
the step, restored the accepted parent and matched serial on retry.

## Failed prediction checks and reruns

Both initial eight-rank 8³ jobs completed the solver and failed in
the reporting script. It had required every rank to store all 512
generators for both Lloyd predictions at every opening. The
[narrow coordinate search](../../../../../../crates/moving-mesh/src/three_d/oracle/certified/local.rs)
can omit distant sites. Its peak counts stored sites, whereas
`LLOYD` counts local cell work and imported certificates.

The reruns used the same executable. They checked two rebuilds per
opening, no prediction retries, no rebuilds on other ticks, the same
owner cut as the preceding close and a peak between the owned count
and the box size. At ticks 5, 9 and 13 the peaks by rank were
498, 494, 498, 498, 498, 512, 512 and 512. The first opening used
512 sites per rank. Each rerun matched its original transcript for
the physical ticks, projection digests, ownership and prediction
counts, as well as the entire native file. The archive keeps both
failed records and both versions of the reporting script. The two
failed attempts are excluded from the 15 accepted cases.

## Reproducibility limits

The two 4³ images matched the [earlier MPICH build](COMPACT_COLUMNS.md)
after verifying fingerprints and seals separately. This covers 11,214
final and 180,598 pending bytes. The earlier 8³ MPICH fixture was a
wave, so the 8³ irregular gas comparison uses a fresh serial reference.

Against the [previous Slurm build](OWNER_GAS_CLOSE.md), the 4³ final
image retained the [known 310 differences](STENCIL_OPEN.md#evidence-and-limits)
among 11,214 comparable bytes. At 8³ the final images differ at
2,113 of 86,478 comparable byte positions. Both sizes agree on cell
identities, positions, windings and all five conserved gas components.
The checker records the exact ordered offsets and byte pairs for each
platform comparison. Cross-platform bitwise reproducibility remains
unresolved. No tolerance is applied to comparisons within one build.

## Reproduction

Run the [archived checks](test_close_matrix.py) with Python 3.11 or later.
For new runs use the [build and run_gas function](STENCIL_OPEN.md#reproduction).
Reserve two physical cores per rank for the four-rank comparison.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_close_matrix.py -v
result=$(mktemp -d)
for n in 4 8
do
    side=""
    if test "$n" = 8
    then
        side=8
    fi
    run_gas "$result/prior$n.bin" "$side" --stencil-open --compact-columns --writer-rates --owner-gas-close
    run_gas "$result/trial$n.bin" "$side" --stencil-open --compact-columns --writer-rates --owner-gas-close --owner-close-matrix
    cmp "$result/prior$n.bin" "$result/trial$n.bin"
done
mpiexec -n 4 "$bin/moving-face-faults" direct owner-close-matrix
```
