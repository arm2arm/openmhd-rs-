# Constant gauge and magnetic mean through window 40

14 December 2026 UTC · [Results and hashes](verification.json) · [Windows 33–36](../b01-gauge-w36-20261214/README.md) · [First 32 windows](../b01-gauge-20261214/README.md)

**All 240 native checkpoint offsets matched bit for bit.** The standing
and travelling Alfvén waves each reached 40 of 128 windows across three
frames, covering 31.25% of a period. The joined replay covers 61,714
accepted intervals and 123,428 Heun stages. The 16 new boost comparisons
passed at both endpoints. The largest new normalized L1 state difference
was 2.6361e-12.

| Wave | New stages in 37–40 | Stages since time zero | Peak new normalized mean drift | Peak new absolute gauge roundoff |
| --- | ---: | ---: | ---: | ---: |
| Standing | 6,166 | 61,714 | 4.8346e-15 | 1.1966e-13 |
| Travelling | 6,166 | 61,714 | 5.2599e-15 | 1.1970e-13 |

The [original setup and definitions](../b01-gauge-20261214/README.md#quantity-and-scope)
still apply. Each run starts with an 8³ deforming Voronoi mesh in the
periodic unit cube, ideal MHD, γ = 5/3 and binary64 arithmetic. The
measurement compares the volume-weighted mean magnetic field against
the guide parallel to (1, 2, 3) at both stages, normalizing the norm of
the difference by `hypot(1, 0.1)`. The limit remains 1e-9. Roundoff
compares the stored offset against the exact product of the rational
rate and elapsed binary64 step lengths. The word comparison uses the
original sequence of rounded operations.

The milestone stays open. Each frame has 88 remaining windows. The
long nonconstant cleaning-scalar test, independent divergence checks
and full-period accuracy require separate evidence.

## Replay the archive

Run the following from the repository root with standard-library Python.

```sh
python3 -B scripts/check_b01_extension.py --through 40
python3 -B scripts/test_b01_gauge.py -v
python3 -B scripts/test_b01_extension.py -v
```

[The checker](../../../../scripts/check_b01_extension.py) first verifies
the quarter-period archive, including the recovered standing checkpoint.
It then authenticates the 33–36 records and joins the 37–40 records.
Each new packet pins its immediate predecessor. Every row points to
the previous checkpoint and review and to the boost comparisons.
The replay starts at the original zero offset, checks every dyadic
interval and both stage means, and rejects duplicate job IDs, missing
comparisons and substituted parents across archive boundaries. Use
`--through 36` to check the earlier result alone.

## Native evidence and reproduction

The six Slurm jobs 2861–2866 each used one CPU and 2 GiB to read
34,342,138,022 bytes in total. The [extractor](../../../../benchmarks/m2/alfven/extend_b01_gauge.py)
checks the submission records, input and output inventories, solver
identity, stream hashes and lengths, both restart boundaries and the
per-interval physical review. The unboosted extractor also copies the
three-frame comparison receipts. Jobs 2867 and 2868 verified the same
compact files on Python 3.12 and 3.9. The six-run rehearsal through
window 39 and its independent collection were jobs 2854–2860.

Window 40 initially stopped at a free-core check after preparing the
six inputs. The existing preparation and parent hashes were checked
before releasing the missing jobs. Jobs 2851 and 2852 reconstructed
the same input manifests from window 39 without launching the solver.
All accepted native IDs, hashes and paired limits are in the receipts.

To repeat extraction on the archive host use the [six-process
procedure](../b01-gauge-w36-20261214/README.md#extract-again-on-the-archive-host)
with a fresh output directory and the roots for window 37 and windows
38–40. Replace the per-frame command with

```sh
python3 -B benchmarks/m2/alfven/extend_b01_gauge.py \
    "$wave" "$boost" 40 "$OUT" "$ROOT37" "$ROOT38" --after 36
```

After all six processes have succeeded, collect the four new windows.

```sh
python3 -B scripts/check_b01_extension.py --collect "$OUT" --after 36 --through 40
```
