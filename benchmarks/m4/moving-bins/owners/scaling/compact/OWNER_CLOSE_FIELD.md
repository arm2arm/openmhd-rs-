# Owner-held magnetic fields on mixed Lloyd steps

At synchronization, the opt-in `--owner-close-field` path evaluates each
magnetic field row once, on the rank responsible for its cell. At the end
of the step the ranks together keep one copy of the field. The
[owner projection](OWNER_CLOSE_MATRIX.md) is the comparison case. It
keeps one complete field per rank. Both paths use the same physical
curl, harmonic mean, gas update and native restart format.

## Where the rows go

1. Each owner applies the existing physical curl to the synchronized
   vector potential for its own cells and adds the imposed mean field.
2. The owner sends three doubles per requested cell to ranks that need
   the gas stencil, the assigned reviewer and the restart writer. The
   return receipt includes ordinals and exact floating-point values.
3. Rank zero checks the magnetic mean and constructs the native witness.
   It then discards the extra rows. The acknowledged state retains the
   local values in cell order and a digest over the ordered producer
   hashes. Empty producers contribute a tagged empty block.
4. The next mixed window requests only the gas stencil. Its receipt
   checks the opening field against the accepted producer values.
   A change to a common clock or a request for the entire diagnostic
   field reconstructs and checks the ordered blocks.

`closed_field()` borrows an already complete field. It returns `None`
when the accepted field is distributed. Use `closed_field_storage()` at a synchronized
boundary for the global and resident row counts. Every rank must enter
`collect_closed_field()` together to collect a complete view.
Collection leaves the retained state distributed.

## Measurements

The [REANA cases](../../../../../../tests/reference/m3_owner_close_field/8667ab07f4)
use the irregular, periodic, mixed-step gas trajectory. Each run has 16
ticks and four synchronizations. Counts below are summed over the MPI
ranks. Rows evaluated, retained and temporarily held refer to **one** close.
Temporary rows include the full field on the writer and the stencil and
review rows elsewhere. The next opening needs only the gas stencil on
each rank. Receives cover **all 16** ticks against the previous option.

| Cells | Ranks × workers | Evaluated and retained rows | Fewer | Temporary rows | Reopening rows | Extra bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4³ | 3 × 2 | 192 → 64 | 66.7% | 192 | 192 | +22,872 (+0.134%) |
| 4³ | 4 × 2 | 256 → 64 | 75.0% | 256 | 256 | +34,992 (+0.187%) |
| 4³ | 8 × 1 | 512 → 64 | 87.5% | 512 | 512 | +88,032 (+0.185%) |
| 8³ | 4 × 2 | 2,048 → 512 | 75.0% | 1,975 | 1,940 | +246,000 (+0.152%) |
| 8³ | 8 × 1 | 4,096 → 512 | 87.5% | 3,495 | 3,379 | +505,560 (+0.163%) |

All four closes had the same counts, as did all three reopenings.
The application counters charge 24 bytes for each remote field row.
At each close a producer hash costs 57 more bytes per remote peer
including the size and framing. The counters exclude MPI protocol
overhead and collective agreement. The [replay](close_field.py)
checks those increments for every rank and tick and balances all sends
against receives. It checks the work counter separately.

Each layout was timed only once. The 8³ run took 81.7 s with the
previous option and 81.1 s with field ownership on four ranks with
two workers each. On eight single-worker ranks the times were
97.8 s and 104.8 s. The changes have opposite signs. These are elapsed
driver times on independently scheduled REANA workers.

The smaller retained field comes with extra traffic. Temporary delivery
still covers every cell on every rank at 4³. These are row counts.
Peak memory and runtime scaling on separate nodes still need matched
measurements. The geometry catalogue, physical curl operator, vector
potential and cleaning scalar still have global storage.

## Checks and limits

Both variants matched the serial physical history at all 16 ticks
and produced identical final checkpoint bytes for each mesh. The
preceding MPICH build also matched after checking the build digests
and seals separately. This covers 11,214 and 86,478 comparable bytes
at 4³ and 8³ respectively, plus 180,598 pending bytes. The earlier
[cross-platform differences](OWNER_CLOSE_MATRIX.md) remain open.

The two-rank checkpoint at tick two held 32 pending cells. Resuming
on four ranks reproduced the uninterrupted final file. The rollback
runs moved 11 pending cells on three ranks and 20 on eight. In a separate
four-rank test the driver changed a finite field value on one receiver
at closure and again at reopening. Each time all ranks rejected the
step and restored the accepted parent. A clean retry matched serial,
including the field obtained by collective collection.

## Reproduction

The archived tests need Python 3.11 or later. For fresh comparisons
use the [build and run_gas function](STENCIL_OPEN.md#reproduction)
with four MPI ranks and two physical cores per rank. Add the field
option last. The [case driver](../../../../../../tests/reference/m3_owner_close_field/8667ab07f4/field_case.py.txt)
records the complete invocation for each mode.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_close_field.py -v
result=$(mktemp -d)
for n in 4 8
do
    side=""
    if test "$n" = 8
    then
        side=8
    fi
    run_gas "$result/prior$n.bin" "$side" --stencil-open --compact-columns --writer-rates --owner-gas-close --owner-close-matrix
    run_gas "$result/trial$n.bin" "$side" --stencil-open --compact-columns --writer-rates --owner-gas-close --owner-close-matrix --owner-close-field
    cmp "$result/prior$n.bin" "$result/trial$n.bin"
done
mpiexec -n 4 "$bin/moving-face-faults" direct owner-close-field
```
